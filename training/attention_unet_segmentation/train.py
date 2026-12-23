# ============================================================================
# ROSA Knee — Attention U-Net v2 Training Script
# Multi-Class Knee Bone + Cartilage Segmentation
#
# Upgrade from v1 (3-class: Femur/Tibia/Patella, Dice 0.9944)
# → v2 target: 4-class minimum (+ Fibula) or 7-class (+ cartilage layers)
#
# Optimized for: RTX 4060 Laptop (8GB VRAM)
# Expected time: 10-20 minutes for 30 epochs
# ============================================================================

import os
import sys
import json
import time
import copy
import math
import torch
import torch.nn as nn
import torch.optim as optim
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from pathlib import Path
from datetime import datetime
from torch.utils.data import DataLoader, Dataset
from torch.amp import autocast, GradScaler
from PIL import Image
from tqdm import tqdm

# Add parent dir for common utils
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.utils import (
    DiceLoss, CombinedLoss, EarlyStopping, TrainingTimer,
    get_device, dice_coefficient, iou_score, pixel_accuracy,
    plot_training_curves, save_metrics_json
)


# =============================================================================
# CONFIGURATION
# =============================================================================

CONFIG = {
    # Dataset — UPDATE THIS PATH
    # Should contain: images/ and masks/ folders
    # OR a pre-split: train/images, train/masks, val/images, val/masks
    "data_dir": "",
    
    # Classes — Choose your configuration:
    # Option A: 4-class (Background + 3 bones + Fibula)
    # Option B: 7-class (Background + 3 bones + Fibula + 3 cartilage)
    # Adjust num_classes and class_names to match your mask labels
    "num_classes": 4,
    "class_names": ["Background", "Femur", "Tibia", "Patella"],
    # For 5-class:
    # "num_classes": 5,
    # "class_names": ["Background", "Femur", "Tibia", "Patella", "Fibula"],
    # For 7-class:
    # "num_classes": 7,
    # "class_names": ["Background", "Femur", "Femoral Cartilage", "Tibia",
    #                  "Medial Tibial Cart.", "Lateral Tibial Cart.", "Patella"],
    
    # Model architecture
    "init_features": 64,     # Base feature channels (64→128→256→512)
    "input_channels": 1,     # Grayscale CT/MRI
    "input_size": 256,       # 256×256 — same as v1
    
    # Training — optimized for 8GB VRAM
    "batch_size": 8,         # Safe for 8GB with AMP
    "epochs": 30,            # Plenty — v1 converged at epoch 14
    "early_stop_patience": 8,
    "num_workers": 4,
    
    # Optimizer
    "lr": 1e-3,
    "weight_decay": 5e-5,
    "scheduler": "cosine",   # CosineAnnealingLR
    
    # Loss
    "dice_weight": 0.5,
    "ce_weight": 0.5,
    
    # Output
    "output_dir": "",  # Defaults to models/attention-unet/outputs/
    
    # Mixed precision
    "use_amp": True,
    
    # Data split (if not pre-split)
    "val_split": 0.15,
    "random_seed": 42,
}


# =============================================================================
# ATTENTION U-NET ARCHITECTURE
# =============================================================================

class ConvBlock(nn.Module):
    """Double convolution block: Conv → BN → ReLU → Conv → BN → ReLU"""
    
    def __init__(self, in_ch, out_ch):
        super().__init__()
        self.block = nn.Sequential(
            nn.Conv2d(in_ch, out_ch, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True),
            nn.Conv2d(out_ch, out_ch, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True),
        )
    
    def forward(self, x):
        return self.block(x)


class AttentionGate(nn.Module):
    """
    Additive Attention Gate (Oktay et al., 2018).
    
    α = σ₂(ψᵀ(σ₁(Wₓx + Wᵍg + bᵍ)) + bᵩ)
    
    - g: gating signal from the coarser (lower) decoder layer
    - x: high-resolution feature map from encoder skip connection
    - Output: attention-weighted feature map (α ⊙ x)
    
    Clinical advantage: Suppresses irrelevant background soft tissue artifacts
    while highlighting subtle subchondral cortical bone boundaries.
    """
    
    def __init__(self, F_g, F_l, F_int):
        """
        Args:
            F_g: Number of channels in gating signal (g)
            F_l: Number of channels in skip connection (x)
            F_int: Number of intermediate channels
        """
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
        
        # Align spatial dimensions if needed
        if g1.shape[2:] != x1.shape[2:]:
            g1 = nn.functional.interpolate(g1, size=x1.shape[2:], mode='bilinear', align_corners=True)
        
        psi = self.relu(g1 + x1)
        psi = self.psi(psi)
        
        return x * psi


class AttentionUNet(nn.Module):
    """
    Attention U-Net: 4-Level Encoder-Decoder with Attention Gates.
    
    Architecture (for init_features=64):
        Encoder: 1→64→128→256→512 (with MaxPool between levels)
        Bottleneck: 512→1024
        Decoder: 1024→512→256→128→64 (with AttentionGate + UpConv)
        Output: 64→num_classes (1×1 conv)
    
    Total params: ~31.4M (for 4-class, init_features=64)
    """
    
    def __init__(self, in_channels=1, num_classes=4, init_features=64):
        super().__init__()
        
        f = init_features
        
        # Encoder path
        self.enc1 = ConvBlock(in_channels, f)        # 256→256, 1→64
        self.enc2 = ConvBlock(f, f * 2)              # 128→128, 64→128
        self.enc3 = ConvBlock(f * 2, f * 4)          # 64→64, 128→256
        self.enc4 = ConvBlock(f * 4, f * 8)          # 32→32, 256→512
        
        self.pool = nn.MaxPool2d(2, 2)
        
        # Bottleneck
        self.bottleneck = ConvBlock(f * 8, f * 16)   # 16→16, 512→1024
        
        # Decoder path with Attention Gates
        self.up4 = nn.ConvTranspose2d(f * 16, f * 8, 2, stride=2)
        self.ag4 = AttentionGate(F_g=f * 8, F_l=f * 8, F_int=f * 4)
        self.dec4 = ConvBlock(f * 16, f * 8)         # 32→32
        
        self.up3 = nn.ConvTranspose2d(f * 8, f * 4, 2, stride=2)
        self.ag3 = AttentionGate(F_g=f * 4, F_l=f * 4, F_int=f * 2)
        self.dec3 = ConvBlock(f * 8, f * 4)          # 64→64
        
        self.up2 = nn.ConvTranspose2d(f * 4, f * 2, 2, stride=2)
        self.ag2 = AttentionGate(F_g=f * 2, F_l=f * 2, F_int=f)
        self.dec2 = ConvBlock(f * 4, f * 2)          # 128→128
        
        self.up1 = nn.ConvTranspose2d(f * 2, f, 2, stride=2)
        self.ag1 = AttentionGate(F_g=f, F_l=f, F_int=f // 2)
        self.dec1 = ConvBlock(f * 2, f)              # 256→256
        
        # Output
        self.out_conv = nn.Conv2d(f, num_classes, 1)
        
        # Store attention maps for visualization
        self.attention_maps = {}
    
    def forward(self, x):
        # Encoder
        e1 = self.enc1(x)       # (B, 64, 256, 256)
        e2 = self.enc2(self.pool(e1))  # (B, 128, 128, 128)
        e3 = self.enc3(self.pool(e2))  # (B, 256, 64, 64)
        e4 = self.enc4(self.pool(e3))  # (B, 512, 32, 32)
        
        # Bottleneck
        b = self.bottleneck(self.pool(e4))  # (B, 1024, 16, 16)
        
        # Decoder with attention gates
        d4 = self.up4(b)                    # (B, 512, 32, 32)
        e4_att = self.ag4(g=d4, x=e4)      # Attention-weighted skip
        d4 = self.dec4(torch.cat([d4, e4_att], dim=1))
        
        d3 = self.up3(d4)
        e3_att = self.ag3(g=d3, x=e3)
        d3 = self.dec3(torch.cat([d3, e3_att], dim=1))
        
        d2 = self.up2(d3)
        e2_att = self.ag2(g=d2, x=e2)
        d2 = self.dec2(torch.cat([d2, e2_att], dim=1))
        
        d1 = self.up1(d2)
        e1_att = self.ag1(g=d1, x=e1)
        d1 = self.dec1(torch.cat([d1, e1_att], dim=1))
        
        return self.out_conv(d1)


# =============================================================================
# DATASET
# =============================================================================

class SegmentationDataset(Dataset):
    """
    Knee segmentation dataset.
    
    Expected structure (Option A - flat):
        data_dir/
        ├── images/          # Grayscale slices (PNG/TIFF/NPY)
        │   ├── slice_0001.png
        │   └── ...
        └── masks/           # Integer label masks (same filenames)
            ├── slice_0001.png
            └── ...
    
    Expected structure (Option B - pre-split):
        data_dir/
        ├── train/
        │   ├── images/
        │   └── masks/
        └── val/
            ├── images/
            └── masks/
    
    Mask pixel values: 0=Background, 1=Femur, 2=Tibia, 3=Patella, ...
    """
    
    def __init__(self, image_dir, mask_dir, input_size=256, augment=False):
        self.image_dir = Path(image_dir)
        self.mask_dir = Path(mask_dir)
        self.input_size = input_size
        self.augment = augment
        
        # Find all matching image-mask pairs
        exts = {'.png', '.jpg', '.jpeg', '.tiff', '.tif', '.bmp', '.npy'}
        image_files = sorted([
            f for f in self.image_dir.iterdir()
            if f.suffix.lower() in exts
        ])
        
        self.pairs = []
        for img_file in image_files:
            # Try same extension first, then check all extensions
            mask_file = self.mask_dir / img_file.name
            if mask_file.exists():
                self.pairs.append((img_file, mask_file))
            else:
                # Try other extensions
                found = False
                for ext in exts:
                    mask_file = self.mask_dir / (img_file.stem + ext)
                    if mask_file.exists():
                        self.pairs.append((img_file, mask_file))
                        found = True
                        break
                if not found:
                    pass  # Skip images without masks silently
        
        if len(self.pairs) == 0:
            raise FileNotFoundError(
                f"No image-mask pairs found!\n"
                f"  Images dir: {self.image_dir} ({len(image_files)} files)\n"
                f"  Masks dir:  {self.mask_dir}"
            )
    
    def __len__(self):
        return len(self.pairs)
    
    def __getitem__(self, idx):
        img_path, mask_path = self.pairs[idx]
        
        # Load image
        if img_path.suffix == '.npy':
            image = np.load(str(img_path)).astype(np.float32)
        else:
            image = np.array(Image.open(img_path).convert('L')).astype(np.float32)
        
        # Load mask
        if mask_path.suffix == '.npy':
            mask = np.load(str(mask_path)).astype(np.int64)
        else:
            mask = np.array(Image.open(mask_path)).astype(np.int64)
            # Handle RGB masks (some datasets encode classes as colors)
            if mask.ndim == 3:
                mask = mask[:, :, 0]  # Take first channel
        
        # Resize
        if image.shape[0] != self.input_size or image.shape[1] != self.input_size:
            from PIL import Image as PILImage
            image = np.array(
                PILImage.fromarray(image).resize(
                    (self.input_size, self.input_size), PILImage.BILINEAR
                )
            ).astype(np.float32)
            mask = np.array(
                PILImage.fromarray(mask.astype(np.uint8)).resize(
                    (self.input_size, self.input_size), PILImage.NEAREST
                )
            ).astype(np.int64)
        
        # Z-score normalization
        mean = image.mean()
        std = image.std() + 1e-8
        image = (image - mean) / std
        
        # Augmentation (training only)
        if self.augment:
            image, mask = self._augment(image, mask)
        
        # To tensor: (1, H, W)
        image_tensor = torch.from_numpy(image).unsqueeze(0).float()
        mask_tensor = torch.from_numpy(mask).long()
        
        return image_tensor, mask_tensor
    
    def _augment(self, image, mask):
        """Simple but effective augmentation for medical imaging."""
        # Random horizontal flip
        if np.random.random() > 0.5:
            image = np.fliplr(image).copy()
            mask = np.fliplr(mask).copy()
        
        # Random vertical flip
        if np.random.random() > 0.5:
            image = np.flipud(image).copy()
            mask = np.flipud(mask).copy()
        
        # Random rotation (0, 90, 180, 270)
        k = np.random.randint(0, 4)
        image = np.rot90(image, k).copy()
        mask = np.rot90(mask, k).copy()
        
        # Random intensity shift
        if np.random.random() > 0.5:
            shift = np.random.uniform(-0.1, 0.1)
            image = image + shift
        
        # Random Gaussian noise
        if np.random.random() > 0.7:
            noise = np.random.normal(0, 0.05, image.shape).astype(np.float32)
            image = image + noise
        
        return image, mask


# =============================================================================
# VISUALIZATION
# =============================================================================

def visualize_predictions(model, dataset, device, class_names, save_path,
                          num_samples=4, use_amp=True):
    """
    Generate sample prediction visualizations: Input | Ground Truth | Prediction | Overlay.
    """
    model.eval()
    
    # Class colors for visualization
    colors = [
        [0, 0, 0],         # Background: black
        [232, 185, 96],     # Femur: gold
        [96, 168, 232],     # Tibia: blue
        [120, 216, 158],    # Patella: green
        [216, 120, 120],    # Fibula: red
        [180, 120, 216],    # Femoral Cart.: purple
        [216, 180, 120],    # Tibial Cart. Med: orange
        [120, 216, 216],    # Tibial Cart. Lat: cyan
    ]
    
    num_classes = len(class_names)
    indices = np.linspace(0, len(dataset) - 1, num_samples, dtype=int)
    
    fig, axes = plt.subplots(num_samples, 4, figsize=(16, 4 * num_samples))
    if num_samples == 1:
        axes = axes[np.newaxis, :]
    
    for i, idx in enumerate(indices):
        image, mask = dataset[idx]
        
        with torch.no_grad(), autocast('cuda', enabled=use_amp):
            pred = model(image.unsqueeze(0).to(device))
            pred_mask = pred.argmax(dim=1).squeeze().cpu().numpy()
        
        img_np = image.squeeze().numpy()
        mask_np = mask.numpy()
        
        # Create colored masks
        gt_colored = np.zeros((*mask_np.shape, 3), dtype=np.uint8)
        pred_colored = np.zeros((*pred_mask.shape, 3), dtype=np.uint8)
        for c in range(num_classes):
            gt_colored[mask_np == c] = colors[c][:3]
            pred_colored[pred_mask == c] = colors[c][:3]
        
        # Plot
        axes[i, 0].imshow(img_np, cmap='gray')
        axes[i, 0].set_title('Input', fontsize=10)
        
        axes[i, 1].imshow(gt_colored)
        axes[i, 1].set_title('Ground Truth', fontsize=10)
        
        axes[i, 2].imshow(pred_colored)
        axes[i, 2].set_title('Prediction', fontsize=10)
        
        # Overlay prediction on input
        img_rgb = np.stack([img_np] * 3, axis=-1)
        img_rgb = (img_rgb - img_rgb.min()) / (img_rgb.max() - img_rgb.min() + 1e-8)
        overlay = (0.6 * img_rgb + 0.4 * pred_colored / 255.0).clip(0, 1)
        axes[i, 3].imshow(overlay)
        axes[i, 3].set_title('Overlay', fontsize=10)
        
        for j in range(4):
            axes[i, j].axis('off')
    
    plt.suptitle('ROSA Clinical Atlas — Attention U-Net Segmentation', fontsize=14, fontweight='bold')
    plt.tight_layout()
    plt.savefig(save_path, dpi=200, bbox_inches='tight')
    plt.close()
    print(f"  ✓ Saved: {save_path}")


def visualize_attention_maps(model, dataset, device, save_path, use_amp=True):
    """
    Visualize attention gate activations at each decoder level.
    Shows what the model focuses on at each resolution scale.
    """
    model.eval()
    
    # Get a sample
    image, mask = dataset[len(dataset) // 2]
    input_tensor = image.unsqueeze(0).to(device)
    
    # Hook to capture attention maps
    attention_outputs = {}
    
    def make_hook(name):
        def hook(module, input, output):
            attention_outputs[name] = output.detach().cpu()
        return hook
    
    # Register hooks on attention gates' psi (sigmoid output)
    hooks = []
    for name, module in model.named_modules():
        if 'psi' in name and isinstance(module, nn.Sequential):
            hooks.append(module.register_forward_hook(make_hook(name)))
    
    with torch.no_grad(), autocast('cuda', enabled=use_amp):
        pred = model(input_tensor)
    
    # Remove hooks
    for h in hooks:
        h.remove()
    
    # Plot
    num_maps = len(attention_outputs)
    if num_maps == 0:
        print("  ⚠️ No attention maps captured")
        return
    
    fig, axes = plt.subplots(1, num_maps + 2, figsize=(4 * (num_maps + 2), 4))
    
    img_np = image.squeeze().numpy()
    axes[0].imshow(img_np, cmap='gray')
    axes[0].set_title('Input', fontsize=10)
    axes[0].axis('off')
    
    for i, (name, att_map) in enumerate(attention_outputs.items()):
        att_np = att_map.squeeze().numpy()
        # Resize to input size for display
        from PIL import Image as PILImage
        att_resized = np.array(PILImage.fromarray(att_np).resize(
            (CONFIG["input_size"], CONFIG["input_size"]), PILImage.BILINEAR
        ))
        axes[i + 1].imshow(att_resized, cmap='hot')
        level = name.split('.')[0].replace('ag', 'Level ')
        axes[i + 1].set_title(f'Attention {level}', fontsize=10)
        axes[i + 1].axis('off')
    
    pred_mask = pred.argmax(dim=1).squeeze().cpu().numpy()
    axes[-1].imshow(pred_mask, cmap='tab10')
    axes[-1].set_title('Prediction', fontsize=10)
    axes[-1].axis('off')
    
    plt.suptitle('ROSA — Attention Gate Visualizations', fontsize=14, fontweight='bold')
    plt.tight_layout()
    plt.savefig(save_path, dpi=200, bbox_inches='tight')
    plt.close()
    print(f"  ✓ Saved: {save_path}")


# =============================================================================
# TRAINING LOOP
# =============================================================================

def train_one_epoch(model, loader, criterion, optimizer, scaler, device, use_amp):
    """Train for one epoch."""
    model.train()
    running_loss = 0.0
    running_dice = 0.0
    num_batches = 0
    
    for images, masks in loader:
        images = images.to(device, non_blocking=True)
        masks = masks.to(device, non_blocking=True)
        
        optimizer.zero_grad(set_to_none=True)
        
        with autocast('cuda', enabled=use_amp):
            outputs = model(images)
            loss = criterion(outputs, masks)
        
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        scaler.step(optimizer)
        scaler.update()
        
        # Quick dice computation
        pred = outputs.argmax(dim=1)
        dice_scores = dice_coefficient(pred, masks, CONFIG["num_classes"])
        mean_dice = np.mean(list(dice_scores.values())) if dice_scores else 0.0
        
        running_loss += loss.item()
        running_dice += mean_dice
        num_batches += 1
    
    return running_loss / num_batches, running_dice / num_batches


@torch.no_grad()
def validate(model, loader, criterion, device, use_amp, num_classes, class_names):
    """Validate and compute per-class metrics."""
    model.eval()
    running_loss = 0.0
    num_batches = 0
    
    all_dice = {c: [] for c in range(1, num_classes)}  # Skip background
    all_iou = {c: [] for c in range(1, num_classes)}
    total_correct = 0
    total_pixels = 0
    
    for images, masks in loader:
        images = images.to(device, non_blocking=True)
        masks = masks.to(device, non_blocking=True)
        
        with autocast('cuda', enabled=use_amp):
            outputs = model(images)
            loss = criterion(outputs, masks)
        
        pred = outputs.float().argmax(dim=1)
        
        running_loss += loss.item()
        num_batches += 1
        
        # Per-class metrics
        for c in range(1, num_classes):
            dice_scores = dice_coefficient(pred, masks, num_classes)
            iou_scores_val = iou_score(pred, masks, num_classes)
            if c in dice_scores:
                all_dice[c].append(dice_scores[c])
            if c in iou_scores_val:
                all_iou[c].append(iou_scores_val[c])
        
        total_correct += (pred == masks).sum().item()
        total_pixels += masks.numel()
    
    # Aggregate
    per_class = {}
    for c in range(1, num_classes):
        name = class_names[c] if c < len(class_names) else f"Class_{c}"
        per_class[name] = {
            "dice": float(np.mean(all_dice[c])) if all_dice[c] else 0.0,
            "iou": float(np.mean(all_iou[c])) if all_iou[c] else 0.0,
        }
    
    mean_dice = np.mean([v["dice"] for v in per_class.values()])
    mean_iou = np.mean([v["iou"] for v in per_class.values()])
    pix_acc = total_correct / total_pixels
    
    return {
        "loss": running_loss / num_batches,
        "mean_dice": float(mean_dice),
        "mean_iou": float(mean_iou),
        "pixel_accuracy": float(pix_acc),
        "per_class": per_class,
    }


# =============================================================================
# MAIN TRAINING
# =============================================================================

def train(cfg):
    """Main training pipeline for Attention U-Net."""
    
    print("\n" + "=" * 60)
    print("  ROSA Clinical Atlas — Attention U-Net v2")
    print(f"  {cfg['num_classes']}-class segmentation: {cfg['class_names']}")
    print("=" * 60)
    
    device = get_device()
    torch.manual_seed(cfg["random_seed"])
    np.random.seed(cfg["random_seed"])
    
    # Output directory
    output_dir = Path(cfg["output_dir"]) if cfg["output_dir"] else (
        Path(__file__).resolve().parent.parent.parent / "models" / "attention-unet" / "outputs"
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"  📂 Output: {output_dir}")
    
    # ---- Load data ----
    print("\n📦 Loading dataset...")
    data_dir = cfg["data_dir"]
    if not data_dir:
        print("\n  ❌ ERROR: Set CONFIG['data_dir'] to your dataset path!")
        print("  Expected structure:")
        print("    data_dir/")
        print("    ├── images/          # Grayscale slices (.png/.npy)")
        print("    └── masks/           # Integer label masks (.png/.npy)")
        print("  OR:")
        print("    data_dir/")
        print("    ├── train/")
        print("    │   ├── images/")
        print("    │   └── masks/")
        print("    └── val/")
        print("        ├── images/")
        print("        └── masks/")
        print(f"\n  Mask values: {dict(enumerate(cfg['class_names']))}")
        return
    
    data_dir = Path(data_dir)
    
    # Check for pre-split structure
    if (data_dir / "train" / "images").exists():
        print("  ✓ Found pre-split train/val directories")
        train_dataset = SegmentationDataset(
            data_dir / "train" / "images",
            data_dir / "train" / "masks",
            cfg["input_size"], augment=True
        )
        val_dataset = SegmentationDataset(
            data_dir / "val" / "images",
            data_dir / "val" / "masks",
            cfg["input_size"], augment=False
        )
    elif (data_dir / "images").exists() and (data_dir / "masks").exists():
        print("  ✓ Found flat images/masks structure — will auto-split")
        full_dataset = SegmentationDataset(
            data_dir / "images",
            data_dir / "masks",
            cfg["input_size"], augment=False
        )
        
        # Split
        total = len(full_dataset)
        val_size = int(total * cfg["val_split"])
        train_size = total - val_size
        
        from torch.utils.data import random_split
        train_subset, val_subset = random_split(
            full_dataset, [train_size, val_size],
            generator=torch.Generator().manual_seed(cfg["random_seed"])
        )
        
        # Wrap subsets with augmentation control
        class AugmentedSubset(Dataset):
            def __init__(self, subset, augment):
                self.subset = subset
                self.augment = augment
                self.base = subset.dataset
            def __len__(self):
                return len(self.subset)
            def __getitem__(self, idx):
                orig_aug = self.base.augment
                self.base.augment = self.augment
                item = self.subset[idx]
                self.base.augment = orig_aug
                return item
        
        train_dataset = AugmentedSubset(train_subset, True)
        val_dataset = AugmentedSubset(val_subset, False)
    else:
        print("  ❌ Cannot find valid dataset structure. See instructions above.")
        return
    
    print(f"  📊 Train: {len(train_dataset)} | Val: {len(val_dataset)}")
    
    # Data loaders
    train_loader = DataLoader(
        train_dataset, batch_size=cfg["batch_size"], shuffle=True,
        num_workers=cfg["num_workers"], pin_memory=True, drop_last=True
    )
    val_loader = DataLoader(
        val_dataset, batch_size=cfg["batch_size"],
        num_workers=cfg["num_workers"], pin_memory=True
    )
    
    # ---- Model ----
    print("\n🧠 Creating Attention U-Net v2...")
    model = AttentionUNet(
        in_channels=cfg["input_channels"],
        num_classes=cfg["num_classes"],
        init_features=cfg["init_features"]
    ).to(device)
    
    total_params = sum(p.numel() for p in model.parameters())
    trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"  📊 Parameters: {trainable_params:,} trainable / {total_params:,} total")
    print(f"  📊 Model size: ~{total_params * 4 / 1024**2:.1f} MB")
    
    # ---- Loss, optimizer, scheduler ----
    criterion = CombinedLoss(
        num_classes=cfg["num_classes"],
        dice_weight=cfg["dice_weight"],
        ce_weight=cfg["ce_weight"],
        ignore_bg=True
    ).to(device)
    
    optimizer = optim.AdamW(
        model.parameters(),
        lr=cfg["lr"],
        weight_decay=cfg["weight_decay"]
    )
    
    scheduler = optim.lr_scheduler.CosineAnnealingLR(
        optimizer, T_max=cfg["epochs"], eta_min=1e-6
    )
    
    scaler = GradScaler('cuda', enabled=cfg["use_amp"])
    early_stop = EarlyStopping(patience=cfg["early_stop_patience"], mode='max')
    timer = TrainingTimer(cfg["epochs"], slot_minutes=60)
    
    # ---- Training ----
    print(f"\n🚀 Starting training — {cfg['epochs']} epochs max")
    timer.start()
    
    best_dice = 0.0
    best_model_state = None
    best_epoch = 0
    history = {
        'train_loss': [], 'train_dice': [],
        'val_loss': [], 'val_dice': [],
        'lr': []
    }
    per_class_history = []
    
    for epoch in range(cfg["epochs"]):
        t0 = time.time()
        
        train_loss, train_dice = train_one_epoch(
            model, train_loader, criterion, optimizer, scaler, device, cfg["use_amp"]
        )
        
        val_result = validate(
            model, val_loader, criterion, device, cfg["use_amp"],
            cfg["num_classes"], cfg["class_names"]
        )
        
        scheduler.step()
        current_lr = optimizer.param_groups[0]['lr']
        
        # Log
        history['train_loss'].append(train_loss)
        history['train_dice'].append(train_dice)
        history['val_loss'].append(val_result['loss'])
        history['val_dice'].append(val_result['mean_dice'])
        history['lr'].append(current_lr)
        per_class_history.append(val_result['per_class'])
        
        epoch_time = time.time() - t0
        
        # Per-class dice string
        class_str = " | ".join([
            f"{name[:3]}: {info['dice']:.4f}"
            for name, info in val_result['per_class'].items()
        ])
        
        # Save best
        improved = ""
        if val_result['mean_dice'] > best_dice:
            best_dice = val_result['mean_dice']
            best_model_state = copy.deepcopy(model.state_dict())
            best_epoch = epoch + 1
            torch.save(model.state_dict(), output_dir / "best_model.pth")
            improved = " ★"
        
        print(
            f"  Epoch {epoch+1:3d}/{cfg['epochs']} │ "
            f"Train: {train_dice:.4f} ({train_loss:.4f}) │ "
            f"Val Dice: {val_result['mean_dice']:.4f} │ "
            f"{class_str} │ "
            f"Pix: {val_result['pixel_accuracy']:.4f} │ "
            f"{epoch_time:.1f}s{improved}"
        )
        
        timer.log_epoch(epoch)
        
        if early_stop(val_result['mean_dice']):
            print(f"\n  ⏹ Early stopping at epoch {epoch+1}")
            break
    
    total_time = timer.summary()
    
    # ---- Final Evaluation ----
    print("\n📊 Final evaluation...")
    if best_model_state:
        model.load_state_dict(best_model_state)
    
    final_result = validate(
        model, val_loader, criterion, device, cfg["use_amp"],
        cfg["num_classes"], cfg["class_names"]
    )
    
    print(f"\n  ┌─────────────────────────────────────────────┐")
    print(f"  │  Attention U-Net v2 — Final Results          │")
    print(f"  ├─────────────────────────────────────────────┤")
    print(f"  │  Mean Dice:       {final_result['mean_dice']:.4f}                     │")
    print(f"  │  Mean IoU:        {final_result['mean_iou']:.4f}                     │")
    print(f"  │  Pixel Accuracy:  {final_result['pixel_accuracy']:.4f}                     │")
    print(f"  ├─────────────────────────────────────────────┤")
    for name, info in final_result['per_class'].items():
        print(f"  │  {name:20s}  Dice: {info['dice']:.4f}  IoU: {info['iou']:.4f} │")
    print(f"  └─────────────────────────────────────────────┘")
    
    # ---- Visualizations ----
    print("\n🎨 Generating visualizations...")
    
    plot_training_curves(
        history['train_dice'], history['val_dice'], 'Dice Score',
        output_dir / "training_curves.png"
    )
    
    # Get base dataset for visualization (no augmentation)
    viz_dataset = val_dataset
    if hasattr(val_dataset, 'subset'):
        viz_dataset = val_dataset
    
    try:
        visualize_predictions(
            model, viz_dataset, device, cfg["class_names"],
            output_dir / "sample_predictions.png",
            num_samples=4, use_amp=cfg["use_amp"]
        )
    except Exception as e:
        print(f"  ⚠️ Prediction visualization failed: {e}")
    
    try:
        visualize_attention_maps(
            model, viz_dataset, device,
            output_dir / "attention_visualization.png",
            use_amp=cfg["use_amp"]
        )
    except Exception as e:
        print(f"  ⚠️ Attention visualization failed: {e}")
    
    # ---- Save Training Log ----
    log_data = {
        'epoch': list(range(1, len(history['train_loss']) + 1)),
        'train_loss': history['train_loss'],
        'train_dice': history['train_dice'],
        'val_loss': history['val_loss'],
        'val_dice': history['val_dice'],
        'lr': history['lr'],
    }
    # Add per-class dice columns
    for cls_name in cfg["class_names"][1:]:  # Skip background
        log_data[f"{cls_name.lower()}_dice"] = [
            h.get(cls_name, {}).get("dice", 0.0) for h in per_class_history
        ]
    
    pd.DataFrame(log_data).to_csv(output_dir / "training_log.csv", index=False)
    
    # ---- Save Metrics JSON ----
    metrics = {
        "model": "Attention U-Net v2",
        "task": "Knee Bone Segmentation",
        "num_classes": cfg["num_classes"],
        "class_names": cfg["class_names"],
        "total_parameters": total_params,
        "epochs": len(history['train_loss']),
        "best_epoch": best_epoch,
        "mean_dice": final_result["mean_dice"],
        "mean_iou": final_result["mean_iou"],
        "pixel_accuracy": final_result["pixel_accuracy"],
        "per_class": final_result["per_class"],
        "training_time_min": total_time,
        "device": str(device),
    }
    save_metrics_json(metrics, output_dir / "metrics.json")
    
    # ---- Save metrics report text ----
    with open(output_dir / "metrics_report.txt", "w") as f:
        f.write("ROSA Clinical Atlas — Attention U-Net v2 Metrics Report\n")
        f.write("=" * 55 + "\n\n")
        f.write(f"Mean Dice:      {final_result['mean_dice']:.4f}\n")
        f.write(f"Mean IoU:       {final_result['mean_iou']:.4f}\n")
        f.write(f"Pixel Accuracy: {final_result['pixel_accuracy']:.4f}\n\n")
        f.write("Per-Class Results:\n")
        for name, info in final_result['per_class'].items():
            f.write(f"  {name:20s}  Dice: {info['dice']:.4f}  IoU: {info['iou']:.4f}\n")
    
    print("\n" + "=" * 60)
    print(f"  ✅ TRAINING COMPLETE")
    print(f"  Best Dice:    {best_dice:.4f} (epoch {best_epoch})")
    print(f"  Time:         {total_time:.1f} minutes")
    print(f"  Outputs:      {output_dir}")
    print("=" * 60 + "\n")


# =============================================================================
# ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="ROSA Attention U-Net v2 Training")
    parser.add_argument("--data_dir", type=str, default="", help="Path to segmentation dataset")
    parser.add_argument("--output_dir", type=str, default="", help="Path to save outputs")
    parser.add_argument("--num_classes", type=int, default=4, help="Number of segmentation classes")
    parser.add_argument("--epochs", type=int, default=30, help="Number of epochs")
    parser.add_argument("--batch_size", type=int, default=8, help="Batch size (8 for 8GB VRAM)")
    parser.add_argument("--lr", type=float, default=1e-3, help="Learning rate")
    args = parser.parse_args()
    
    if args.data_dir:
        CONFIG["data_dir"] = args.data_dir
    if args.output_dir:
        CONFIG["output_dir"] = args.output_dir
    if args.num_classes:
        CONFIG["num_classes"] = args.num_classes
    if args.epochs:
        CONFIG["epochs"] = args.epochs
    if args.batch_size:
        CONFIG["batch_size"] = args.batch_size
    if args.lr:
        CONFIG["lr"] = args.lr
    
    train(CONFIG)
