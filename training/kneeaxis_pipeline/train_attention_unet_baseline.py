"""
Real-MRI 2D Attention U-Net Baseline (6-Class OAIZIB-CM: Background + 5 Structures).
- Trained strictly on sagittal 2D slices from the 380 training patient volumes.
- Caches resized 256x256 slices once to disk for rapid GPU training on RTX 4060.
- Evaluates full 3D reconstructed NIfTI volumes (native resolution & spacing) on
  the 24 patient-clustered validation volumes and 103 held-out test volumes.
"""

import argparse
import json
import sys
import time
from pathlib import Path
import numpy as np
import nibabel as nib
from PIL import Image
import torch
import torch.nn as nn
import torch.optim as optim
from torch.amp import autocast, GradScaler
from torch.utils.data import Dataset, DataLoader

# Reuse exact AttentionUNet & CombinedLoss definitions from train_unet_standalone.py
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from train_unet_standalone import AttentionUNet, CombinedLoss
from kneeaxis_pipeline.common_metrics import (
    LABEL_NAMES, compute_volume_metrics, bootstrap_ci, compute_sha256
)


def detect_sagittal_axis(img_nii: nib.Nifti1Image) -> int:
    """Return the axis with coarsest voxel spacing (through-plane sagittal axis)."""
    zooms = np.asarray(img_nii.header.get_zooms()[:3], dtype=np.float64)
    return int(np.argmax(zooms))


def extract_slice(vol: np.ndarray, axis: int, idx: int) -> np.ndarray:
    """Extract a 2D slice along the given axis."""
    if axis == 0:
        return vol[idx, :, :]
    elif axis == 1:
        return vol[:, idx, :]
    return vol[:, :, idx]


def insert_slice(vol: np.ndarray, axis: int, idx: int, slc: np.ndarray) -> None:
    """Insert a 2D slice back into a 3D volume along the given axis."""
    if axis == 0:
        vol[idx, :, :] = slc
    elif axis == 1:
        vol[:, idx, :] = slc
    else:
        vol[:, :, idx] = slc


def normalize_2d_slice(slc: np.ndarray) -> np.ndarray:
    """Per-slice Z-score normalization."""
    arr = slc.astype(np.float32)
    std = float(arr.std())
    if std < 1e-6:
        return np.zeros_like(arr, dtype=np.float32)
    return (arr - float(arr.mean())) / std


def build_slice_cache(
    dataset_dir: Path,
    splits: dict,
    cache_dir: Path,
    input_size: int = 256,
) -> dict:
    """Extract and cache 256x256 sagittal slices into memory-mappable .dat files."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = cache_dir / "cache_manifest.json"
    if manifest_path.exists():
        with open(manifest_path) as f:
            return json.load(f)

    rng = np.random.default_rng(42)
    manifest = {}

    for split_name in ["train", "val"]:
        img_dat = cache_dir / f"{split_name}_images.dat"
        msk_dat = cache_dir / f"{split_name}_masks.dat"
        total_count = 0

        # Stream slices sequentially to disk to keep memory tiny
        with open(img_dat, "wb") as fi, open(msk_dat, "wb") as fm:
            for c_idx, cid in enumerate(splits[split_name], 1):
                img_nii = nib.load(str(dataset_dir / "imagesTr" / f"{cid}_0000.nii.gz"))
                lbl_nii = nib.load(str(dataset_dir / "labelsTr" / f"{cid}.nii.gz"))
                img_vol = np.asarray(img_nii.dataobj, dtype=np.float32)
                lbl_vol = np.asarray(lbl_nii.dataobj, dtype=np.uint8)
                sag_axis = detect_sagittal_axis(img_nii)
                n_slices = img_vol.shape[sag_axis]

                fg_indices, bg_indices = [], []
                for s in range(n_slices):
                    m_s = extract_slice(lbl_vol, sag_axis, s)
                    if np.any(m_s > 0):
                        fg_indices.append(s)
                    else:
                        bg_indices.append(s)

                keep_bg = list(rng.choice(bg_indices, size=min(len(bg_indices), max(1, len(fg_indices) // 10)), replace=False)) if bg_indices else []
                keep_slices = sorted(fg_indices + [int(x) for x in keep_bg])

                for s in keep_slices:
                    i_s = extract_slice(img_vol, sag_axis, s)
                    m_s = extract_slice(lbl_vol, sag_axis, s)
                    i_res = np.array(
                        Image.fromarray(i_s).resize((input_size, input_size), Image.BILINEAR),
                        dtype=np.float32,
                    )
                    i_norm = normalize_2d_slice(i_res).astype(np.float16)
                    m_res = np.array(
                        Image.fromarray(m_s).resize((input_size, input_size), Image.NEAREST),
                        dtype=np.uint8,
                    )
                    fi.write(i_norm.tobytes())
                    fm.write(m_res.tobytes())
                    total_count += 1

                if c_idx % 50 == 0 or c_idx == len(splits[split_name]):
                    print(f"[CACHE] {split_name}: {c_idx}/{len(splits[split_name])} patients ({total_count} slices)", flush=True)

        manifest[split_name] = {
            "img_dat": str(img_dat),
            "msk_dat": str(msk_dat),
            "count": total_count,
            "size": input_size,
        }

    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    return manifest


class CachedSliceDataset(Dataset):
    """Zero-RAM memmap dataset loaded from cached binary slice files."""
    def __init__(self, entry: dict, augment: bool = False):
        self.augment = augment
        n = entry["count"]
        sz = entry["size"]
        self.images = np.memmap(entry["img_dat"], dtype=np.float16, mode="r", shape=(n, sz, sz))
        self.masks = np.memmap(entry["msk_dat"], dtype=np.uint8, mode="r", shape=(n, sz, sz))

    def __len__(self):
        return len(self.images)

    def __getitem__(self, idx):
        img = np.array(self.images[idx], dtype=np.float32)
        msk = np.array(self.masks[idx], dtype=np.int64)
        if self.augment:
            if np.random.random() > 0.5:
                img = np.fliplr(img).copy()
                msk = np.fliplr(msk).copy()
            if np.random.random() > 0.5:
                img = img + np.random.normal(0.0, 0.05, img.shape).astype(np.float32)
        return torch.from_numpy(img).unsqueeze(0).float(), torch.from_numpy(msk).long()


@torch.no_grad()
def predict_volume_3d(
    model: nn.Module,
    img_nii: nib.Nifti1Image,
    device: torch.device,
    input_size: int = 256,
    batch_size: int = 32,
) -> np.ndarray:
    """Run slice-by-slice 2D inference and restore native 3D NIfTI resolution."""
    vol = np.asarray(img_nii.dataobj, dtype=np.float32)
    sag_axis = detect_sagittal_axis(img_nii)
    n_slices = vol.shape[sag_axis]

    sample_shape = extract_slice(vol, sag_axis, 0).shape
    in_tensors = []
    for s in range(n_slices):
        slc = extract_slice(vol, sag_axis, s)
        slc_res = np.array(
            Image.fromarray(slc).resize((input_size, input_size), Image.BILINEAR),
            dtype=np.float32,
        )
        in_tensors.append(normalize_2d_slice(slc_res))

    x_all = torch.from_numpy(np.stack(in_tensors, axis=0)).unsqueeze(1).float()
    pred_vol = np.zeros(vol.shape, dtype=np.uint8)

    model.eval()
    for start in range(0, n_slices, batch_size):
        xb = x_all[start : start + batch_size].to(device, non_blocking=True)
        with autocast("cuda", enabled=(device.type == "cuda")):
            logits = model(xb)
            probs = torch.softmax(logits, dim=1)
        # Upsample probabilities back to native in-plane slice shape before argmax
        probs_native = nn.functional.interpolate(
            probs.float(), size=sample_shape, mode="bilinear", align_corners=False
        )
        preds_b = probs_native.argmax(dim=1).cpu().numpy().astype(np.uint8)
        for offset, slc_pred in enumerate(preds_b):
            insert_slice(pred_vol, sag_axis, start + offset, slc_pred)

    return pred_vol


def evaluate_case_list(
    model: nn.Module,
    cases: list,
    img_dir: Path,
    lbl_dir: Path,
    pred_out_dir: Path,
    device: torch.device,
) -> dict:
    """Evaluate 3D full-volume metrics across a list of patient case IDs."""
    pred_out_dir.mkdir(parents=True, exist_ok=True)
    per_case = []
    for idx, cid in enumerate(cases, 1):
        img_nii = nib.load(str(img_dir / f"{cid}_0000.nii.gz"))
        lbl_nii = nib.load(str(lbl_dir / f"{cid}.nii.gz"))
        gt = np.asarray(lbl_nii.dataobj, dtype=np.int16)
        spacing = tuple(float(z) for z in img_nii.header.get_zooms()[:3])

        t0 = time.time()
        pred = predict_volume_3d(model, img_nii, device=device)
        dt = time.time() - t0

        out_nii = nib.Nifti1Image(pred, img_nii.affine, img_nii.header)
        nib.save(out_nii, str(pred_out_dir / f"{cid}.nii.gz"))

        metrics = compute_volume_metrics(pred, gt, spacing_mm=spacing, compute_distances=True)
        metrics["case_id"] = cid
        metrics["inference_sec"] = round(dt, 3)
        per_case.append(metrics)
        if idx % 10 == 0 or idx == len(cases):
            print(f"  [EVAL] {idx}/{len(cases)} {cid} | macro_DSC={metrics['macro_foreground_dsc']:.4f} ({dt:.2f}s)")

    summary = summarize_case_metrics(per_case)
    return {"summary": summary, "cases": per_case}


def summarize_case_metrics(per_case: list) -> dict:
    """Aggregate case-level metrics with 95% bootstrap confidence intervals."""
    macro_vals = [c["macro_foreground_dsc"] for c in per_case]
    summary = {"macro_foreground_dsc": bootstrap_ci(macro_vals), "per_class": {}}
    for cid_str, cname in LABEL_NAMES.items():
        k = str(cid_str)
        summary["per_class"][cname] = {
            "dsc": bootstrap_ci([c["per_class"][k]["dsc"] for c in per_case]),
            "iou": bootstrap_ci([c["per_class"][k]["iou"] for c in per_case]),
            "hd95_mm": bootstrap_ci([c["per_class"][k]["hd95_mm"] for c in per_case]),
            "assd_mm": bootstrap_ci([c["per_class"][k]["assd_mm"] for c in per_case]),
            "volume_ratio": bootstrap_ci([c["per_class"][k]["volume_ratio"] for c in per_case]),
        }
    return summary


def main():
    parser = argparse.ArgumentParser(description="Train and evaluate real-MRI 6-class Attention U-Net baseline")
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--batch_size", type=int, default=24)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--skip_test", action="store_true")
    args = parser.parse_args()

    torch.manual_seed(42)
    np.random.seed(42)

    dataset_dir = Path(r"C:\data\kneeaxis_oaizib\nnUNet_raw\Dataset922_KneeOAIZIB")
    cache_dir = Path(r"C:\data\kneeaxis_oaizib\cache_attunet_2d")
    out_dir = Path(r"c:\Users\sanja\OneDrive\Desktop\ROSA_NEW\training\kneeaxis_pipeline\outputs\attunet_baseline")
    out_dir.mkdir(parents=True, exist_ok=True)

    with open(out_dir.parent / "splits_380_24_103.json") as f:
        splits = json.load(f)

    manifest = build_slice_cache(dataset_dir, splits, cache_dir, input_size=256)
    train_ds = CachedSliceDataset(manifest["train"], augment=True)
    val_ds = CachedSliceDataset(manifest["val"], augment=False)
    print(f"[DATA] Train slices: {len(train_ds)} | Val slices: {len(val_ds)}")

    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, num_workers=0, pin_memory=True)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, num_workers=0, pin_memory=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = AttentionUNet(in_channels=1, num_classes=6, init_features=64).to(device)
    total_params = sum(p.numel() for p in model.parameters())
    print(f"[MODEL] AttentionUNet (6-class): {total_params:,} parameters on {device}")

    criterion = CombinedLoss(num_classes=6).to(device)
    optimizer = optim.AdamW(model.parameters(), lr=args.lr, weight_decay=5e-5)
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs, eta_min=1e-6)
    scaler = GradScaler("cuda", enabled=(device.type == "cuda"))

    best_val_dice = -1.0
    best_epoch = -1
    ckpt_path = out_dir / "best_attunet_6class.pth"
    history = []
    t_start = time.time()

    for epoch in range(1, args.epochs + 1):
        model.train()
        tr_loss = 0.0
        n_tr = 0
        for xb, yb in train_loader:
            xb = xb.to(device, non_blocking=True)
            yb = yb.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            with autocast("cuda", enabled=(device.type == "cuda")):
                logits = model(xb)
                loss = criterion(logits, yb)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            tr_loss += loss.item() * xb.size(0)
            n_tr += xb.size(0)
        scheduler.step()

        # Slice-level validation check for checkpoint selection
        model.eval()
        val_loss = 0.0
        n_val = 0
        inter_c = np.zeros(6, dtype=np.float64)
        union_c = np.zeros(6, dtype=np.float64)
        with torch.no_grad():
            for xb, yb in val_loader:
                xb = xb.to(device, non_blocking=True)
                yb = yb.to(device, non_blocking=True)
                with autocast("cuda", enabled=(device.type == "cuda")):
                    logits = model(xb)
                    loss = criterion(logits, yb)
                val_loss += loss.item() * xb.size(0)
                n_val += xb.size(0)
                preds = logits.argmax(dim=1)
                for c in range(1, 6):
                    pc = (preds == c)
                    yc = (yb == c)
                    inter_c[c] += float((pc & yc).sum().item())
                    union_c[c] += float(pc.sum().item() + yc.sum().item())

        class_dsc = [(2.0 * inter_c[c] / (union_c[c] + 1e-8)) for c in range(1, 6)]
        val_macro_dsc = float(np.mean(class_dsc))
        row = {
            "epoch": epoch,
            "train_loss": round(tr_loss / max(1, n_tr), 5),
            "val_loss": round(val_loss / max(1, n_val), 5),
            "val_slice_macro_dsc": round(val_macro_dsc, 5),
            "lr": round(optimizer.param_groups[0]["lr"], 7),
        }
        history.append(row)
        tag = ""
        if val_macro_dsc > best_val_dice:
            best_val_dice = val_macro_dsc
            best_epoch = epoch
            torch.save(model.state_dict(), ckpt_path)
            tag = " *BEST*"
        print(f"  Epoch {epoch:2d}/{args.epochs} | tr_loss={row['train_loss']:.4f} | val_loss={row['val_loss']:.4f} | val_slice_DSC={val_macro_dsc:.4f}{tag}")

    train_min = (time.time() - t_start) / 60.0
    print(f"[TRAIN] Completed in {train_min:.2f} min. Best epoch={best_epoch}, val_slice_DSC={best_val_dice:.4f}")

    # Load best weights for genuine full-volume 3D evaluation
    model.load_state_dict(torch.load(ckpt_path, map_location=device))
    print("[EVAL] Running full-volume 3D evaluation on 24 validation volumes...")
    val_eval = evaluate_case_list(
        model, splits["val"], dataset_dir / "imagesTr", dataset_dir / "labelsTr",
        out_dir / "preds_val", device=device
    )

    test_eval = None
    if not args.skip_test:
        print("[EVAL] Running full-volume 3D evaluation on 103 held-out test volumes...")
        test_eval = evaluate_case_list(
            model, splits["test"], dataset_dir / "imagesTs", dataset_dir / "labelsTs",
            out_dir / "preds_test", device=device
        )

    results = {
        "model": "AttentionUNet (2D Sagittal Baseline, 6-Class)",
        "total_parameters": total_params,
        "epochs": args.epochs,
        "best_epoch": best_epoch,
        "training_time_min": round(train_min, 2),
        "checkpoint_path": str(ckpt_path),
        "checkpoint_sha256": compute_sha256(ckpt_path),
        "history": history,
        "val_3d": val_eval,
        "test_3d": test_eval,
    }
    with open(out_dir / "attunet_eval_results.json", "w") as f:
        json.dump(results, f, indent=2)
    print("[DONE] Saved", out_dir / "attunet_eval_results.json")
    print("  Val 3D macro DSC:", results["val_3d"]["summary"]["macro_foreground_dsc"])
    if test_eval:
        print("  Test 3D macro DSC:", results["test_3d"]["summary"]["macro_foreground_dsc"])


if __name__ == "__main__":
    main()
