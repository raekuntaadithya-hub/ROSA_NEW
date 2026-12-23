"""
Conservative Affine-Aware 3D Surface Extraction & Independent Trimesh QA Audit.
Enforces four geometric invariants without silent largest-component deletion:
  1. Zero silent anatomy removal (every predicted foreground voxel is retained).
  2. 1-voxel zero-padding around borders to prevent open boundary loops.
  3. Native NIfTI 4x4 affine preservation into physical scanner space (mm).
  4. Independent Trimesh reload audit: vertex welding, 2-manifold watertightness,
     Euler characteristic, boundary/non-manifold edges, bounding box excess,
     voxel-to-mesh volume error (Delta V), and outside-LCC warning telemetry.
"""

import argparse
import json
from pathlib import Path
import numpy as np
import nibabel as nib
from skimage.measure import marching_cubes
from scipy.ndimage import label as cc_label
import trimesh

from common_metrics import LABEL_NAMES, compute_sha256


def _extract_and_reload_mesh(
    mask: np.ndarray,
    affine: np.ndarray,
    neg_det: bool,
    stl_path: Path = None,
) -> trimesh.Trimesh:
    """Run 1-voxel padded Marching Cubes in physical mm and optionally export/reload STL."""
    padded = np.pad(mask.astype(np.float32), pad_width=1, mode="constant", constant_values=0.0)
    verts_pad, faces, _, _ = marching_cubes(padded, level=0.5, step_size=1, allow_degenerate=False)
    verts_ijk = verts_pad - 1.0
    homog = np.column_stack([verts_ijk, np.ones(len(verts_ijk), dtype=np.float64)])
    verts_mm = (affine @ homog.T).T[:, :3]
    if neg_det:
        faces = faces[:, [0, 2, 1]]

    raw_mesh = trimesh.Trimesh(vertices=verts_mm, faces=faces, process=False)
    if stl_path is not None:
        raw_mesh.export(str(stl_path))
        reloaded = trimesh.load(str(stl_path), force="mesh", process=False)
    else:
        reloaded = raw_mesh.copy()

    reloaded.merge_vertices()
    if reloaded.volume < 0:
        reloaded.invert()
    return reloaded


def extract_and_audit_case(
    nifti_mask_path: Path,
    stl_out_dir: Path,
    case_id: str,
    save_stl: bool = True,
) -> dict:
    """Extract all 5 structures from a 3D NIfTI prediction and run independent Trimesh QA."""
    img = nib.load(str(nifti_mask_path))
    vol = np.asarray(img.dataobj, dtype=np.int16)
    affine = img.affine.astype(np.float64)
    voxel_vol_mm3 = float(abs(np.linalg.det(affine[:3, :3])))
    neg_det = np.linalg.det(affine[:3, :3]) < 0

    # Physical voxel bounding limits from corners of nonzero or full grid
    nx, ny, nz = vol.shape
    corners_ijk = np.array([
        [0, 0, 0, 1], [nx - 1, 0, 0, 1], [0, ny - 1, 0, 1], [0, 0, nz - 1, 1],
        [nx - 1, ny - 1, 0, 1], [nx - 1, 0, nz - 1, 1], [0, ny - 1, nz - 1, 1],
        [nx - 1, ny - 1, nz - 1, 1],
    ], dtype=np.float64)
    corners_mm = (affine @ corners_ijk.T).T[:, :3]
    grid_min_mm = corners_mm.min(axis=0)
    grid_max_mm = corners_mm.max(axis=0)

    stl_out_dir.mkdir(parents=True, exist_ok=True)
    case_results = {}

    for cls_id, cls_name in LABEL_NAMES.items():
        mask = (vol == cls_id)
        voxel_count = int(mask.sum())
        if voxel_count == 0:
            case_results[cls_name] = {
                "class_id": cls_id,
                "voxel_count": 0,
                "qa_status": "EMPTY",
                "is_watertight": False,
            }
            continue

        # 6-connected component audit (do NOT delete disconnected islands)
        labeled_cc, num_cc = cc_label(mask)
        cc_sizes = np.bincount(labeled_cc.ravel())[1:]
        lcc_voxels = int(cc_sizes.max()) if len(cc_sizes) > 0 else 0
        outside_lcc_pct = float(100.0 * (voxel_count - lcc_voxels) / voxel_count)

        safe_name = cls_name.lower().replace(" ", "_")
        stl_path = stl_out_dir / f"{case_id}_{safe_name}.stl"
        reloaded = _extract_and_reload_mesh(mask, affine, neg_det, stl_path=stl_path if save_stl else None)

        # Edge multiplicity audit for strict 2-manifold topology
        edges_sorted = np.sort(reloaded.edges_sorted, axis=1)
        _, edge_counts = np.unique(edges_sorted, axis=0, return_counts=True)
        boundary_edges = int((edge_counts == 1).sum())
        non_manifold_edges = int((edge_counts > 2).sum())
        is_watertight = bool(reloaded.is_watertight and boundary_edges == 0 and non_manifold_edges == 0)

        mesh_vol_mm3 = float(abs(reloaded.volume))
        mesh_area_mm2 = float(reloaded.area)
        voxel_vol_total_mm3 = float(voxel_count * voxel_vol_mm3)
        rel_vol_err_pct = float(100.0 * abs(mesh_vol_mm3 - voxel_vol_total_mm3) / voxel_vol_total_mm3)

        # Bounding box excess beyond physical NIfTI grid (mm)
        m_min, m_max = reloaded.bounds
        excess_low = np.maximum(0.0, grid_min_mm - m_min)
        excess_high = np.maximum(0.0, m_max - grid_max_mm)
        coord_excess_mm = float(max(excess_low.max(), excess_high.max()))

        mesh_cc_count = len(reloaded.split(only_watertight=False))
        qa_pass = is_watertight and (coord_excess_mm <= 0.5)

        # Optional LCC-cleaned STL export (explicitly separated from raw conservative QA)
        lcc_stl_path = stl_out_dir / f"{case_id}_{safe_name}_lcc.stl"
        lcc_metrics = None
        if save_stl and num_cc > 0:
            lcc_id = int(np.argmax(cc_sizes)) + 1
            lcc_reloaded = _extract_and_reload_mesh(labeled_cc == lcc_id, affine, neg_det, stl_path=lcc_stl_path)
            lcc_metrics = {
                "mesh_volume_mm3": round(float(abs(lcc_reloaded.volume)), 3),
                "surface_area_mm2": round(float(lcc_reloaded.area), 3),
                "is_watertight": bool(lcc_reloaded.is_watertight),
                "stl_path": str(lcc_stl_path),
                "stl_sha256": compute_sha256(lcc_stl_path),
            }

        case_results[cls_name] = {
            "class_id": cls_id,
            "voxel_count": voxel_count,
            "voxel_volume_mm3": round(voxel_vol_total_mm3, 3),
            "mesh_volume_mm3": round(mesh_vol_mm3, 3),
            "surface_area_mm2": round(mesh_area_mm2, 3),
            "relative_volume_error_pct": round(rel_vol_err_pct, 4),
            "vertices": int(len(reloaded.vertices)),
            "faces": int(len(reloaded.faces)),
            "euler_characteristic": int(reloaded.euler_number),
            "is_watertight": is_watertight,
            "boundary_edges": boundary_edges,
            "non_manifold_edges": non_manifold_edges,
            "coord_boundary_excess_mm": round(coord_excess_mm, 4),
            "voxel_connected_components": int(num_cc),
            "mesh_connected_components": int(mesh_cc_count),
            "outside_lcc_voxel_pct": round(outside_lcc_pct, 2),
            "stl_path": str(stl_path) if save_stl else None,
            "stl_sha256": compute_sha256(stl_path) if save_stl else None,
            "lcc_export": lcc_metrics,
            "qa_status": "PASS" if qa_pass else "FAIL",
        }

    return {
        "case_id": case_id,
        "mask_path": str(nifti_mask_path),
        "voxel_volume_mm3_per_voxel": round(voxel_vol_mm3, 6),
        "structures": case_results,
    }


def main():
    parser = argparse.ArgumentParser(description="Run independent Marching Cubes + Trimesh QA on predicted masks.")
    parser.add_argument("--pred_dir", type=str, required=True, help="Directory with predicted *.nii.gz masks")
    parser.add_argument("--out_dir", type=str, required=True, help="Directory to save STL and QA JSON reports")
    parser.add_argument("--save_stl_cases", type=str, default="oaizib_018", help="Comma-separated case IDs to persist STL files for (or 'all')")
    args = parser.parse_args()

    pred_dir = Path(args.pred_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stl_dir = out_dir / "stl_exports"

    save_set = set(s.strip() for s in args.save_stl_cases.split(",") if s.strip())
    save_all = ("all" in save_set)

    masks = sorted(pred_dir.glob("*.nii.gz"))
    print(f"[QA] Auditing {len(masks)} predicted NIfTI masks in {pred_dir}...")

    reports = []
    for m_path in masks:
        cid = m_path.name.replace(".nii.gz", "")
        rep = extract_and_audit_case(
            m_path, stl_dir / cid, cid, save_stl=(save_all or cid in save_set)
        )
        reports.append(rep)

    # Aggregate summary
    summary = {"num_cases": len(reports), "per_structure": {}}
    for cls_name in LABEL_NAMES.values():
        items = [r["structures"][cls_name] for r in reports if cls_name in r["structures"] and r["structures"][cls_name]["qa_status"] != "EMPTY"]
        passed = sum(1 for x in items if x["qa_status"] == "PASS")
        errs = [x["relative_volume_error_pct"] for x in items]
        outside_lcc = [x["outside_lcc_voxel_pct"] for x in items]
        summary["per_structure"][cls_name] = {
            "evaluated": len(items),
            "passed": passed,
            "pass_rate_pct": round(100.0 * passed / len(items), 2) if items else 0.0,
            "mean_rel_vol_error_pct": round(float(np.mean(errs)), 4) if errs else None,
            "max_rel_vol_error_pct": round(float(np.max(errs)), 4) if errs else None,
            "mean_outside_lcc_pct": round(float(np.mean(outside_lcc)), 2) if outside_lcc else None,
        }

    out_json = out_dir / "mesh_qa_summary.json"
    with open(out_json, "w") as f:
        json.dump({"summary": summary, "cases": reports}, f, indent=2)
    print(f"[QA] Saved full QA report to {out_json}")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
