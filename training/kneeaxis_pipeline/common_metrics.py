"""
Shared 3D volumetric, boundary distance (HD95 / ASSD in mm), bootstrap CI,
and SHA-256 provenance utilities for the KneeAxis pipeline.
"""

import hashlib
import numpy as np
from pathlib import Path
from scipy.ndimage import binary_erosion
from scipy.spatial import cKDTree

LABEL_NAMES = {
    1: "Femur",
    2: "Femoral Cartilage",
    3: "Tibia",
    4: "Medial Tibial Cartilage",
    5: "Lateral Tibial Cartilage",
}


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file in streaming chunks."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_surface_points_mm(mask: np.ndarray, spacing_mm: tuple) -> np.ndarray:
    """Extract physical-coordinate surface points (mm) via 6-connected binary erosion."""
    if not np.any(mask):
        return np.empty((0, 3), dtype=np.float32)
    eroded = binary_erosion(mask, border_value=0)
    surface = mask ^ eroded
    coords = np.argwhere(surface).astype(np.float32)
    coords *= np.asarray(spacing_mm, dtype=np.float32)[None, :]
    return coords


def compute_volume_metrics(
    pred: np.ndarray,
    gt: np.ndarray,
    spacing_mm: tuple,
    classes=(1, 2, 3, 4, 5),
    compute_distances: bool = True,
) -> dict:
    """
    Compute per-class 3D DSC, IoU, volume ratio, and physical-mm HD95 / ASSD.
    """
    per_class = {}
    dsc_list = []

    for c in classes:
        p_c = pred == c
        g_c = gt == c
        p_sum = int(p_c.sum())
        g_sum = int(g_c.sum())
        inter = int(np.logical_and(p_c, g_c).sum())
        union = p_sum + g_sum - inter

        if p_sum + g_sum == 0:
            dsc = 1.0
            iou = 1.0
        else:
            dsc = float((2.0 * inter) / (p_sum + g_sum))
            iou = float(inter / union) if union > 0 else 0.0

        vol_ratio = float(p_sum / g_sum) if g_sum > 0 else (1.0 if p_sum == 0 else float("inf"))

        hd95_mm = None
        assd_mm = None
        if compute_distances:
            if p_sum > 0 and g_sum > 0:
                pts_p = extract_surface_points_mm(p_c, spacing_mm)
                pts_g = extract_surface_points_mm(g_c, spacing_mm)
                d_pg, _ = cKDTree(pts_g).query(pts_p, k=1, workers=-1)
                d_gp, _ = cKDTree(pts_p).query(pts_g, k=1, workers=-1)
                all_d = np.concatenate([d_pg, d_gp])
                hd95_mm = float(np.percentile(all_d, 95))
                assd_mm = float(0.5 * (d_pg.mean() + d_gp.mean()))
            elif p_sum == 0 and g_sum == 0:
                hd95_mm = 0.0
                assd_mm = 0.0
            else:
                # Missing prediction when ground truth exists -> penalize as NaN (excluded/flagged)
                hd95_mm = float("nan")
                assd_mm = float("nan")

        per_class[str(c)] = {
            "name": LABEL_NAMES.get(c, f"Class_{c}"),
            "dsc": dsc,
            "iou": iou,
            "pred_voxels": p_sum,
            "gt_voxels": g_sum,
            "volume_ratio": vol_ratio,
            "hd95_mm": hd95_mm,
            "assd_mm": assd_mm,
        }
        dsc_list.append(dsc)

    return {
        "macro_foreground_dsc": float(np.mean(dsc_list)),
        "per_class": per_class,
    }


def bootstrap_ci(values: list, n_resamples: int = 10000, seed: int = 42, alpha: float = 0.05) -> dict:
    """Compute percentile bootstrap confidence interval across case-level scores."""
    arr = np.asarray([v for v in values if not np.isnan(v)], dtype=np.float64)
    if len(arr) == 0:
        return {"mean": None, "std": None, "ci_low": None, "ci_high": None, "n": 0}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_resamples, len(arr)))
    means = arr[idx].mean(axis=1)
    lo = float(np.percentile(means, 100.0 * (alpha / 2.0)))
    hi = float(np.percentile(means, 100.0 * (1.0 - alpha / 2.0)))
    return {
        "mean": float(arr.mean()),
        "std": float(arr.std(ddof=1)) if len(arr) > 1 else 0.0,
        "ci_low": lo,
        "ci_high": hi,
        "n": int(len(arr)),
    }
