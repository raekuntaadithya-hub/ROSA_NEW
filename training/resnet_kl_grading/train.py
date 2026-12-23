# ============================================================================
# ROSA Knee — ResNet-50 v2 KL Grade Classifier
# Kellgren-Lawrence Osteoarthritis Grading (KL 0-4) with Focal Loss,
# CosineAnnealing, aggressive augmentation, and Grad-CAM explainability.
#
# Fixes from v1 (54% accuracy):
#   1. Focal Loss instead of CE → handles KL-1/KL-4 class imbalance
#   2. CosineAnnealingWarmRestarts → proper LR scheduling
#   3. Heavy augmentation → reduces overfitting
#   4. 50+ epochs with early stopping → model wasn't done converging
#   5. Label smoothing (0.05) → regularization
#   6. Mixed precision (AMP) → fits in 24GB, trains 2× faster
#
# Expected: ~40 minutes on 24GB GPU for 50 epochs
# Target: Accuracy ≥ 70%, Mean AUC ≥ 0.92
# ============================================================================

import os
import sys
import json
import time
import copy
import torch
import torch.nn as nn
import torch.optim as optim
import torchvision.transforms as T
import torchvision.models as models
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from pathlib import Path
from datetime import datetime
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
from torch.amp import autocast, GradScaler
from PIL import Image
from sklearn.metrics import (
    classification_report, confusion_matrix, accuracy_score
)
from sklearn.model_selection import train_test_split

# Add parent dir for common utils
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common.utils import (
    FocalLoss, EarlyStopping, TrainingTimer, get_device,
    plot_training_curves, plot_confusion_matrix, plot_roc_curves,
    save_metrics_json
)


# =============================================================================
# CONFIGURATION — Edit these for your setup
# =============================================================================

CONFIG = {
    # Dataset paths — UPDATE THESE TO YOUR PATHS
    "data_dir": "",  # Root dir containing KL-0/ KL-1/ KL-2/ KL-3/ KL-4/ subfolders
    
    # Model
    "model_name": "resnet50",
    "pretrained": True,
    "num_classes": 5,
    "class_names": ["KL-0 (Normal)", "KL-1 (Doubtful)", "KL-2 (Mild)", "KL-3 (Moderate)", "KL-4 (Severe)"],
    "dropout": 0.3,
    
    # Training
    "input_size": 224,
    "batch_size": 48,        # Fits in 24GB with AMP
    "epochs": 50,            # Will early stop if converged
    "early_stop_patience": 12,
    "num_workers": 4,
    
    # Optimizer
    "lr": 3e-4,
    "weight_decay": 1e-4,
    "scheduler": "cosine_warm",  # CosineAnnealingWarmRestarts
    "T_0": 10,
    "T_mult": 2,
    
    # Focal Loss
    "focal_gamma": 2.0,
    "label_smoothing": 0.05,
    
    # Augmentation strength
    "aug_rotation": 15,
    "aug_shear": 10,
    "aug_color_jitter": 0.2,
    "aug_random_erasing_p": 0.15,
    
    # Output
    "output_dir": "",  # Will default to models/resnet/outputs/
    
    # GPU slot management
    "gpu_slot_minutes": 120,
    "use_amp": True,  # Mixed precision — essential for 24GB
    
    # Validation split (if not using separate val dir)
    "val_split": 0.15,
    "test_split": 0.10,
    "random_seed": 42,
}


# =============================================================================
# DATASET
# =============================================================================

class KneeXrayDataset(Dataset):
    """
    Knee X-ray dataset for KL grading.
    
    Expected directory structure:
        data_dir/
        ├── KL-0/   (or 0/ or Grade0/)
        │   ├── image1.png
        │   └── ...
        ├── KL-1/
        ├── KL-2/
        ├── KL-3/
        └── KL-4/
    
    Also supports flat structure with CSV labels:
        data_dir/
        ├── images/
        │   ├── 001.png
        │   └── ...
        └── labels.csv  (columns: filename, grade)
    """
    
    def __init__(self, image_paths, labels, transform=None):
        self.image_paths = image_paths
        self.labels = labels
        self.transform = transform
    
    def __len__(self):
        return len(self.image_paths)
    
    def __getitem__(self, idx):
        img_path = self.image_paths[idx]
        label = self.labels[idx]
        
        try:
            image = Image.open(img_path).convert('RGB')
        except Exception as e:
            print(f"  ⚠️ Error loading {img_path}: {e}")
            # Return a blank image rather than crashing
            image = Image.new('RGB', (CONFIG["input_size"], CONFIG["input_size"]), (0, 0, 0))
        
        if self.transform:
            image = self.transform(image)
        
        return image, label


def load_dataset_from_folders(data_dir):
    """
    Loads dataset from folder structure where each subfolder is a class.
    Handles common naming patterns: KL-0, Grade0, 0, etc.
    """
    data_dir = Path(data_dir)
    image_paths = []
    labels = []
    
    # Try different folder naming conventions
    grade_patterns = [
        ['KL-0', 'KL-1', 'KL-2', 'KL-3', 'KL-4'],
        ['0', '1', '2', '3', '4'],
        ['Grade0', 'Grade1', 'Grade2', 'Grade3', 'Grade4'],
        ['grade0', 'grade1', 'grade2', 'grade3', 'grade4'],
    ]
    
    folder_map = None
    for pattern in grade_patterns:
        if all((data_dir / p).exists() for p in pattern):
            folder_map = {i: p for i, p in enumerate(pattern)}
            break
    
    if folder_map is None:
        # Try to find any subdirectories
        subdirs = sorted([d for d in data_dir.iterdir() if d.is_dir()])
        if len(subdirs) >= 5:
            folder_map = {i: d.name for i, d in enumerate(subdirs[:5])}
            print(f"  ℹ️ Auto-detected folders: {folder_map}")
        else:
            raise FileNotFoundError(
                f"Cannot find KL grade folders in {data_dir}. "
                f"Expected subfolders like KL-0/, KL-1/, ..., KL-4/ or 0/, 1/, ..., 4/"
            )
    
    exts = {'.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.tif'}
    
    for grade, folder_name in folder_map.items():
        folder = data_dir / folder_name
        count = 0
        for img_file in sorted(folder.iterdir()):
            if img_file.suffix.lower() in exts:
                image_paths.append(str(img_file))
                labels.append(grade)
                count += 1
        print(f"  KL-{grade}: {count} images from {folder_name}/")
    
    return image_paths, labels


def load_dataset_from_csv(data_dir, csv_name="labels.csv"):
    """
    Loads dataset from CSV with columns: filename, grade
    """
    data_dir = Path(data_dir)
    csv_path = data_dir / csv_name
    
    if not csv_path.exists():
        raise FileNotFoundError(f"Labels CSV not found: {csv_path}")
    
    df = pd.read_csv(csv_path)
    
    # Try common column names
    filename_col = None
    grade_col = None
    for col in df.columns:
        if col.lower() in ['filename', 'file', 'image', 'path', 'imagename']:
            filename_col = col
        if col.lower() in ['grade', 'kl', 'kl_grade', 'label', 'class']:
            grade_col = col
    
    if filename_col is None or grade_col is None:
        raise ValueError(f"Cannot find filename/grade columns. Found: {df.columns.tolist()}")
    
    image_dir = data_dir / "images" if (data_dir / "images").exists() else data_dir
    
    image_paths = []
    labels = []
    for _, row in df.iterrows():
        img_path = image_dir / row[filename_col]
        if img_path.exists():
            image_paths.append(str(img_path))
            labels.append(int(row[grade_col]))
    
    print(f"  Loaded {len(image_paths)} images from CSV")
    return image_paths, labels


# =============================================================================
# TRANSFORMS
# =============================================================================

def get_train_transforms(cfg):
    """Aggressive augmentation pipeline to combat overfitting."""
    return T.Compose([
        T.Resize((cfg["input_size"] + 32, cfg["input_size"] + 32)),
        T.RandomCrop(cfg["input_size"]),
        T.RandomHorizontalFlip(p=0.5),
        T.RandomRotation(degrees=cfg["aug_rotation"]),
        T.RandomAffine(
            degrees=0,
            shear=cfg["aug_shear"],
            translate=(0.05, 0.05)
        ),
        T.ColorJitter(
            brightness=cfg["aug_color_jitter"],
            contrast=cfg["aug_color_jitter"],
            saturation=cfg["aug_color_jitter"] * 0.5
        ),
        T.RandomAutocontrast(p=0.3),
        T.RandomAdjustSharpness(sharpness_factor=2, p=0.2),
        T.ToTensor(),
        T.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        T.RandomErasing(p=cfg["aug_random_erasing_p"], scale=(0.02, 0.15)),
    ])


def get_val_transforms(cfg):
    """Clean validation transforms — no augmentation."""
    return T.Compose([
        T.Resize((cfg["input_size"], cfg["input_size"])),
        T.ToTensor(),
        T.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ])


# =============================================================================
# MODEL
# =============================================================================

def create_resnet50(cfg):
    """
    Creates ResNet-50 with custom classification head for KL grading.
    Uses ImageNet pretrained weights for transfer learning.
    """
    weights = models.ResNet50_Weights.IMAGENET1K_V2 if cfg["pretrained"] else None
    model = models.resnet50(weights=weights)
    
    # Freeze early layers (conv1, bn1, layer1, layer2) for faster convergence
    for name, param in model.named_parameters():
        if any(name.startswith(prefix) for prefix in ['conv1', 'bn1', 'layer1', 'layer2']):
            param.requires_grad = False
    
    # Custom classification head
    num_features = model.fc.in_features  # 2048
    model.fc = nn.Sequential(
        nn.Dropout(p=cfg["dropout"]),
        nn.Linear(num_features, 512),
        nn.ReLU(inplace=True),
        nn.BatchNorm1d(512),
        nn.Dropout(p=cfg["dropout"] * 0.5),
        nn.Linear(512, cfg["num_classes"])
    )
    
    # Count trainable params
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    print(f"  📊 Parameters: {trainable:,} trainable / {total:,} total")
    
    return model


# =============================================================================
# TRAINING LOOP
# =============================================================================

def train_one_epoch(model, loader, criterion, optimizer, scaler, device, use_amp):
    """Train for one epoch with mixed precision."""
    model.train()
    running_loss = 0.0
    correct = 0
    total = 0
    
    for images, labels in loader:
        images = images.to(device, non_blocking=True)
        labels = labels.to(device, non_blocking=True)
        
        optimizer.zero_grad(set_to_none=True)
        
        with autocast('cuda', enabled=use_amp):
            outputs = model(images)
            loss = criterion(outputs, labels)
        
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        scaler.step(optimizer)
        scaler.update()
        
        running_loss += loss.item() * images.size(0)
        _, predicted = outputs.max(1)
        total += labels.size(0)
        correct += predicted.eq(labels).sum().item()
    
    return running_loss / total, correct / total


@torch.no_grad()
def validate(model, loader, criterion, device, use_amp):
    """Validate with mixed precision."""
    model.eval()
    running_loss = 0.0
    correct = 0
    total = 0
    all_preds = []
    all_labels = []
    all_probs = []
    
    for images, labels in loader:
        images = images.to(device, non_blocking=True)
        labels = labels.to(device, non_blocking=True)
        
        with autocast('cuda', enabled=use_amp):
            outputs = model(images)
            loss = criterion(outputs, labels)
        
        running_loss += loss.item() * images.size(0)
        probs = torch.softmax(outputs.float(), dim=1)
        _, predicted = probs.max(1)
        
        total += labels.size(0)
        correct += predicted.eq(labels).sum().item()
        
        all_preds.extend(predicted.cpu().numpy())
        all_labels.extend(labels.cpu().numpy())
        all_probs.extend(probs.cpu().numpy())
    
    return running_loss / total, correct / total, np.array(all_preds), np.array(all_labels), np.array(all_probs)


# =============================================================================
# GRAD-CAM (for explainability)
# =============================================================================

class GradCAM:
    """Gradient-weighted Class Activation Mapping for ResNet-50."""
    
    def __init__(self, model, target_layer):
        self.model = model
        self.target_layer = target_layer
        self.gradients = None
        self.activations = None
        
        target_layer.register_forward_hook(self._save_activation)
        target_layer.register_full_backward_hook(self._save_gradient)
    
    def _save_activation(self, module, input, output):
        self.activations = output.detach()
    
    def _save_gradient(self, module, grad_input, grad_output):
        self.gradients = grad_output[0].detach()
    
    def generate(self, input_tensor, target_class=None):
        self.model.eval()
        output = self.model(input_tensor)
        
        if target_class is None:
            target_class = output.argmax(dim=1).item()
        
        self.model.zero_grad()
        output[0, target_class].backward()
        
        weights = self.gradients.mean(dim=[2, 3], keepdim=True)
        cam = (weights * self.activations).sum(dim=1, keepdim=True)
        cam = torch.relu(cam)
        cam = cam - cam.min()
        cam = cam / (cam.max() + 1e-8)
        
        return cam.squeeze().cpu().numpy(), target_class, torch.softmax(output, dim=1).detach().cpu().numpy()


def generate_gradcam_samples(model, dataset, device, class_names, save_path, num_samples=2):
    """Generate Grad-CAM visualizations for sample images from each class."""
    target_layer = model.layer4[-1]  # Last residual block
    gradcam = GradCAM(model, target_layer)
    
    # Inverse normalization for display
    inv_normalize = T.Normalize(
        mean=[-0.485/0.229, -0.456/0.224, -0.406/0.225],
        std=[1/0.229, 1/0.224, 1/0.225]
    )
    
    num_classes = len(class_names)
    fig, axes = plt.subplots(num_classes, num_samples * 2, figsize=(4 * num_samples * 2, 4 * num_classes))
    
    # Collect samples per class
    class_samples = {c: [] for c in range(num_classes)}
    for idx in range(len(dataset)):
        img, label = dataset[idx]
        if len(class_samples[label]) < num_samples:
            class_samples[label].append((img, label))
        if all(len(v) >= num_samples for v in class_samples.values()):
            break
    
    for cls_idx in range(num_classes):
        samples = class_samples.get(cls_idx, [])
        for s_idx in range(num_samples):
            col_orig = s_idx * 2
            col_cam = s_idx * 2 + 1
            
            if s_idx < len(samples):
                img, label = samples[s_idx]
                input_tensor = img.unsqueeze(0).to(device)
                
                cam, pred_class, probs = gradcam.generate(input_tensor)
                
                # Show original
                img_show = inv_normalize(img).clamp(0, 1).permute(1, 2, 0).numpy()
                axes[cls_idx, col_orig].imshow(img_show)
                axes[cls_idx, col_orig].set_title(
                    f'True: {class_names[label]}\nPred: {class_names[pred_class]} ({probs[0][pred_class]:.1%})',
                    fontsize=8
                )
                
                # Show Grad-CAM overlay
                import cv2
                cam_resized = cv2.resize(cam, (CONFIG["input_size"], CONFIG["input_size"]))
                heatmap = plt.cm.jet(cam_resized)[:, :, :3]
                overlay = 0.5 * img_show + 0.5 * heatmap
                axes[cls_idx, col_cam].imshow(overlay.clip(0, 1))
                axes[cls_idx, col_cam].set_title(f'Grad-CAM: {class_names[pred_class]}', fontsize=8)
            
            axes[cls_idx, col_orig].axis('off')
            axes[cls_idx, col_cam].axis('off')
        
        axes[cls_idx, 0].set_ylabel(class_names[cls_idx], fontsize=10, rotation=90, va='center')
    
    plt.suptitle('ROSA Clinical Atlas — Grad-CAM Explainability', fontsize=14, fontweight='bold')
    plt.tight_layout()
    plt.savefig(save_path, dpi=200, bbox_inches='tight')
    plt.close()
    print(f"  ✓ Saved Grad-CAM samples: {save_path}")


# =============================================================================
# MAIN TRAINING FUNCTION
# =============================================================================

def train(cfg):
    """
    Main training pipeline for ResNet-50 KL Grade Classifier.
    """
    print("\n" + "=" * 60)
    print("  ROSA Clinical Atlas — ResNet-50 v2 KL Grading")
    print("  Fixing 54% → Target ≥ 70% accuracy")
    print("=" * 60)
    
    # Setup
    device = get_device()
    torch.manual_seed(cfg["random_seed"])
    np.random.seed(cfg["random_seed"])
    
    # Output directory
    output_dir = Path(cfg["output_dir"]) if cfg["output_dir"] else (
        Path(__file__).resolve().parent.parent.parent / "models" / "resnet" / "outputs"
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"  📂 Output: {output_dir}")
    
    # ---- Load data ----
    print("\n📦 Loading dataset...")
    data_dir = cfg["data_dir"]
    if not data_dir:
        print("\n  ❌ ERROR: Set CONFIG['data_dir'] to your knee X-ray dataset path!")
        print("  Expected structure:")
        print("    data_dir/")
        print("    ├── KL-0/ or 0/    (Normal X-ray images)")
        print("    ├── KL-1/ or 1/    (Doubtful OA)")
        print("    ├── KL-2/ or 2/    (Mild OA)")
        print("    ├── KL-3/ or 3/    (Moderate OA)")
        print("    └── KL-4/ or 4/    (Severe OA)")
        print("\n  Alternatively, place a labels.csv with columns: filename, grade")
        return
    
    data_dir = Path(data_dir)
    
    # Try folder-based loading first, then CSV
    if any((data_dir / p).exists() for p in ['KL-0', '0', 'Grade0']):
        image_paths, labels = load_dataset_from_folders(data_dir)
    elif (data_dir / "labels.csv").exists():
        image_paths, labels = load_dataset_from_csv(data_dir)
    else:
        # Check for train/val/test split already done
        if (data_dir / "train").exists():
            print("  ✓ Found pre-split train/val/test directories")
            train_paths, train_labels = load_dataset_from_folders(data_dir / "train")
            val_paths, val_labels = load_dataset_from_folders(data_dir / "val")
            test_paths, test_labels = [], []
            if (data_dir / "test").exists():
                test_paths, test_labels = load_dataset_from_folders(data_dir / "test")
        else:
            print("  ❌ Cannot find valid dataset structure. See instructions above.")
            return
    
    # Split if not already split
    if not (data_dir / "train").exists():
        # Stratified split: train / val / test
        train_paths, temp_paths, train_labels, temp_labels = train_test_split(
            image_paths, labels,
            test_size=cfg["val_split"] + cfg["test_split"],
            stratify=labels, random_state=cfg["random_seed"]
        )
        val_paths, test_paths, val_labels, test_labels = train_test_split(
            temp_paths, temp_labels,
            test_size=cfg["test_split"] / (cfg["val_split"] + cfg["test_split"]),
            stratify=temp_labels, random_state=cfg["random_seed"]
        )
    
    print(f"\n  📊 Split: Train={len(train_paths)}, Val={len(val_paths)}, Test={len(test_paths)}")
    
    # Class distribution
    train_counts = np.bincount(train_labels, minlength=cfg["num_classes"])
    print(f"  📊 Train distribution: {dict(enumerate(train_counts.tolist()))}")
    
    # ---- Weighted sampler for class imbalance ----
    class_weights = 1.0 / (train_counts + 1)
    class_weights = class_weights / class_weights.sum() * len(class_weights)
    sample_weights = [class_weights[label] for label in train_labels]
    sampler = WeightedRandomSampler(sample_weights, len(sample_weights), replacement=True)
    
    # Focal loss alpha = inverse frequency
    focal_alpha = (class_weights / class_weights.max()).tolist()
    print(f"  ⚖️ Focal Loss alpha: {[f'{a:.3f}' for a in focal_alpha]}")
    
    # ---- Datasets & loaders ----
    train_dataset = KneeXrayDataset(train_paths, train_labels, get_train_transforms(cfg))
    val_dataset = KneeXrayDataset(val_paths, val_labels, get_val_transforms(cfg))
    test_dataset = KneeXrayDataset(test_paths, test_labels, get_val_transforms(cfg))
    
    train_loader = DataLoader(
        train_dataset, batch_size=cfg["batch_size"], sampler=sampler,
        num_workers=cfg["num_workers"], pin_memory=True, drop_last=True
    )
    val_loader = DataLoader(
        val_dataset, batch_size=cfg["batch_size"] * 2,
        num_workers=cfg["num_workers"], pin_memory=True
    )
    test_loader = DataLoader(
        test_dataset, batch_size=cfg["batch_size"] * 2,
        num_workers=cfg["num_workers"], pin_memory=True
    ) if test_paths else None
    
    # ---- Model ----
    print("\n🧠 Creating ResNet-50 v2...")
    model = create_resnet50(cfg).to(device)
    
    # ---- Loss, optimizer, scheduler ----
    criterion = FocalLoss(
        num_classes=cfg["num_classes"],
        gamma=cfg["focal_gamma"],
        alpha=focal_alpha,
        label_smoothing=cfg["label_smoothing"]
    ).to(device)
    
    optimizer = optim.AdamW(
        filter(lambda p: p.requires_grad, model.parameters()),
        lr=cfg["lr"],
        weight_decay=cfg["weight_decay"]
    )
    
    scheduler = optim.lr_scheduler.CosineAnnealingWarmRestarts(
        optimizer, T_0=cfg["T_0"], T_mult=cfg["T_mult"]
    )
    
    scaler = GradScaler('cuda', enabled=cfg["use_amp"])
    early_stop = EarlyStopping(patience=cfg["early_stop_patience"], mode='max')
    timer = TrainingTimer(cfg["epochs"], cfg["gpu_slot_minutes"])
    
    # ---- Training ----
    print(f"\n🚀 Starting training — {cfg['epochs']} epochs max")
    timer.start()
    
    best_val_acc = 0.0
    best_model_state = None
    history = {
        'train_loss': [], 'train_acc': [],
        'val_loss': [], 'val_acc': [], 'lr': []
    }
    
    for epoch in range(cfg["epochs"]):
        t0 = time.time()
        
        train_loss, train_acc = train_one_epoch(
            model, train_loader, criterion, optimizer, scaler, device, cfg["use_amp"]
        )
        val_loss, val_acc, _, _, _ = validate(
            model, val_loader, criterion, device, cfg["use_amp"]
        )
        
        scheduler.step()
        current_lr = optimizer.param_groups[0]['lr']
        
        # Log
        history['train_loss'].append(train_loss)
        history['train_acc'].append(train_acc)
        history['val_loss'].append(val_loss)
        history['val_acc'].append(val_acc)
        history['lr'].append(current_lr)
        
        epoch_time = time.time() - t0
        
        # Save best
        improved = ""
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            best_model_state = copy.deepcopy(model.state_dict())
            best_epoch = epoch + 1
            torch.save(model.state_dict(), output_dir / "best_model.pth")
            improved = " ★ NEW BEST"
        
        print(
            f"  Epoch {epoch+1:3d}/{cfg['epochs']} │ "
            f"Train: {train_acc:.4f} ({train_loss:.4f}) │ "
            f"Val: {val_acc:.4f} ({val_loss:.4f}) │ "
            f"LR: {current_lr:.6f} │ "
            f"{epoch_time:.1f}s{improved}"
        )
        
        # Timer check
        timer.log_epoch(epoch)
        
        # Early stopping
        if early_stop(val_acc):
            print(f"\n  ⏹ Early stopping at epoch {epoch+1} (patience={cfg['early_stop_patience']})")
            break
    
    total_time = timer.summary()
    
    # ---- Evaluation on Test Set ----
    print("\n📊 Evaluating on test set...")
    if best_model_state:
        model.load_state_dict(best_model_state)
    
    if test_loader:
        _, test_acc, test_preds, test_labels_np, test_probs = validate(
            model, test_loader, criterion, device, cfg["use_amp"]
        )
        print(f"  ✅ Test Accuracy: {test_acc:.4f} (Best Val: {best_val_acc:.4f})")
    else:
        # Use validation as test
        _, test_acc, test_preds, test_labels_np, test_probs = validate(
            model, val_loader, criterion, device, cfg["use_amp"]
        )
        print(f"  ✅ Val Accuracy (as test): {test_acc:.4f}")
    
    # ---- Classification Report ----
    cls_report = classification_report(
        test_labels_np, test_preds,
        target_names=cfg["class_names"],
        digits=3
    )
    print(f"\n{cls_report}")
    
    with open(output_dir / "classification_report.txt", "w") as f:
        f.write(cls_report)
    
    # ---- Save Visualizations ----
    print("\n🎨 Generating visualizations...")
    
    # Training curves
    plot_training_curves(
        history['train_acc'], history['val_acc'], 'Accuracy',
        output_dir / "training_curves.png"
    )
    plot_training_curves(
        history['train_loss'], history['val_loss'], 'Loss',
        output_dir / "training_loss_curves.png"
    )
    
    # Confusion matrix
    plot_confusion_matrix(
        test_labels_np, test_preds, cfg["class_names"],
        output_dir / "confusion_matrix.png",
        title="ResNet-50 v2 KL Grading"
    )
    
    # ROC curves
    auc_scores = plot_roc_curves(
        test_labels_np, test_probs, cfg["class_names"],
        output_dir / "roc_curves.png"
    )
    
    # Grad-CAM
    try:
        generate_gradcam_samples(
            model, test_dataset if test_loader else val_dataset,
            device, cfg["class_names"],
            output_dir / "gradcam_samples.png"
        )
    except Exception as e:
        print(f"  ⚠️ Grad-CAM generation failed: {e}")
    
    # ---- Save Training Log ----
    log_df = pd.DataFrame({
        'epoch': list(range(1, len(history['train_loss']) + 1)),
        'train_loss': history['train_loss'],
        'train_acc': history['train_acc'],
        'val_loss': history['val_loss'],
        'val_acc': history['val_acc'],
        'lr': history['lr']
    })
    log_df.to_csv(output_dir / "training_log.csv", index=False)
    
    # ---- Save Metrics JSON ----
    metrics = {
        "model": "ResNet-50 v2",
        "test_accuracy": float(test_acc),
        "best_val_accuracy": float(best_val_acc),
        "best_epoch": int(best_epoch),
        "mean_auc": float(np.mean(list(auc_scores.values()))),
        "per_class_auc": {k: float(v) for k, v in auc_scores.items()},
        "training_time_min": float(total_time),
        "total_epochs_trained": len(history['train_loss']),
        "config": {
            "lr": cfg["lr"],
            "batch_size": cfg["batch_size"],
            "focal_gamma": cfg["focal_gamma"],
            "dropout": cfg["dropout"],
            "scheduler": cfg["scheduler"],
        }
    }
    save_metrics_json(metrics, output_dir / "metrics.json")
    
    print("\n" + "=" * 60)
    print(f"  ✅ TRAINING COMPLETE")
    print(f"  Best Val Accuracy: {best_val_acc:.4f} (epoch {best_epoch})")
    print(f"  Test Accuracy:     {test_acc:.4f}")
    print(f"  Mean AUC:          {np.mean(list(auc_scores.values())):.4f}")
    print(f"  Time:              {total_time:.1f} minutes")
    print(f"  Outputs:           {output_dir}")
    print("=" * 60 + "\n")


# =============================================================================
# ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="ROSA ResNet-50 KL Grading Training")
    parser.add_argument("--data_dir", type=str, default="", help="Path to knee X-ray dataset")
    parser.add_argument("--output_dir", type=str, default="", help="Path to save outputs")
    parser.add_argument("--epochs", type=int, default=50, help="Number of epochs")
    parser.add_argument("--batch_size", type=int, default=48, help="Batch size")
    parser.add_argument("--lr", type=float, default=3e-4, help="Learning rate")
    parser.add_argument("--gpu_slot_minutes", type=int, default=120, help="GPU slot duration")
    args = parser.parse_args()
    
    # Override config with CLI args
    if args.data_dir:
        CONFIG["data_dir"] = args.data_dir
    if args.output_dir:
        CONFIG["output_dir"] = args.output_dir
    if args.epochs:
        CONFIG["epochs"] = args.epochs
    if args.batch_size:
        CONFIG["batch_size"] = args.batch_size
    if args.lr:
        CONFIG["lr"] = args.lr
    CONFIG["gpu_slot_minutes"] = args.gpu_slot_minutes
    
    train(CONFIG)
