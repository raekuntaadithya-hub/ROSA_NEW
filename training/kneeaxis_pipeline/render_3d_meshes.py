"""
Render publication-grade 3D surface comparison figures (Raw Conservative vs.
Explicit LCC-Cleaned) from predicted OAIZIB-CM NIfTIs, and export lightweight
(step_size=2) WebGL STL assets for the ROSA_NEW / KneeAxis 3D viewer.
Full-precision (step_size=1) STLs in mesh_qa_val24 / mesh_qa_test103 remain untouched.
"""

import argparse
from pathlib import Path
import numpy as np
import nibabel as nib
from skimage.measure import marching_cubes
from scipy.ndimage import label as cc_label
import trimesh
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from matplotlib.patches import Patch

STRUCTURES = [
    (1, "Femur", "#E8B960", 0.92),
    (2, "Femoral Cartilage", "#38BDF8", 0.96),
    (3, "Tibia", "#60A8E8", 0.92),
    (4, "Medial Tibial Cartilage", "#A855F7", 0.98),
    (5, "Lateral Tibial Cartilage", "#F43F5E", 0.98),
]


def extract_surface(mask: np.ndarray, affine: np.ndarray, neg_det: bool, step_size: int = 2):
    """Run 1-voxel padded Marching Cubes in physical mm coordinates."""
    padded = np.pad(mask.astype(np.float32), pad_width=1, mode="constant", constant_values=0.0)
    verts_pad, faces, _, _ = marching_cubes(padded, level=0.5, step_size=step_size, allow_degenerate=False)
    verts_ijk = verts_pad - 1.0
    homog = np.column_stack([verts_ijk, np.ones(len(verts_ijk), dtype=np.float64)])
    verts_mm = (affine @ homog.T).T[:, :3]
    if neg_det:
        faces = faces[:, [0, 2, 1]]
    return verts_mm, faces


def load_surfaces_from_stl_dir(web_stl_dir: Path, case_id: str, kind: str = "lcc"):
    """Load pre-generated preview STLs inside workspace (zero external disk dependency)."""
    layers = []
    for _, name, color, alpha in STRUCTURES:
        slug = name.lower().replace(" ", "_")
        stl_p = web_stl_dir / case_id / f"{case_id}_{slug}_{kind}.stl"
        if stl_p.exists():
            m = trimesh.load(str(stl_p), force="mesh", process=False)
            layers.append((name, np.asarray(m.vertices), np.asarray(m.faces), color, alpha))
    return layers


def build_case_surfaces(nifti_path: Path, web_stl_dir: Path = None, case_id: str = "", render_step: int = 2):
    if web_stl_dir is not None and (web_stl_dir / case_id / f"{case_id}_femur_lcc.stl").exists():
        raw_layers = load_surfaces_from_stl_dir(web_stl_dir, case_id, "raw")
        lcc_layers = load_surfaces_from_stl_dir(web_stl_dir, case_id, "lcc")
        if raw_layers and lcc_layers:
            return raw_layers, lcc_layers

    img = nib.load(str(nifti_path))
    vol = np.asarray(img.dataobj, dtype=np.int16)
    affine = img.affine.astype(np.float64)
    neg_det = np.linalg.det(affine[:3, :3]) < 0

    raw_layers = []
    lcc_layers = []

    if web_stl_dir is not None:
        (web_stl_dir / case_id).mkdir(parents=True, exist_ok=True)

    for cid, name, color, alpha in STRUCTURES:
        mask = vol == cid
        if not np.any(mask):
            continue

        # Raw conservative surface (for side-by-side illustration)
        v_raw, f_raw = extract_surface(mask, affine, neg_det, step_size=render_step)
        raw_layers.append((name, v_raw, f_raw, color, alpha))

        # Explicit LCC-cleaned surface
        labeled, num_cc = cc_label(mask)
        if num_cc > 0:
            sizes = np.bincount(labeled.ravel())[1:]
            lcc_mask = labeled == (int(np.argmax(sizes)) + 1)
            v_lcc, f_lcc = extract_surface(lcc_mask, affine, neg_det, step_size=render_step)
            lcc_layers.append((name, v_lcc, f_lcc, color, alpha))

            if web_stl_dir is not None:
                slug = name.lower().replace(" ", "_")
                m_lcc = trimesh.Trimesh(vertices=v_lcc, faces=f_lcc, process=False)
                m_lcc.export(str(web_stl_dir / case_id / f"{case_id}_{slug}_lcc.stl"))
                m_raw = trimesh.Trimesh(vertices=v_raw, faces=f_raw, process=False)
                m_raw.export(str(web_stl_dir / case_id / f"{case_id}_{slug}_raw.stl"))

    return raw_layers, lcc_layers


def plot_mesh_panel(ax, layers, title: str, elev: float = 12, azim: float = -65):
    all_verts = np.vstack([v for _, v, _, _, _ in layers])
    vmin, vmax = all_verts.min(axis=0), all_verts.max(axis=0)
    center = 0.5 * (vmin + vmax)
    half_span = 0.52 * float((vmax - vmin).max())

    # Render every triangle of the surface cleanly without pinhole skipping
    for name, verts, faces, color, alpha in layers:
        tris = verts[faces]
        poly = Poly3DCollection(tris, facecolors=color, linewidths=0, alpha=alpha, shade=True)
        ax.add_collection3d(poly)

    ax.set_xlim(center[0] - half_span, center[0] + half_span)
    ax.set_ylim(center[1] - half_span, center[1] + half_span)
    ax.set_zlim(center[2] - half_span, center[2] + half_span)
    ax.view_init(elev=elev, azim=azim)
    ax.set_facecolor("#0B1120")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_zticks([])
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.pane.fill = False
        axis.pane.set_edgecolor("#1E293B")
    ax.set_title(title, fontsize=9.5, fontweight="bold", color="#0F172A", pad=8)


def main():
    parser = argparse.ArgumentParser(description="Render 3D STL reconstruction QA figure and export WebGL preview STLs.")
    parser.add_argument("--raw_case", default="oaizib_034")
    parser.add_argument("--raw_dir", default=r"C:\data\kneeaxis_oaizib\nnUNet_results\Dataset922_KneeOAIZIB\preds_val_best_50ep")
    parser.add_argument("--clean_case", default="oaizib_407")
    parser.add_argument("--clean_dir", default=r"C:\data\kneeaxis_oaizib\nnUNet_results\Dataset922_KneeOAIZIB\preds_test_50ep")
    parser.add_argument("--extra_case", default="oaizib_446")
    parser.add_argument("--out_fig", default=r"c:\Users\sanja\OneDrive\Desktop\ROSA_NEW\training\kneeaxis_pipeline\outputs\figures\fig_3d_mesh_reconstruction.png")
    parser.add_argument("--web_stl_dir", default=r"c:\Users\sanja\OneDrive\Desktop\ROSA_NEW\backend\data\meshes\verified_oaizib")
    args = parser.parse_args()

    web_dir = Path(args.web_stl_dir)
    print(f"[3D] Building surfaces for {args.raw_case} and {args.clean_case}...", flush=True)
    raw_034, lcc_034 = build_case_surfaces(Path(args.raw_dir) / f"{args.raw_case}.nii.gz", None, args.raw_case, render_step=3)
    _, lcc_clean = build_case_surfaces(Path(args.clean_dir) / f"{args.clean_case}.nii.gz", None, args.clean_case, render_step=3)

    # Also ensure WebGL STLs (step_size=2) exist for viewer integration
    for cid, src_dir in [(args.raw_case, args.raw_dir), ("oaizib_204", args.raw_dir), (args.clean_case, args.clean_dir), (args.extra_case, args.clean_dir)]:
        if not (web_dir / cid / f"{cid}_femur_lcc.stl").exists():
            np_path = Path(src_dir) / f"{cid}.nii.gz"
            if np_path.exists():
                build_case_surfaces(np_path, web_dir, cid, render_step=2)

    fig = plt.figure(figsize=(13.5, 4.7), dpi=220)
    panels = [
        (raw_034, f"(a) {args.raw_case} — Raw Conservative STL\n(Retains 15.5% Outside-LCC Femur Fragments)"),
        (lcc_034, f"(b) {args.raw_case} — Explicit LCC-Filtered STL\n(Disconnected Islands Flagged & Removed)"),
        (lcc_clean, f"(c) {args.clean_case} — Held-Out Median Test\n(Macro DSC 0.8770, 5 Watertight Surfaces)"),
    ]
    for idx, (layers, title) in enumerate(panels, 1):
        ax = fig.add_subplot(1, 3, idx, projection="3d")
        plot_mesh_panel(ax, layers, title)

    handles = [Patch(facecolor=col, label=name) for _, name, col, _ in STRUCTURES]
    fig.legend(handles=handles, loc="lower center", ncol=5, frameon=False, fontsize=8.5, bbox_to_anchor=(0.5, 0.01))
    fig.suptitle("3D nnU-Net v2 Physical-Space Reconstruction: Conservative Raw vs. Explicit LCC Cleanup", fontsize=11, fontweight="bold", y=0.98)
    fig.tight_layout(rect=[0, 0.08, 1, 0.93])
    Path(args.out_fig).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.out_fig, dpi=220)
    plt.close(fig)
    print(f"[3D] Saved 3D mesh comparison figure -> {args.out_fig}", flush=True)


if __name__ == "__main__":
    main()
