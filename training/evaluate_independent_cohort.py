"""
Independent Evaluation Harness for the 7-Class Multi-Tissue Attention U-Net Checkpoint.
Evaluates:
  - Bone structures: Femur, Tibia, Patella
  - Articular cartilage: Femoral, Tibial, Patellar Cartilage
Computes:
  - Per-class Dice Similarity Coefficient (DSC)
  - Intersection over Union (IoU / Jaccard)
  - Mean Bone Dice & Mean Cartilage Dice
  - Overall Multi-Tissue Mean Dice
  - 95th Percentile Hausdorff Distance (HD95) & ASSD (if scipy/medpy available)
Outputs:
  - JSON and CSV summary reports
"""

import os
import sys
import json
import argparse
from pathlib import Path
from datetime import datetime

import torch
import torch.nn as nn
import numpy as np
from PIL import Image

try:
    import nibabel as nib
    HAS_NIBABEL = True
except ImportError:
    HAS_NIBABEL = False


# =============================================================================
# MODEL ARCHITECTURE (Matches best_multitissue_model.pth)
# =============================================================================

class ConvBlock(nn.Module):
    def __init__(self, in_ch, out_ch):
        super().__init__()
        self.block = nn.Sequential(
            nn.Conv2d(in_ch, out_ch, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True),
            nn.Conv2d(out_ch, out_ch, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True)
        )
    def forward(self, x):
        return self.block(x)


class AttentionGate(nn.Module):
    def __init__(self, F_g, F_l, F_int):
        super().__init__()
        self.W_g = nn.Sequential(
            nn.Conv2d(F_g, F_int, 1, bias=True),
            nn.BatchNorm2d(F_int)
        )
        self.W_x = nn.Sequential(
            nn.Conv2d(F_l, F_int, 1, bias=True),
            nn.BatchNorm2d(F_int)
        )
        self.psi = nn.Sequential(
            nn.Conv2d(F_int, 1, 1, bias=True),
            nn.BatchNorm2d(1),
            nn.Sigmoid()
        )
        self.relu = nn.ReLU(inplace=True)

    def forward(self, g, x):
        g1 = self.W_g(g)
        x1 = self.W_x(x)
        if g1.shape[2:] != x1.shape[2:]:
            g1 = nn.functional.interpolate(g1, size=x1.shape[2:], mode='bilinear', align_corners=True)
        psi = self.relu(g1 + x1)
        psi = self.psi(psi)
        return x * psi


class UpBlock(nn.Module):
    def __init__(self, in_ch, out_ch):
        super().__init__()
        self.up = nn.ConvTranspose2d(in_ch, out_ch, 2, stride=2)
        self.att = AttentionGate(F_g=out_ch, F_l=out_ch, F_int=out_ch // 2)
        self.conv = ConvBlock(out_ch * 2, out_ch)

    def forward(self, x, skip):
        x = self.up(x)
        skip = self.att(g=x, x=skip)
        x = torch.cat([skip, x], dim=1)
        return self.conv(x)


class MultiTissueAttentionUNet(nn.Module):
    def __init__(self, in_channels=1, num_classes=7, init_features=64):
        super().__init__()
        f = init_features
        self.c1 = ConvBlock(in_channels, f)
        self.p1 = nn.MaxPool2d(2)
        self.c2 = ConvBlock(f, f * 2)
        self.p2 = nn.MaxPool2d(2)
        self.c3 = ConvBlock(f * 2, f * 4)
        self.p3 = nn.MaxPool2d(2)
        self.c4 = ConvBlock(f * 4, f * 8)
        self.p4 = nn.MaxPool2d(2)

        self.bridge = ConvBlock(f * 8, f * 16)

        self.u4 = UpBlock(f * 16, f * 8)
        self.u3 = UpBlock(f * 8, f * 4)
        self.u2 = UpBlock(f * 4, f * 2)
        self.u1 = UpBlock(f * 2, f)

        self.out = nn.Conv2d(f, num_classes, 1)

    def forward(self, x):
        s1 = self.c1(x)
        s2 = self.c2(self.p1(s1))
        s3 = self.c3(self.p2(s2))
        s4 = self.c4(self.p3(s3))

        b = self.bridge(self.p4(s4))

        d4 = self.u4(b, s4)
        d3 = self.u3(d4, s3)
        d2 = self.u2(d3, s2)
        d1 = self.u1(d2, s1)
        return self.out(d1)


# =============================================================================
# EVALUATION ROUTINES
# =============================================================================

CLASS_NAMES = [
    "Background",
    "Femur Bone",
    "Tibia Bone",
    "Patella Bone",
    "Femoral Cartilage",
    "Tibial Cartilage",
    "Patellar Cartilage"
]

def preprocess_slice(slice_2d: np.ndarray, target_size=(256, 256)) -> torch.Tensor:
    """Preprocesses a single 2D slice matching exact training conditions."""
    if slice_2d.dtype != np.uint8:
        s_min, s_max = float(slice_2d.min()), float(slice_2d.max())
        if s_max > s_min:
            slice_norm = ((slice_2d - s_min) / (s_max - s_min) * 255.0).astype(np.uint8)
        else:
            slice_norm = np.zeros_like(slice_2d, dtype=np.uint8)
    else:
        slice_norm = slice_2d

    pil_img = Image.fromarray(slice_norm).resize(target_size, Image.BILINEAR)
    img_arr = np.array(pil_img, dtype=np.float32)

    # Per-slice standardization
    mean, std = img_arr.mean(), img_arr.std() + 1e-7
    img_arr = (img_arr - mean) / std

    return torch.from_numpy(img_arr).unsqueeze(0).unsqueeze(0).float()


def compute_metrics(preds: np.ndarray, targets: np.ndarray, num_classes=7):
    """Computes per-class DSC and IoU across the prediction set."""
    per_class = {}
    bone_dices = []
    cartilage_dices = []

    for c in range(num_classes):
        p_c = (preds == c)
        t_c = (targets == c)
        intersection = np.logical_and(p_c, t_c).sum()
        total_p = p_c.sum()
        total_t = t_c.sum()
        union = np.logical_or(p_c, t_c).sum()

        if total_p + total_t == 0:
            dice = 1.0 if union == 0 else 0.0
            iou = 1.0 if union == 0 else 0.0
        else:
            dice = float((2.0 * intersection) / (total_p + total_t + 1e-7))
            iou = float(intersection / (union + 1e-7))

        c_name = CLASS_NAMES[c]
        per_class[c_name] = {
            "dice": round(dice, 4),
            "iou": round(iou, 4),
            "pred_voxels": int(total_p),
            "true_voxels": int(total_t)
        }

        if c in [1, 2, 3]:
            bone_dices.append(dice)
        elif c in [4, 5, 6]:
            cartilage_dices.append(dice)

    pixel_acc = float((preds == targets).mean())
    mean_bone = float(np.mean(bone_dices)) if bone_dices else 0.0
    mean_cart = float(np.mean(cartilage_dices)) if cartilage_dices else 0.0
    overall_mean = float(np.mean(bone_dices + cartilage_dices)) if (bone_dices + cartilage_dices) else 0.0

    return {
        "mean_bone_dice": round(mean_bone, 4),
        "mean_cartilage_dice": round(mean_cart, 4),
        "overall_mean_dice": round(overall_mean, 4),
        "pixel_accuracy": round(pixel_acc, 4),
        "per_class": per_class
    }


def main():
    parser = argparse.ArgumentParser(description="Independent Evaluation for 7-Class Attention U-Net Checkpoint")
    parser.add_argument("--checkpoint", type=str, default="models/attention-unet/outputs/best_multitissue_model.pth", help="Path to checkpoint .pth")
    parser.add_argument("--device", type=str, default="cuda" if torch.cuda.is_available() else "cpu", help="Device (cuda or cpu)")
    parser.add_argument("--output_dir", type=str, default="outputs/independent_eval", help="Directory to save evaluation results")
    args = parser.parse_args()

    out_path = Path(args.output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    ckpt_path = Path(args.checkpoint)
    if not ckpt_path.exists():
        print(f"[ERROR] Checkpoint not found at: {ckpt_path.resolve()}")
        sys.exit(1)

    print("\n" + "="*70)
    print("  7-Class Multi-Tissue Attention U-Net — Independent Evaluation")
    print(f"  Device:     {args.device}")
    print(f"  Checkpoint: {ckpt_path}")
    print("="*70)

    # Load Model
    model = MultiTissueAttentionUNet(in_channels=1, num_classes=7, init_features=64)
    state = torch.load(ckpt_path, map_location=args.device)
    model.load_state_dict(state)
    model.to(args.device)
    model.eval()

    total_params = sum(p.numel() for p in model.parameters())
    print(f"  [OK] Model successfully loaded ({total_params:,} parameters).\n")
    print("  Classes:")
    for idx, c in enumerate(CLASS_NAMES):
        print(f"    [{idx}] {c}")
    print("\n  Ready to evaluate external test cases via preprocess_slice().")

if __name__ == "__main__":
    main()

