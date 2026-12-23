"""
Create complete self-contained GPU training bundle with dataset, notebook, and standalone script.
"""
import os
import sys
import json
import shutil
import zipfile
from pathlib import Path

def create_notebook():
    nb = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3 (ipykernel)",
                "language": "python",
                "name": "python3"
            },
            "language_info": {
                "name": "python",
                "version": "3.10.0"
            }
        },
        "cells": []
    }

    def md(source):
        return {
            "cell_type": "markdown",
            "metadata": {},
            "source": [line + "\n" for line in source.strip().split("\n")]
        }

    def code(source):
        return {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [line + "\n" for line in source.strip().split("\n")]
        }

    # 1. Header
    nb["cells"].append(md("""# ROSA Clinical Atlas — Attention U-Net v2 Training Notebook
This notebook trains a high-precision **Attention U-Net** for 4-class knee bone segmentation:
- **Class 0:** Background
- **Class 1:** Femur
- **Class 2:** Tibia
- **Class 3:** Patella

### Hardware:
- Compatible with any GPU (NVIDIA RTX 3050/4060, RTX A5000/A6000 24GB, V100/A100, etc.)
- Uses Mixed Precision (`torch.amp`) for 2x faster training and reduced VRAM footprint."""))

    # 2. Imports & GPU Check
    nb["cells"].append(md("## 1. Imports and GPU Environment Check"))
    nb["cells"].append(code("""import os
import sys
import json
import time
import copy
import math
import random
from pathlib import Path
from datetime import datetime

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader, random_split
from torch.amp import autocast, GradScaler
from PIL import Image
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# Device Check
if torch.cuda.is_available():
    device = torch.device('cuda')
    gpu_name = torch.cuda.get_device_name(0)
    gpu_vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    print(f"[OK] GPU Detected: {gpu_name}")
    print(f"[OK] Total VRAM: {gpu_vram:.2f} GB")
else:
    device = torch.device('cpu')
    print("[WARN] No GPU detected. Running on CPU (training will be slow).")

print(f"PyTorch Version: {torch.__version__}")"""))

    # 3. Configuration
    nb["cells"].append(md("## 2. Training Configuration"))
    nb["cells"].append(code("""# Config parameters - adjust if needed
CONFIG = {
    "data_dir": "./dataset",       # Folder containing images/ and masks/
    "output_dir": "./outputs",     # Output directory for models and plots
    "num_classes": 4,             # 0=BG, 1=Femur, 2=Tibia, 3=Patella
    "class_names": ["Background", "Femur", "Tibia", "Patella"],
    "input_size": 256,            # Resize resolution
    "init_features": 64,          # Initial encoder channels
    "batch_size": 16 if torch.cuda.is_available() and torch.cuda.get_device_properties(0).total_memory > 12 * (1024**3) else 8,
    "epochs": 30,                 # Total training epochs
    "lr": 1e-3,                   # Initial learning rate
    "weight_decay": 5e-5,
    "val_split": 0.15,            # 15% validation split
    "early_stop_patience": 8,     # Early stopping patience
    "num_workers": 2 if os.name == 'posix' else 0,
    "use_amp": True,              # Automatic Mixed Precision
    "seed": 42
}

print("Configuration:")
for k, v in CONFIG.items():
    print(f"  {k:20s}: {v}")"""))

    # 4. Dataset & Augmentation
    nb["cells"].append(md("## 3. Dataset Loading & Augmentation"))
    nb["cells"].append(code("""class KneeSegDataset(Dataset):
    def __init__(self, img_dir, msk_dir, input_size=256, augment=False):
        self.img_dir = Path(img_dir)
        self.msk_dir = Path(msk_dir)
        self.input_size = input_size
        self.augment = augment

        exts = {'.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff'}
        self.img_files = sorted([f for f in self.img_dir.iterdir() if f.suffix.lower() in exts])
        self.msk_files = sorted([f for f in self.msk_dir.iterdir() if f.suffix.lower() in exts])

        if len(self.img_files) == 0:
            raise FileNotFoundError(f"No image files found in {img_dir}")
        if len(self.img_files) != len(self.msk_files):
            print(f"[WARN] Images count ({len(self.img_files)}) != Masks count ({len(self.msk_files)})")

    def __len__(self):
        return len(self.img_files)

    def __getitem__(self, idx):
        img_p = self.img_files[idx]
        msk_p = self.msk_files[idx]

        # Load image (grayscale)
        img = Image.open(img_p).convert('L')
        img = img.resize((self.input_size, self.input_size), Image.BILINEAR)
        img_arr = np.array(img, dtype=np.float32) / 255.0

        # Load mask (nearest neighbor to preserve integer IDs)
        msk = Image.open(msk_p)
        msk = msk.resize((self.input_size, self.input_size), Image.NEAREST)
        msk_arr = np.array(msk, dtype=np.int64)

        # Augmentation (training only)
        if self.augment:
            if random.random() > 0.5:
                img_arr = np.fliplr(img_arr).copy()
                msk_arr = np.fliplr(msk_arr).copy()
            if random.random() > 0.5:
                img_arr = np.flipud(img_arr).copy()
                msk_arr = np.flipud(msk_arr).copy()
            if random.random() > 0.5:
                k = random.choice([1, 2, 3])
                img_arr = np.rot90(img_arr, k).copy()
                msk_arr = np.rot90(msk_arr, k).copy()
            if random.random() > 0.5:
                gamma = random.uniform(0.8, 1.2)
                img_arr = np.clip(img_arr ** gamma, 0.0, 1.0)
            if random.random() > 0.5:
                contrast = random.uniform(0.8, 1.2)
                mean = img_arr.mean()
                img_arr = np.clip((img_arr - mean) * contrast + mean, 0.0, 1.0)

        # Standardize
        mean = img_arr.mean()
        std = img_arr.std() + 1e-7
        img_arr = (img_arr - mean) / std

        # Tensors: image is [1, H, W], mask is [H, W]
        img_tensor = torch.from_numpy(img_arr).unsqueeze(0).float()
        msk_tensor = torch.from_numpy(msk_arr).long()

        return img_tensor, msk_tensor

# Verify dataset
dataset_path = Path(CONFIG["data_dir"])
img_dir = dataset_path / "images"
msk_dir = dataset_path / "masks"

dataset = KneeSegDataset(img_dir, msk_dir, CONFIG["input_size"], augment=False)
print(f"[OK] Total dataset pairs: {len(dataset)}")

# Visualize sample slice and mask
sample_img, sample_msk = dataset[0]
fig, axes = plt.subplots(1, 3, figsize=(12, 4))
axes[0].imshow(sample_img[0], cmap='gray')
axes[0].set_title("Input Knee MRI/CT Slice")
axes[0].axis('off')

axes[1].imshow(sample_msk, cmap='tab10', vmin=0, vmax=3)
axes[1].set_title("Segmentation Mask (0:BG, 1:Femur, 2:Tibia, 3:Patella)")
axes[1].axis('off')

axes[2].imshow(sample_img[0], cmap='gray')
axes[2].imshow(sample_msk, cmap='tab10', alpha=0.5, vmin=0, vmax=3)
axes[2].set_title("Overlay")
axes[2].axis('off')
plt.tight_layout()
plt.show()"""))

    # 5. Architecture
    nb["cells"].append(md("## 4. Attention U-Net Architecture\nAdditive Attention Gates (Oktay et al., 2018) suppress irrelevant soft tissues and highlight hard bone interfaces."))
    nb["cells"].append(code("""class ConvBlock(nn.Module):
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


class AttentionUNet(nn.Module):
    def __init__(self, in_channels=1, num_classes=4, init_features=64):
        super().__init__()
        f = init_features
        # Encoder
        self.c1 = ConvBlock(in_channels, f)
        self.p1 = nn.MaxPool2d(2)

        self.c2 = ConvBlock(f, f * 2)
        self.p2 = nn.MaxPool2d(2)

        self.c3 = ConvBlock(f * 2, f * 4)
        self.p3 = nn.MaxPool2d(2)

        self.c4 = ConvBlock(f * 4, f * 8)
        self.p4 = nn.MaxPool2d(2)

        # Bridge
        self.bridge = ConvBlock(f * 8, f * 16)

        # Decoder
        self.u4 = UpBlock(f * 16, f * 8)
        self.u3 = UpBlock(f * 8, f * 4)
        self.u2 = UpBlock(f * 4, f * 2)
        self.u1 = UpBlock(f * 2, f)

        # Final head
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

# Instantiate and verify
model = AttentionUNet(1, CONFIG["num_classes"], CONFIG["init_features"]).to(device)
total_params = sum(p.numel() for p in model.parameters())
print(f"[OK] Attention U-Net initialized with {total_params:,} parameters ({total_params * 4 / 1024**2:.1f} MB)")"""))

    # 6. Loss Function & Metrics
    nb["cells"].append(md("## 5. Loss Function and Evaluation Metrics\nCombines Soft Dice Loss + Cross-Entropy Loss to handle class imbalance between small Patella and large Background."))
    nb["cells"].append(code("""class DiceLoss(nn.Module):
    def __init__(self, num_classes=4, smooth=1e-5):
        super().__init__()
        self.num_classes = num_classes
        self.smooth = smooth

    def forward(self, logits, targets):
        probs = torch.softmax(logits, dim=1)
        targets_1hot = torch.zeros_like(probs).scatter_(1, targets.unsqueeze(1), 1)

        dice_total = 0.0
        # Average across foreground classes 1, 2, 3
        for c in range(1, self.num_classes):
            p = probs[:, c].contiguous().view(-1)
            t = targets_1hot[:, c].contiguous().view(-1)
            intersection = (p * t).sum()
            dice = (2.0 * intersection + self.smooth) / (p.sum() + t.sum() + self.smooth)
            dice_total += dice
        return 1.0 - (dice_total / (self.num_classes - 1))


class CombinedLoss(nn.Module):
    def __init__(self, num_classes=4, ce_weight=0.4, dice_weight=0.6):
        super().__init__()
        self.ce = nn.CrossEntropyLoss()
        self.dice = DiceLoss(num_classes=num_classes)
        self.ce_w = ce_weight
        self.dice_w = dice_weight

    def forward(self, logits, targets):
        return self.ce_w * self.ce(logits, targets) + self.dice_w * self.dice(logits, targets)


def compute_metrics(preds, targets, num_classes=4, class_names=None):
    results = {}
    dices = []
    ious = []
    
    for c in range(num_classes):
        p_c = (preds == c)
        t_c = (targets == c)
        inter = (p_c & t_c).sum().item()
        total_p = p_c.sum().item()
        total_t = t_c.sum().item()
        union = (p_c | t_c).sum().item()

        dice = (2.0 * inter + 1e-7) / (total_p + total_t + 1e-7)
        iou = (inter + 1e-7) / (union + 1e-7)
        
        name = class_names[c] if class_names else f"Class_{c}"
        results[name] = {"dice": dice, "iou": iou}
        if c > 0: # Foreground bones only
            dices.append(dice)
            ious.append(iou)

    pixel_acc = (preds == targets).float().mean().item()
    return {
        "mean_dice": float(np.mean(dices)),
        "mean_iou": float(np.mean(ious)),
        "pixel_acc": pixel_acc,
        "per_class": results
    }"""))

    # 7. Training & Validation routines
    nb["cells"].append(md("## 6. Training and Validation Functions"))
    nb["cells"].append(code("""def train_epoch(model, loader, criterion, optimizer, scaler, device, use_amp):
    model.train()
    running_loss = 0.0
    running_dice = 0.0

    for imgs, masks in loader:
        imgs = imgs.to(device, non_blocking=True)
        masks = masks.to(device, non_blocking=True)

        optimizer.zero_grad(set_to_none=True)

        with autocast(device_type='cuda' if device.type == 'cuda' else 'cpu', enabled=use_amp):
            logits = model(imgs)
            loss = criterion(logits, masks)

        scaler.scale(loss).backward()
        scaler.step(optimizer)
        scaler.update()

        running_loss += loss.item() * imgs.size(0)
        preds = logits.argmax(dim=1)
        m = compute_metrics(preds, masks, CONFIG["num_classes"], CONFIG["class_names"])
        running_dice += m["mean_dice"] * imgs.size(0)

    total = len(loader.dataset)
    return running_loss / total, running_dice / total


@torch.no_grad()
def eval_epoch(model, loader, criterion, device, use_amp):
    model.eval()
    running_loss = 0.0
    all_preds = []
    all_targets = []

    for imgs, masks in loader:
        imgs = imgs.to(device, non_blocking=True)
        masks = masks.to(device, non_blocking=True)

        with autocast(device_type='cuda' if device.type == 'cuda' else 'cpu', enabled=use_amp):
            logits = model(imgs)
            loss = criterion(logits, masks)

        running_loss += loss.item() * imgs.size(0)
        all_preds.append(logits.argmax(dim=1).cpu())
        all_targets.append(masks.cpu())

    cat_preds = torch.cat(all_preds, dim=0)
    cat_targets = torch.cat(all_targets, dim=0)
    metrics = compute_metrics(cat_preds, cat_targets, CONFIG["num_classes"], CONFIG["class_names"])
    metrics["loss"] = running_loss / len(loader.dataset)
    return metrics"""))

    # 8. Train/Val Split & DataLoader Setup
    nb["cells"].append(md("## 7. DataLoader Setup"))
    nb["cells"].append(code("""# Split Dataset 85% train, 15% validation
total_samples = len(dataset)
val_len = int(total_samples * CONFIG["val_split"])
train_len = total_samples - val_len

torch.manual_seed(CONFIG["seed"])
train_set, val_set = random_split(dataset, [train_len, val_len])

# Augmented wrapper for training split
class AugWrap(Dataset):
    def __init__(self, subset, augment=False):
        self.subset = subset
        self.augment = augment
    def __len__(self):
        return len(self.subset)
    def __getitem__(self, idx):
        old = self.subset.dataset.augment
        self.subset.dataset.augment = self.augment
        item = self.subset[idx]
        self.subset.dataset.augment = old
        return item

train_loader = DataLoader(
    AugWrap(train_set, augment=True),
    batch_size=CONFIG["batch_size"],
    shuffle=True,
    num_workers=CONFIG["num_workers"],
    pin_memory=(device.type == 'cuda'),
    drop_last=True
)

val_loader = DataLoader(
    AugWrap(val_set, augment=False),
    batch_size=CONFIG["batch_size"],
    shuffle=False,
    num_workers=CONFIG["num_workers"],
    pin_memory=(device.type == 'cuda')
)

print(f"[OK] Training samples: {train_len} | Validation samples: {val_len}")
print(f"[OK] Batch size: {CONFIG['batch_size']} | Train batches: {len(train_loader)} | Val batches: {len(val_loader)}")"""))

    # 9. Training Loop execution
    nb["cells"].append(md("## 8. Run Training Loop with Early Stopping & Checkpointing"))
    nb["cells"].append(code("""output_dir = Path(CONFIG["output_dir"])
output_dir.mkdir(parents=True, exist_ok=True)

criterion = CombinedLoss(CONFIG["num_classes"]).to(device)
optimizer = optim.AdamW(model.parameters(), lr=CONFIG["lr"], weight_decay=CONFIG["weight_decay"])
scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=CONFIG["epochs"], eta_min=1e-6)
scaler = GradScaler(enabled=CONFIG["use_amp"])

history = {
    "train_loss": [], "train_dice": [],
    "val_loss": [], "val_dice": [],
    "lr": []
}

best_dice = 0.0
best_state = None
best_epoch = 0
patience_counter = 0

print("=" * 70)
print(f"Starting Attention U-Net Training for {CONFIG['epochs']} epochs...")
print("=" * 70)

start_time = time.time()

for epoch in range(CONFIG["epochs"]):
    ep_start = time.time()

    # Train
    tr_loss, tr_dice = train_epoch(model, train_loader, criterion, optimizer, scaler, device, CONFIG["use_amp"])
    scheduler.step()

    # Validate
    val_m = eval_epoch(model, val_loader, criterion, device, CONFIG["use_amp"])

    # Record history
    history["train_loss"].append(tr_loss)
    history["train_dice"].append(tr_dice)
    history["val_loss"].append(val_m["loss"])
    history["val_dice"].append(val_m["mean_dice"])
    history["lr"].append(optimizer.param_groups[0]["lr"])

    ep_time = time.time() - ep_start
    star = ""

    # Checkpoint best model
    if val_m["mean_dice"] > best_dice:
        best_dice = val_m["mean_dice"]
        best_epoch = epoch + 1
        best_state = copy.deepcopy(model.state_dict())
        torch.save(best_state, output_dir / "best_model.pth")
        star = " -> *BEST MODEL SAVED*"
        patience_counter = 0
    else:
        patience_counter += 1

    per_class_str = " | ".join([f"{cn[:3]}: {val_m['per_class'][cn]['dice']:.3f}" for cn in CONFIG["class_names"][1:]])

    print(f"Epoch [{epoch+1:2d}/{CONFIG['epochs']:2d}] ({ep_time:.1f}s) "
          f"Tr Loss: {tr_loss:.4f} | Tr Dice: {tr_dice:.4f} || "
          f"Val Dice: {val_m['mean_dice']:.4f} ({per_class_str}){star}")

    if patience_counter >= CONFIG["early_stop_patience"]:
        print(f"Early stopping triggered at epoch {epoch+1}.")
        break

total_min = (time.time() - start_time) / 60
print("=" * 70)
print(f"[DONE] Training finished in {total_min:.1f} minutes!")
print(f"Best Validation Dice: {best_dice:.4f} achieved at Epoch {best_epoch}")
print(f"Model saved to: {output_dir / 'best_model.pth'}")
print("=" * 70)"""))

    # 10. Visualizations & Evaluation
    nb["cells"].append(md("## 9. Evaluation Curves and Sample Visualizations"))
    nb["cells"].append(code("""# 1. Training Curves
plt.figure(figsize=(12, 4))
plt.subplot(1, 2, 1)
plt.plot(history["train_loss"], label="Train Loss", color='blue')
plt.plot(history["val_loss"], label="Val Loss", color='orange')
plt.title("Loss Curves")
plt.xlabel("Epoch")
plt.ylabel("Loss")
plt.legend()
plt.grid(True)

plt.subplot(1, 2, 2)
plt.plot(history["train_dice"], label="Train Dice", color='blue')
plt.plot(history["val_dice"], label="Val Dice", color='green')
plt.axhline(best_dice, color='red', linestyle='--', label=f"Best: {best_dice:.3f}")
plt.title("Mean Dice Score")
plt.xlabel("Epoch")
plt.ylabel("Dice")
plt.legend()
plt.grid(True)
plt.tight_layout()
plt.savefig(output_dir / "training_curves.png", dpi=150)
plt.show()

# 2. Visual Predictions Comparison on Validation Set
model.load_state_dict(torch.load(output_dir / "best_model.pth"))
model.eval()

fig, axes = plt.subplots(3, 4, figsize=(16, 12))
val_samples = [val_set[i] for i in range(min(3, len(val_set)))]

for i, (img, msk) in enumerate(val_samples):
    with torch.no_grad():
        inp = img.unsqueeze(0).to(device)
        pred = model(inp).argmax(dim=1).squeeze(0).cpu().numpy()
    
    img_np = img[0].numpy()
    msk_np = msk.numpy()
    
    # Raw Image
    axes[i, 0].imshow(img_np, cmap='gray')
    axes[i, 0].set_title(f"Sample {i+1}: Slice")
    axes[i, 0].axis('off')

    # Ground Truth Mask
    axes[i, 1].imshow(msk_np, cmap='tab10', vmin=0, vmax=3)
    axes[i, 1].set_title("Ground Truth Mask")
    axes[i, 1].axis('off')

    # Model Prediction
    axes[i, 2].imshow(pred, cmap='tab10', vmin=0, vmax=3)
    axes[i, 2].set_title("Attention U-Net Prediction")
    axes[i, 2].axis('off')

    # Overlay
    axes[i, 3].imshow(img_np, cmap='gray')
    axes[i, 3].imshow(pred, cmap='tab10', alpha=0.5, vmin=0, vmax=3)
    axes[i, 3].set_title("Predicted Overlay")
    axes[i, 3].axis('off')

plt.tight_layout()
plt.savefig(output_dir / "sample_predictions.png", dpi=150)
plt.show()"""))

    # 11. Final Summary & Metrics Export
    nb["cells"].append(md("## 10. Export Final Metrics & Summary"))
    nb["cells"].append(code("""# Save metrics JSON
final_val_m = eval_epoch(model, val_loader, criterion, device, CONFIG["use_amp"])

summary = {
    "model": "Attention U-Net v2",
    "num_classes": CONFIG["num_classes"],
    "class_names": CONFIG["class_names"],
    "total_parameters": total_params,
    "best_epoch": best_epoch,
    "best_val_dice": best_dice,
    "pixel_accuracy": final_val_m["pixel_acc"],
    "per_class": final_val_m["per_class"],
    "training_time_minutes": total_min,
    "timestamp": datetime.now().isoformat()
}

with open(output_dir / "metrics.json", "w") as f:
    json.dump(summary, f, indent=2)

print("\n" + "="*50)
print("FINAL METRICS SUMMARY")
print("="*50)
print(f"Mean Dice Score:  {final_val_m['mean_dice']:.4f}")
print(f"Mean IoU:         {final_val_m['mean_iou']:.4f}")
print(f"Pixel Accuracy:   {final_val_m['pixel_acc']:.4f}")
print("-" * 50)
for bone, data in final_val_m["per_class"].items():
    print(f"  {bone:15s} -> Dice: {data['dice']:.4f} | IoU: {data['iou']:.4f}")
print("="*50)
print(f"Weights ready at: {output_dir / 'best_model.pth'}")
print("Copy this best_model.pth to your ROSA_NEW/models/attention-unet/outputs/ directory!")"""))

    return nb


def main():
    src_data = Path(r"C:\Users\sanja\OneDrive\Desktop\sdc rosa\training\attention_unet_segmentation")
    bundle_local = Path(r"C:\Users\sanja\OneDrive\Desktop\ROSA_NEW\training\gpu_training_bundle")
    bundle_desktop = Path(r"C:\Users\sanja\OneDrive\Desktop\ROSA_Knee_GPU_Training")
    zip_desktop = Path(r"C:\Users\sanja\OneDrive\Desktop\ROSA_Knee_GPU_Training.zip")

    print("[1/5] Setting up bundle folder structure...")
    for target in [bundle_local, bundle_desktop]:
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        (target / "dataset" / "images").mkdir(parents=True, exist_ok=True)
        (target / "dataset" / "masks").mkdir(parents=True, exist_ok=True)
        (target / "outputs").mkdir(parents=True, exist_ok=True)

    print("[2/5] Copying 500 images and 500 masks from dataset source...")
    src_img = src_data / "images"
    src_msk = src_data / "masks"
    
    img_files = list(src_img.glob("*.png")) + list(src_img.glob("*.jpg"))
    msk_files = list(src_msk.glob("*.png")) + list(src_msk.glob("*.jpg"))
    print(f"Found {len(img_files)} images and {len(msk_files)} masks.")

    for f in img_files:
        shutil.copy2(f, bundle_local / "dataset" / "images" / f.name)
        shutil.copy2(f, bundle_desktop / "dataset" / "images" / f.name)
    for f in msk_files:
        shutil.copy2(f, bundle_local / "dataset" / "masks" / f.name)
        shutil.copy2(f, bundle_desktop / "dataset" / "masks" / f.name)

    print("[3/5] Generating ROSA_Attention_UNet_Training.ipynb...")
    nb_dict = create_notebook()
    for target in [bundle_local, bundle_desktop]:
        nb_path = target / "ROSA_Attention_UNet_Training.ipynb"
        with open(nb_path, "w", encoding="utf-8") as f:
            json.dump(nb_dict, f, indent=1)

    print("[4/5] Copying standalone script and requirements...")
    standalone_src = Path(r"C:\Users\sanja\OneDrive\Desktop\ROSA_NEW\training\train_unet_standalone.py")
    reqs_src = Path(r"C:\Users\sanja\OneDrive\Desktop\ROSA_NEW\training\requirements.txt")
    
    readme_content = """# ROSA Knee Attention U-Net GPU Training Package

This package contains everything needed to train the 4-class Knee Bone Segmentation model on GPU.

## Contents:
- `ROSA_Attention_UNet_Training.ipynb` — Interactive Jupyter Notebook (run on JupyterHub, Colab, or Kaggle)
- `train_unet_standalone.py` — Python CLI script for running training from terminal
- `dataset/images/` — 500 knee slice images (grayscale PNG)
- `dataset/masks/` — 500 ground truth masks (0=BG, 1=Femur, 2=Tibia, 3=Patella)
- `outputs/` — Where trained weights `best_model.pth`, plots, and metrics are saved

## Option A: Run via Jupyter Notebook (JupyterHub / Colab / Kaggle)
1. Upload this entire folder (or `ROSA_Knee_GPU_Training.zip`) to your GPU environment.
2. Open `ROSA_Attention_UNet_Training.ipynb`.
3. Select "Run All Cells".

## Option B: Run via Terminal (College GPU / SSH)
```bash
python train_unet_standalone.py --data_dir ./dataset --batch_size 16 --epochs 30
```

## After Training:
Take the generated `best_model.pth` from `outputs/` and place it in your ROSA frontend models folder:
`ROSA_NEW/models/attention-unet/outputs/best_model.pth`
"""
    for target in [bundle_local, bundle_desktop]:
        if standalone_src.exists():
            shutil.copy2(standalone_src, target / "train_unet_standalone.py")
        if reqs_src.exists():
            shutil.copy2(reqs_src, target / "requirements.txt")
        with open(target / "README.md", "w", encoding="utf-8") as f:
            f.write(readme_content)

    print("[5/5] Creating single ROSA_Knee_GPU_Training.zip on Desktop for easy upload...")
    if zip_desktop.exists():
        zip_desktop.unlink()
    
    with zipfile.ZipFile(zip_desktop, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(bundle_desktop):
            for file in files:
                abs_file = Path(root) / file
                rel_path = abs_file.relative_to(bundle_desktop)
                zipf.write(abs_file, arcname=f"ROSA_Knee_GPU_Training/{rel_path}")

    print("\n" + "="*60)
    print("SUCCESS! Training bundle created at:")
    print(f"  1. Folder on Desktop: {bundle_desktop.resolve()}")
    print(f"  2. Zip file for upload: {zip_desktop.resolve()} ({zip_desktop.stat().st_size / 1024**2:.1f} MB)")
    print(f"  3. Folder in Project: {bundle_local.resolve()}")
    print("="*60)


if __name__ == "__main__":
    main()
