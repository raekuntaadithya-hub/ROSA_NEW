# ============================================================================
# ROSA Knee - Attention U-Net v2 Training (Self-Contained)
# Single-file trainer - NO external dependencies needed
#
# Works with your OAI-ZIB dataset: 500 PNG image/mask pairs
# Mask values: 0=Background, 1=Femur, 2=Tibia, 3=Patella
#
# USAGE:
#   python train_unet_standalone.py --data_dir "PATH_TO_FOLDER_WITH_images_AND_masks"
#
# Your dataset path:
#   python train_unet_standalone.py --data_dir "C:\Users\sanja\OneDrive\Desktop\sdc rosa\training\attention_unet_segmentation"
#
# On college JupyterHub:
#   python train_unet_standalone.py --data_dir "/home/user/dataset"
#
# Outputs saved to: ./outputs/ (or specify --output_dir)
# ============================================================================

import os
import sys
import json
import time
import copy
import math
import argparse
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
from torch.utils.data import DataLoader, Dataset, random_split
from torch.amp import autocast, GradScaler
from PIL import Image


# =============================================================================
# CONFIG - Change these or use CLI args
# =============================================================================

DEFAULT_CONFIG = {
    "data_dir": "",            # REQUIRED: folder with images/ and masks/ subfolders
    "output_dir": "",          # Where to save outputs (default: ./outputs/)
    "num_classes": 4,          # 0=BG, 1=Femur, 2=Tibia, 3=Patella
    "class_names": ["Background", "Femur", "Tibia", "Patella"],
    "input_size": 256,         # Resize images to this
    "init_features": 64,       # Base channels (64->128->256->512->1024)
    "batch_size": 8,           # 8 for 8GB VRAM, 16 for 24GB
    "epochs": 30,
    "lr": 1e-3,
    "weight_decay": 5e-5,
    "val_split": 0.15,
    "early_stop_patience": 8,
    "num_workers": 0 if os.name == 'nt' else 4,
    "use_amp": True,           # Mixed precision
    "seed": 42,
}


# =============================================================================
# ATTENTION U-NET ARCHITECTURE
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
            nn.ReLU(inplace=True),
        )
    def forward(self, x):
        return self.block(x)


class AttentionGate(nn.Module):
    """
    Additive Attention Gate (Oktay et al., 2018).
    alpha = sigma(psi(ReLU(W_g*g + W_x*x)))
    Suppresses irrelevant features, highlights bone boundaries.
    """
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


class AttentionUNet(nn.Module):
    """
    4-Level Encoder-Decoder with Attention Gates.
    Encoder: 1->64->128->256->512, Bottleneck: 512->1024
    Decoder: 1024->512->256->128->64 -> num_classes
    ~31.4M parameters
    """
    def __init__(self, in_channels=1, num_classes=4, init_features=64):
        super().__init__()
        f = init_features

        # Encoder
        self.enc1 = ConvBlock(in_channels, f)
        self.enc2 = ConvBlock(f, f*2)
        self.enc3 = ConvBlock(f*2, f*4)
        self.enc4 = ConvBlock(f*4, f*8)
        self.pool = nn.MaxPool2d(2, 2)

        # Bottleneck
        self.bottleneck = ConvBlock(f*8, f*16)

        # Decoder + Attention Gates
        self.up4 = nn.ConvTranspose2d(f*16, f*8, 2, stride=2)
        self.ag4 = AttentionGate(f*8, f*8, f*4)
        self.dec4 = ConvBlock(f*16, f*8)

        self.up3 = nn.ConvTranspose2d(f*8, f*4, 2, stride=2)
        self.ag3 = AttentionGate(f*4, f*4, f*2)
        self.dec3 = ConvBlock(f*8, f*4)

        self.up2 = nn.ConvTranspose2d(f*4, f*2, 2, stride=2)
        self.ag2 = AttentionGate(f*2, f*2, f)
        self.dec2 = ConvBlock(f*4, f*2)

        self.up1 = nn.ConvTranspose2d(f*2, f, 2, stride=2)
        self.ag1 = AttentionGate(f, f, f//2)
        self.dec1 = ConvBlock(f*2, f)

        self.out_conv = nn.Conv2d(f, num_classes, 1)

    def forward(self, x):
        e1 = self.enc1(x)
        e2 = self.enc2(self.pool(e1))
        e3 = self.enc3(self.pool(e2))
        e4 = self.enc4(self.pool(e3))

        b = self.bottleneck(self.pool(e4))

        d4 = self.up4(b)
        d4 = self.dec4(torch.cat([d4, self.ag4(d4, e4)], dim=1))

        d3 = self.up3(d4)
        d3 = self.dec3(torch.cat([d3, self.ag3(d3, e3)], dim=1))

        d2 = self.up2(d3)
        d2 = self.dec2(torch.cat([d2, self.ag2(d2, e2)], dim=1))

        d1 = self.up1(d2)
        d1 = self.dec1(torch.cat([d1, self.ag1(d1, e1)], dim=1))

        return self.out_conv(d1)


# =============================================================================
# LOSSES
# =============================================================================

class DiceLoss(nn.Module):
    def __init__(self, num_classes, smooth=1.0):
        super().__init__()
        self.num_classes = num_classes
        self.smooth = smooth

    def forward(self, logits, targets):
        probs = torch.softmax(logits, dim=1)
        targets_oh = nn.functional.one_hot(targets.long(), self.num_classes).permute(0,3,1,2).float()
        dice_sum = 0.0
        count = 0
        for c in range(1, self.num_classes):  # skip background
            p = probs[:, c]
            t = targets_oh[:, c]
            inter = (p * t).sum()
            union = p.sum() + t.sum()
            dice_sum += (2.0 * inter + self.smooth) / (union + self.smooth)
            count += 1
        return 1.0 - (dice_sum / count)


class CombinedLoss(nn.Module):
    def __init__(self, num_classes):
        super().__init__()
        self.dice = DiceLoss(num_classes)
        self.ce = nn.CrossEntropyLoss(label_smoothing=0.05)

    def forward(self, logits, targets):
        return 0.5 * self.dice(logits, targets) + 0.5 * self.ce(logits, targets.long())


# =============================================================================
# DATASET
# =============================================================================

class KneeSegDataset(Dataset):
    """
    Loads PNG image/mask pairs from images/ and masks/ folders.
    Mask pixel values: 0=Background, 1=Femur, 2=Tibia, 3=Patella
    """
    def __init__(self, image_dir, mask_dir, input_size=256, augment=False):
        self.input_size = input_size
        self.augment = augment
        exts = {'.png', '.jpg', '.jpeg', '.tiff', '.tif', '.bmp', '.npy'}

        image_files = sorted([f for f in Path(image_dir).iterdir() if f.suffix.lower() in exts])
        self.pairs = []
        for img_f in image_files:
            mask_f = Path(mask_dir) / img_f.name
            if mask_f.exists():
                self.pairs.append((str(img_f), str(mask_f)))
            else:
                for ext in exts:
                    mask_f2 = Path(mask_dir) / (img_f.stem + ext)
                    if mask_f2.exists():
                        self.pairs.append((str(img_f), str(mask_f2)))
                        break

        if not self.pairs:
            raise FileNotFoundError(f"No image-mask pairs found in {image_dir} / {mask_dir}")
        print(f"  Found {len(self.pairs)} image-mask pairs")

    def __len__(self):
        return len(self.pairs)

    def __getitem__(self, idx):
        img_path, mask_path = self.pairs[idx]

        # Load
        if img_path.endswith('.npy'):
            image = np.load(img_path).astype(np.float32)
        else:
            image = np.array(Image.open(img_path).convert('L')).astype(np.float32)

        if mask_path.endswith('.npy'):
            mask = np.load(mask_path).astype(np.int64)
        else:
            mask = np.array(Image.open(mask_path)).astype(np.int64)
            if mask.ndim == 3:
                mask = mask[:, :, 0]

        # Resize
        if image.shape[0] != self.input_size or image.shape[1] != self.input_size:
            image = np.array(Image.fromarray(image).resize(
                (self.input_size, self.input_size), Image.BILINEAR
            )).astype(np.float32)
            mask = np.array(Image.fromarray(mask.astype(np.uint8)).resize(
                (self.input_size, self.input_size), Image.NEAREST
            )).astype(np.int64)

        # Z-score normalize
        std = image.std() + 1e-8
        image = (image - image.mean()) / std

        # Augmentation
        if self.augment:
            if np.random.random() > 0.5:
                image = np.fliplr(image).copy()
                mask = np.fliplr(mask).copy()
            if np.random.random() > 0.5:
                image = np.flipud(image).copy()
                mask = np.flipud(mask).copy()
            k = np.random.randint(0, 4)
            image = np.rot90(image, k).copy()
            mask = np.rot90(mask, k).copy()
            if np.random.random() > 0.5:
                image = image + np.random.uniform(-0.1, 0.1)
            if np.random.random() > 0.7:
                image = image + np.random.normal(0, 0.05, image.shape).astype(np.float32)

        return torch.from_numpy(image).unsqueeze(0).float(), torch.from_numpy(mask).long()


# =============================================================================
# METRICS
# =============================================================================

def compute_dice(pred, target, num_classes):
    """Per-class Dice scores (skipping background)."""
    scores = {}
    for c in range(1, num_classes):
        p = (pred == c).float()
        t = (target == c).float()
        inter = (p * t).sum()
        union = p.sum() + t.sum()
        scores[c] = (2.0 * inter / (union + 1e-8)).item() if union > 0 else 1.0
    return scores


def compute_iou(pred, target, num_classes):
    """Per-class IoU scores (skipping background)."""
    scores = {}
    for c in range(1, num_classes):
        p = (pred == c).float()
        t = (target == c).float()
        inter = (p * t).sum()
        union = p.sum() + t.sum() - inter
        scores[c] = (inter / (union + 1e-8)).item() if union > 0 else 1.0
    return scores


# =============================================================================
# TRAINING
# =============================================================================

def train_epoch(model, loader, criterion, optimizer, scaler, device, use_amp, num_classes):
    model.train()
    total_loss = 0.0
    total_dice = 0.0
    n = 0
    for images, masks in loader:
        images = images.to(device, non_blocking=True)
        masks = masks.to(device, non_blocking=True)

        optimizer.zero_grad(set_to_none=True)
        with autocast('cuda', enabled=use_amp):
            out = model(images)
            loss = criterion(out, masks)

        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        scaler.step(optimizer)
        scaler.update()

        pred = out.argmax(dim=1)
        dice = compute_dice(pred, masks, num_classes)
        total_loss += loss.item()
        total_dice += np.mean(list(dice.values()))
        n += 1
    return total_loss / n, total_dice / n


@torch.no_grad()
def validate_epoch(model, loader, criterion, device, use_amp, num_classes, class_names):
    model.eval()
    total_loss = 0.0
    n = 0
    all_dice = {c: [] for c in range(1, num_classes)}
    all_iou = {c: [] for c in range(1, num_classes)}
    correct = 0
    total_px = 0

    for images, masks in loader:
        images = images.to(device, non_blocking=True)
        masks = masks.to(device, non_blocking=True)

        with autocast('cuda', enabled=use_amp):
            out = model(images)
            loss = criterion(out, masks)

        pred = out.float().argmax(dim=1)
        total_loss += loss.item()
        n += 1
        correct += (pred == masks).sum().item()
        total_px += masks.numel()

        dice = compute_dice(pred, masks, num_classes)
        iou = compute_iou(pred, masks, num_classes)
        for c in range(1, num_classes):
            if c in dice: all_dice[c].append(dice[c])
            if c in iou: all_iou[c].append(iou[c])

    per_class = {}
    for c in range(1, num_classes):
        name = class_names[c] if c < len(class_names) else f"Class_{c}"
        per_class[name] = {
            "dice": float(np.mean(all_dice[c])) if all_dice[c] else 0.0,
            "iou": float(np.mean(all_iou[c])) if all_iou[c] else 0.0,
        }

    return {
        "loss": total_loss / n,
        "mean_dice": float(np.mean([v["dice"] for v in per_class.values()])),
        "mean_iou": float(np.mean([v["iou"] for v in per_class.values()])),
        "pixel_accuracy": correct / total_px,
        "per_class": per_class,
    }


# =============================================================================
# VISUALIZATION
# =============================================================================

def save_predictions_plot(model, dataset, device, class_names, save_path, use_amp, num_samples=4):
    model.eval()
    colors = [[0,0,0], [232,185,96], [96,168,232], [120,216,158], [216,120,120]]
    nc = len(class_names)
    indices = np.linspace(0, len(dataset)-1, num_samples, dtype=int)

    fig, axes = plt.subplots(num_samples, 4, figsize=(16, 4*num_samples))
    if num_samples == 1: axes = axes[np.newaxis, :]

    for i, idx in enumerate(indices):
        image, mask = dataset[idx]
        with torch.no_grad(), autocast('cuda', enabled=use_amp):
            pred = model(image.unsqueeze(0).to(device)).argmax(dim=1).squeeze().cpu().numpy()

        img_np = image.squeeze().numpy()
        mask_np = mask.numpy()

        gt_col = np.zeros((*mask_np.shape, 3), dtype=np.uint8)
        pr_col = np.zeros((*pred.shape, 3), dtype=np.uint8)
        for c in range(nc):
            gt_col[mask_np == c] = colors[c][:3]
            pr_col[pred == c] = colors[c][:3]

        axes[i,0].imshow(img_np, cmap='gray'); axes[i,0].set_title('Input')
        axes[i,1].imshow(gt_col); axes[i,1].set_title('Ground Truth')
        axes[i,2].imshow(pr_col); axes[i,2].set_title('Prediction')

        img_rgb = np.stack([img_np]*3, axis=-1)
        img_rgb = (img_rgb - img_rgb.min()) / (img_rgb.max() - img_rgb.min() + 1e-8)
        overlay = (0.6*img_rgb + 0.4*pr_col/255.0).clip(0,1)
        axes[i,3].imshow(overlay); axes[i,3].set_title('Overlay')

        for j in range(4): axes[i,j].axis('off')

    plt.suptitle('ROSA Clinical Atlas - Attention U-Net Segmentation', fontsize=14, fontweight='bold')
    plt.tight_layout()
    plt.savefig(save_path, dpi=200, bbox_inches='tight')
    plt.close()
    print(f"  [SAVED] {save_path}")


def save_training_curves(train_vals, val_vals, metric_name, save_path):
    fig, ax = plt.subplots(1, 1, figsize=(10, 6))
    epochs = range(1, len(train_vals)+1)
    ax.plot(epochs, train_vals, 'o-', color='#0e8f86', linewidth=2, markersize=4, label=f'Train {metric_name}')
    ax.plot(epochs, val_vals, 's-', color='#e85d3a', linewidth=2, markersize=4, label=f'Val {metric_name}')

    best_idx = int(np.argmax(val_vals))
    ax.axhline(y=val_vals[best_idx], color='#e85d3a', linestyle='--', alpha=0.4)
    ax.annotate(f'Best: {val_vals[best_idx]:.4f} (epoch {best_idx+1})',
                xy=(best_idx+1, val_vals[best_idx]), fontsize=10,
                bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor='#e85d3a', alpha=0.8))

    ax.set_xlabel('Epoch', fontsize=12)
    ax.set_ylabel(metric_name, fontsize=12)
    ax.set_title(f'ROSA Clinical Atlas - {metric_name}', fontsize=14, fontweight='bold')
    ax.legend(fontsize=11)
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(save_path, dpi=200, bbox_inches='tight')
    plt.close()
    print(f"  [SAVED] {save_path}")


# =============================================================================
# MAIN
# =============================================================================

def main(cfg):
    print("\n" + "="*60)
    print("  ROSA Clinical Atlas - Attention U-Net v2 Training")
    print(f"  {cfg['num_classes']}-class: {cfg['class_names']}")
    print("="*60)

    # Device
    if torch.cuda.is_available():
        device = torch.device('cuda')
        gname = torch.cuda.get_device_name(0)
        try:
            gmem = torch.cuda.get_device_properties(0).total_memory / 1024**3
            print(f"  [GPU] {gname} ({gmem:.1f} GB)")
        except:
            print(f"  [GPU] {gname}")
    else:
        device = torch.device('cpu')
        print("  [WARNING] No GPU - using CPU")

    torch.manual_seed(cfg["seed"])
    np.random.seed(cfg["seed"])

    # Output dir
    out_dir = Path(cfg["output_dir"]) if cfg["output_dir"] else Path("./outputs")
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"  [OUTPUT] {out_dir.resolve()}")

    # Dataset
    data_dir = Path(cfg["data_dir"])
    img_dir = data_dir / "images"
    msk_dir = data_dir / "masks"

    if not img_dir.exists() or not msk_dir.exists():
        print(f"\n  [ERROR] Cannot find images/ and masks/ in: {data_dir}")
        print(f"  Expected:")
        print(f"    {data_dir}/images/   (grayscale PNG slices)")
        print(f"    {data_dir}/masks/    (integer label PNG masks)")
        return

    full_dataset = KneeSegDataset(img_dir, msk_dir, cfg["input_size"], augment=False)

    # Split
    total = len(full_dataset)
    val_size = int(total * cfg["val_split"])
    train_size = total - val_size
    train_sub, val_sub = random_split(
        full_dataset, [train_size, val_size],
        generator=torch.Generator().manual_seed(cfg["seed"])
    )
    print(f"  [DATA] Train: {train_size} | Val: {val_size}")

    # Wrap with augmentation
    class AugWrap(Dataset):
        def __init__(self, subset, aug):
            self.subset = subset
            self.aug = aug
        def __len__(self):
            return len(self.subset)
        def __getitem__(self, idx):
            old = self.subset.dataset.augment
            self.subset.dataset.augment = self.aug
            item = self.subset[idx]
            self.subset.dataset.augment = old
            return item

    train_loader = DataLoader(AugWrap(train_sub, True), batch_size=cfg["batch_size"],
                              shuffle=True, num_workers=cfg["num_workers"],
                              pin_memory=True, drop_last=True)
    val_loader = DataLoader(AugWrap(val_sub, False), batch_size=cfg["batch_size"],
                            num_workers=cfg["num_workers"], pin_memory=True)

    # Model
    print("\n  [MODEL] Creating Attention U-Net v2...")
    model = AttentionUNet(in_channels=1, num_classes=cfg["num_classes"],
                          init_features=cfg["init_features"]).to(device)
    total_params = sum(p.numel() for p in model.parameters())
    print(f"  [MODEL] {total_params:,} parameters ({total_params*4/1024**2:.1f} MB)")

    # Loss, optimizer, scheduler
    criterion = CombinedLoss(cfg["num_classes"]).to(device)
    optimizer = optim.AdamW(model.parameters(), lr=cfg["lr"], weight_decay=cfg["weight_decay"])
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=cfg["epochs"], eta_min=1e-6)
    scaler = GradScaler('cuda', enabled=cfg["use_amp"])

    # Training loop
    print(f"\n  [TRAIN] Starting {cfg['epochs']} epochs...\n")
    start_time = time.time()

    best_dice = 0.0
    best_state = None
    best_epoch = 0
    patience_counter = 0

    history = {'train_loss':[], 'train_dice':[], 'val_loss':[], 'val_dice':[], 'lr':[]}
    per_class_log = []

    for epoch in range(cfg["epochs"]):
        t0 = time.time()

        tr_loss, tr_dice = train_epoch(
            model, train_loader, criterion, optimizer, scaler,
            device, cfg["use_amp"], cfg["num_classes"]
        )

        val = validate_epoch(
            model, val_loader, criterion, device, cfg["use_amp"],
            cfg["num_classes"], cfg["class_names"]
        )

        scheduler.step()
        lr = optimizer.param_groups[0]['lr']

        history['train_loss'].append(tr_loss)
        history['train_dice'].append(tr_dice)
        history['val_loss'].append(val['loss'])
        history['val_dice'].append(val['mean_dice'])
        history['lr'].append(lr)
        per_class_log.append(val['per_class'])

        et = time.time() - t0
        cls_str = " | ".join([f"{n[:3]}:{v['dice']:.4f}" for n,v in val['per_class'].items()])

        star = ""
        if val['mean_dice'] > best_dice:
            best_dice = val['mean_dice']
            best_state = copy.deepcopy(model.state_dict())
            best_epoch = epoch + 1
            torch.save(model.state_dict(), out_dir / "best_model.pth")
            star = " *BEST*"
            patience_counter = 0
        else:
            patience_counter += 1

        elapsed_total = (time.time() - start_time) / 60
        eta = (elapsed_total / (epoch+1)) * (cfg["epochs"] - epoch - 1)

        print(
            f"  Epoch {epoch+1:3d}/{cfg['epochs']} | "
            f"Train: {tr_dice:.4f} ({tr_loss:.4f}) | "
            f"Val: {val['mean_dice']:.4f} | "
            f"{cls_str} | "
            f"Pix: {val['pixel_accuracy']:.4f} | "
            f"{et:.1f}s | ETA: {eta:.1f}m{star}"
        )

        if patience_counter >= cfg["early_stop_patience"]:
            print(f"\n  [STOP] Early stopping at epoch {epoch+1}")
            break

    total_time = (time.time() - start_time) / 60
    print(f"\n  [DONE] Training finished in {total_time:.1f} minutes")

    # Load best model
    if best_state:
        model.load_state_dict(best_state)

    # Final evaluation
    final = validate_epoch(
        model, val_loader, criterion, device, cfg["use_amp"],
        cfg["num_classes"], cfg["class_names"]
    )

    print(f"\n  {'='*50}")
    print(f"  FINAL RESULTS (Best epoch: {best_epoch})")
    print(f"  {'='*50}")
    print(f"  Mean Dice:      {final['mean_dice']:.4f}")
    print(f"  Mean IoU:       {final['mean_iou']:.4f}")
    print(f"  Pixel Accuracy: {final['pixel_accuracy']:.4f}")
    print(f"  {'-'*50}")
    for name, info in final['per_class'].items():
        print(f"  {name:20s}  Dice: {info['dice']:.4f}  IoU: {info['iou']:.4f}")
    print(f"  {'='*50}\n")

    # Save visualizations
    print("  Generating outputs...")

    save_training_curves(history['train_dice'], history['val_dice'], 'Dice Score',
                         out_dir / "training_curves.png")

    try:
        save_predictions_plot(model, AugWrap(val_sub, False), device, cfg["class_names"],
                              out_dir / "sample_predictions.png", cfg["use_amp"])
    except Exception as e:
        print(f"  [WARN] Prediction plot failed: {e}")

    # Save training log CSV
    log_data = {
        'epoch': list(range(1, len(history['train_loss'])+1)),
        'train_loss': history['train_loss'],
        'train_dice': history['train_dice'],
        'val_loss': history['val_loss'],
        'val_dice': history['val_dice'],
        'lr': history['lr'],
    }
    for cn in cfg["class_names"][1:]:
        log_data[f"{cn.lower()}_dice"] = [h.get(cn, {}).get("dice", 0.0) for h in per_class_log]

    pd.DataFrame(log_data).to_csv(out_dir / "training_log.csv", index=False)
    print(f"  [SAVED] {out_dir / 'training_log.csv'}")

    # Save metrics JSON
    metrics = {
        "model": "Attention U-Net v2",
        "task": "Knee Bone Segmentation",
        "num_classes": cfg["num_classes"],
        "class_names": cfg["class_names"],
        "total_parameters": total_params,
        "epochs": len(history['train_loss']),
        "best_epoch": best_epoch,
        "mean_dice": final["mean_dice"],
        "mean_iou": final["mean_iou"],
        "pixel_accuracy": final["pixel_accuracy"],
        "per_class": final["per_class"],
        "training_time_min": total_time,
        "device": str(device),
        "timestamp": datetime.now().isoformat(),
    }
    with open(out_dir / "metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)
    print(f"  [SAVED] {out_dir / 'metrics.json'}")

    # Save report
    with open(out_dir / "metrics_report.txt", "w") as f:
        f.write("ROSA Clinical Atlas - Attention U-Net v2\n")
        f.write("="*45 + "\n\n")
        f.write(f"Mean Dice:      {final['mean_dice']:.4f}\n")
        f.write(f"Mean IoU:       {final['mean_iou']:.4f}\n")
        f.write(f"Pixel Accuracy: {final['pixel_accuracy']:.4f}\n\n")
        for name, info in final['per_class'].items():
            f.write(f"  {name:20s}  Dice: {info['dice']:.4f}  IoU: {info['iou']:.4f}\n")
    print(f"  [SAVED] {out_dir / 'metrics_report.txt'}")

    print(f"\n  All outputs saved to: {out_dir.resolve()}")
    print(f"  Copy best_model.pth to models/attention-unet/outputs/ for production\n")


# =============================================================================
# ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ROSA Attention U-Net Training")
    parser.add_argument("--data_dir", type=str, required=True, help="Folder with images/ and masks/")
    parser.add_argument("--output_dir", type=str, default="", help="Where to save outputs")
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch_size", type=int, default=8, help="8 for 8GB, 16 for 24GB")
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--num_classes", type=int, default=4)
    parser.add_argument("--input_size", type=int, default=256)
    parser.add_argument("--num_workers", type=int, default=DEFAULT_CONFIG["num_workers"])
    args = parser.parse_args()

    cfg = DEFAULT_CONFIG.copy()
    cfg["data_dir"] = args.data_dir
    if args.output_dir: cfg["output_dir"] = args.output_dir
    cfg["epochs"] = args.epochs
    cfg["batch_size"] = args.batch_size
    cfg["lr"] = args.lr
    cfg["num_classes"] = args.num_classes
    cfg["input_size"] = args.input_size
    cfg["num_workers"] = args.num_workers

    main(cfg)
