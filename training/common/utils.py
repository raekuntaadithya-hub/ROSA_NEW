# ============================================================================
# ROSA Knee — Shared Training Utilities
# Common metrics (Dice, IoU, HD95), visualization, and data loading utilities
# shared across all model training scripts.
# ============================================================================

import os
import json
import time
import torch
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
from datetime import datetime
from sklearn.metrics import (
    confusion_matrix, classification_report, roc_curve, auc,
    precision_recall_fscore_support, accuracy_score
)


# =============================================================================
# METRIC FUNCTIONS
# =============================================================================

def dice_coefficient(pred, target, num_classes, ignore_bg=True):
    """
    Computes per-class Dice Similarity Coefficient.
    
    Args:
        pred: Predicted segmentation mask (H, W) or (D, H, W)
        target: Ground truth mask, same shape
        num_classes: Total number of classes
        ignore_bg: If True, skip class 0 (background)
    
    Returns:
        dict: Per-class Dice scores
    """
    dice_scores = {}
    start_class = 1 if ignore_bg else 0
    
    for c in range(start_class, num_classes):
        pred_c = (pred == c).float()
        target_c = (target == c).float()
        
        intersection = (pred_c * target_c).sum()
        union = pred_c.sum() + target_c.sum()
        
        if union == 0:
            dice_scores[c] = 1.0  # Both empty = perfect
        else:
            dice_scores[c] = (2.0 * intersection / (union + 1e-8)).item()
    
    return dice_scores


def iou_score(pred, target, num_classes, ignore_bg=True):
    """
    Computes per-class Intersection over Union (Jaccard Index).
    """
    iou_scores = {}
    start_class = 1 if ignore_bg else 0
    
    for c in range(start_class, num_classes):
        pred_c = (pred == c).float()
        target_c = (target == c).float()
        
        intersection = (pred_c * target_c).sum()
        union = pred_c.sum() + target_c.sum() - intersection
        
        if union == 0:
            iou_scores[c] = 1.0
        else:
            iou_scores[c] = (intersection / (union + 1e-8)).item()
    
    return iou_scores


def pixel_accuracy(pred, target):
    """Computes overall pixel accuracy."""
    correct = (pred == target).sum().item()
    total = target.numel()
    return correct / total


# =============================================================================
# LOSS FUNCTIONS
# =============================================================================

class DiceLoss(torch.nn.Module):
    """Soft Dice Loss for multi-class segmentation."""
    
    def __init__(self, num_classes, smooth=1.0, ignore_bg=True):
        super().__init__()
        self.num_classes = num_classes
        self.smooth = smooth
        self.ignore_bg = ignore_bg
    
    def forward(self, logits, targets):
        """
        Args:
            logits: (B, C, H, W) raw model output
            targets: (B, H, W) integer class labels
        """
        probs = torch.softmax(logits, dim=1)
        targets_onehot = torch.nn.functional.one_hot(
            targets.long(), self.num_classes
        ).permute(0, 3, 1, 2).float()
        
        start_c = 1 if self.ignore_bg else 0
        dice_sum = 0.0
        count = 0
        
        for c in range(start_c, self.num_classes):
            pred_c = probs[:, c]
            target_c = targets_onehot[:, c]
            
            intersection = (pred_c * target_c).sum()
            union = pred_c.sum() + target_c.sum()
            
            dice_sum += (2.0 * intersection + self.smooth) / (union + self.smooth)
            count += 1
        
        return 1.0 - (dice_sum / count)


class CombinedLoss(torch.nn.Module):
    """Combined Dice + Cross-Entropy Loss."""
    
    def __init__(self, num_classes, dice_weight=0.5, ce_weight=0.5,
                 class_weights=None, ignore_bg=True):
        super().__init__()
        self.dice_loss = DiceLoss(num_classes, ignore_bg=ignore_bg)
        self.ce_loss = torch.nn.CrossEntropyLoss(
            weight=class_weights, label_smoothing=0.05
        )
        self.dice_weight = dice_weight
        self.ce_weight = ce_weight
    
    def forward(self, logits, targets):
        d_loss = self.dice_loss(logits, targets)
        c_loss = self.ce_loss(logits, targets.long())
        return self.dice_weight * d_loss + self.ce_weight * c_loss


class FocalLoss(torch.nn.Module):
    """
    Focal Loss for class-imbalanced classification (Lin et al., 2017).
    FL(p_t) = -alpha_t * (1 - p_t)^gamma * log(p_t)
    """
    
    def __init__(self, num_classes, gamma=2.0, alpha=None, label_smoothing=0.05):
        super().__init__()
        self.num_classes = num_classes
        self.gamma = gamma
        self.label_smoothing = label_smoothing
        
        if alpha is None:
            self.alpha = torch.ones(num_classes)
        else:
            self.alpha = torch.tensor(alpha, dtype=torch.float32)
    
    def forward(self, logits, targets):
        ce_loss = torch.nn.functional.cross_entropy(
            logits, targets, reduction='none',
            label_smoothing=self.label_smoothing
        )
        pt = torch.exp(-ce_loss)
        
        alpha = self.alpha.to(logits.device)
        at = alpha.gather(0, targets)
        
        focal_loss = at * (1 - pt) ** self.gamma * ce_loss
        return focal_loss.mean()


# =============================================================================
# VISUALIZATION UTILITIES
# =============================================================================

def plot_training_curves(train_metrics, val_metrics, metric_name, save_path):
    """
    Plots training vs validation curves with professional styling.
    """
    fig, ax = plt.subplots(1, 1, figsize=(10, 6))
    
    epochs = range(1, len(train_metrics) + 1)
    ax.plot(epochs, train_metrics, 'o-', color='#0e8f86', linewidth=2,
            markersize=4, label=f'Train {metric_name}')
    ax.plot(epochs, val_metrics, 's-', color='#e85d3a', linewidth=2,
            markersize=4, label=f'Val {metric_name}')
    
    best_idx = np.argmax(val_metrics) if 'loss' not in metric_name.lower() else np.argmin(val_metrics)
    best_val = val_metrics[best_idx]
    ax.axhline(y=best_val, color='#e85d3a', linestyle='--', alpha=0.4)
    ax.annotate(f'Best: {best_val:.4f} (epoch {best_idx+1})',
                xy=(best_idx+1, best_val), fontsize=10,
                bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor='#e85d3a', alpha=0.8))
    
    ax.set_xlabel('Epoch', fontsize=12)
    ax.set_ylabel(metric_name, fontsize=12)
    ax.set_title(f'ROSA Clinical Atlas — {metric_name}', fontsize=14, fontweight='bold')
    ax.legend(fontsize=11, loc='best')
    ax.grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(save_path, dpi=200, bbox_inches='tight')
    plt.close()
    print(f"  ✓ Saved: {save_path}")


def plot_confusion_matrix(y_true, y_pred, class_names, save_path, title="Confusion Matrix"):
    """
    Plots a normalized confusion matrix with clinical atlas styling.
    """
    cm = confusion_matrix(y_true, y_pred)
    cm_norm = cm.astype('float') / cm.sum(axis=1, keepdims=True)
    
    fig, axes = plt.subplots(1, 2, figsize=(16, 6))
    
    # Raw counts
    sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', xticklabels=class_names,
                yticklabels=class_names, ax=axes[0], cbar_kws={'shrink': 0.8})
    axes[0].set_title(f'{title} (Counts)', fontsize=13, fontweight='bold')
    axes[0].set_xlabel('Predicted', fontsize=11)
    axes[0].set_ylabel('True', fontsize=11)
    
    # Normalized
    sns.heatmap(cm_norm, annot=True, fmt='.2%', cmap='RdYlGn', xticklabels=class_names,
                yticklabels=class_names, ax=axes[1], vmin=0, vmax=1, cbar_kws={'shrink': 0.8})
    axes[1].set_title(f'{title} (Normalized)', fontsize=13, fontweight='bold')
    axes[1].set_xlabel('Predicted', fontsize=11)
    axes[1].set_ylabel('True', fontsize=11)
    
    plt.suptitle('ROSA Clinical Atlas — Classification Performance', fontsize=15, fontweight='bold', y=1.02)
    plt.tight_layout()
    plt.savefig(save_path, dpi=200, bbox_inches='tight')
    plt.close()
    print(f"  ✓ Saved: {save_path}")


def plot_roc_curves(y_true, y_probs, class_names, save_path):
    """
    Plots per-class ROC curves with AUC values.
    """
    from sklearn.preprocessing import label_binarize
    
    n_classes = len(class_names)
    y_bin = label_binarize(y_true, classes=list(range(n_classes)))
    
    fig, ax = plt.subplots(1, 1, figsize=(10, 8))
    colors = ['#2ecc71', '#3498db', '#e67e22', '#e74c3c', '#9b59b6']
    
    auc_scores = {}
    for i in range(n_classes):
        fpr, tpr, _ = roc_curve(y_bin[:, i], y_probs[:, i])
        roc_auc = auc(fpr, tpr)
        auc_scores[class_names[i]] = roc_auc
        ax.plot(fpr, tpr, color=colors[i % len(colors)], linewidth=2,
                label=f'{class_names[i]} (AUC = {roc_auc:.4f})')
    
    ax.plot([0, 1], [0, 1], 'k--', alpha=0.4, linewidth=1)
    ax.set_xlabel('False Positive Rate', fontsize=12)
    ax.set_ylabel('True Positive Rate', fontsize=12)
    ax.set_title(f'ROSA — Per-Class ROC Curves (Mean AUC: {np.mean(list(auc_scores.values())):.4f})',
                 fontsize=14, fontweight='bold')
    ax.legend(fontsize=10, loc='lower right')
    ax.grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(save_path, dpi=200, bbox_inches='tight')
    plt.close()
    print(f"  ✓ Saved: {save_path}")
    return auc_scores


def save_metrics_json(metrics_dict, save_path):
    """Saves metrics to JSON with timestamp."""
    metrics_dict['timestamp'] = datetime.now().isoformat()
    with open(save_path, 'w') as f:
        json.dump(metrics_dict, f, indent=2)
    print(f"  ✓ Saved: {save_path}")


# =============================================================================
# TRAINING UTILITIES
# =============================================================================

class EarlyStopping:
    """Early stopping to prevent overfitting."""
    
    def __init__(self, patience=10, min_delta=1e-4, mode='max'):
        self.patience = patience
        self.min_delta = min_delta
        self.mode = mode
        self.counter = 0
        self.best_score = None
        self.should_stop = False
    
    def __call__(self, score):
        if self.best_score is None:
            self.best_score = score
            return False
        
        if self.mode == 'max':
            improved = score > self.best_score + self.min_delta
        else:
            improved = score < self.best_score - self.min_delta
        
        if improved:
            self.best_score = score
            self.counter = 0
        else:
            self.counter += 1
            if self.counter >= self.patience:
                self.should_stop = True
                return True
        
        return False


class TrainingTimer:
    """Timer with ETA estimation for GPU slot management."""
    
    def __init__(self, total_epochs, slot_minutes=120):
        self.total_epochs = total_epochs
        self.slot_minutes = slot_minutes
        self.start_time = None
        self.epoch_times = []
    
    def start(self):
        self.start_time = time.time()
        print(f"\n{'='*60}")
        print(f"  GPU SLOT: {self.slot_minutes} min | Target: {self.total_epochs} epochs")
        print(f"  Started: {datetime.now().strftime('%H:%M:%S')}")
        print(f"{'='*60}\n")
    
    def log_epoch(self, epoch):
        elapsed = time.time() - self.start_time
        self.epoch_times.append(elapsed / (epoch + 1))
        
        avg_epoch_time = np.mean(self.epoch_times[-5:])  # Moving average
        remaining_epochs = self.total_epochs - (epoch + 1)
        eta_seconds = avg_epoch_time * remaining_epochs
        total_predicted = elapsed + eta_seconds
        
        slot_seconds = self.slot_minutes * 60
        within_slot = total_predicted < slot_seconds
        
        eta_min = eta_seconds / 60
        elapsed_min = elapsed / 60
        
        status = "✅ ON TRACK" if within_slot else "⚠️ MAY EXCEED SLOT"
        print(f"  ⏱ Elapsed: {elapsed_min:.1f}m | ETA: {eta_min:.1f}m | {status}")
        
        return within_slot
    
    def summary(self):
        total = time.time() - self.start_time
        print(f"\n{'='*60}")
        print(f"  Total Training Time: {total/60:.1f} minutes")
        print(f"  Finished: {datetime.now().strftime('%H:%M:%S')}")
        print(f"{'='*60}\n")
        return total / 60


def get_device():
    """Auto-detect best available device."""
    if torch.cuda.is_available():
        device = torch.device('cuda')
        gpu_name = torch.cuda.get_device_name(0)
        gpu_mem = torch.cuda.get_device_properties(0).total_memory / 1024**3
        print(f"  [GPU] {gpu_name} ({gpu_mem:.1f} GB)")
        return device
    else:
        print("  [WARNING] No GPU detected - training on CPU (VERY slow)")
        return torch.device('cpu')
