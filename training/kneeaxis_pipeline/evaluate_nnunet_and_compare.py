"""
Unified Evaluation, Provenance Manifest & Publication Figure Generator
for KneeAxis (3D nnU-Net v2 vs. 2D Attention U-Net Baseline on OAIZIB-CM).
"""

import argparse
import json
from pathlib import Path
import numpy as np
import nibabel as nib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from matplotlib.patches import Patch

from common_metrics import (
    LABEL_NAMES, compute_volume_metrics, bootstrap_ci, compute_sha256
)


def eval_prediction_dir(pred_dir: Path, img_dir: Path, lbl_dir: Path, cases: list) -> dict:
    per_case = []
    for idx, cid in enumerate(cases, 1):
        p_path = pred_dir / f"{cid}.nii.gz"
        g_path = lbl_dir / f"{cid}.nii.gz"
        i_path = img_dir / f"{cid}_0000.nii.gz"
        if not p_path.exists():
            raise FileNotFoundError(f"Missing prediction {p_path}")
        pred = np.asarray(nib.load(str(p_path)).dataobj, dtype=np.int16)
        gt_nii = nib.load(str(g_path))
        gt = np.asarray(gt_nii.dataobj, dtype=np.int16)
        spacing = tuple(float(z) for z in gt_nii.header.get_zooms()[:3])
        m = compute_volume_metrics(pred, gt, spacing_mm=spacing, compute_distances=True)
        m["case_id"] = cid
        per_case.append(m)
        if idx % 10 == 0 or idx == len(cases):
            print(f"  [METRICS] {idx}/{len(cases)} {cid} | macro_DSC={m['macro_foreground_dsc']:.4f}")

    macro_vals = [c["macro_foreground_dsc"] for c in per_case]
    summary = {"macro_foreground_dsc": bootstrap_ci(macro_vals), "per_class": {}}
    for cid_int, cname in LABEL_NAMES.items():
        k = str(cid_int)
        summary["per_class"][cname] = {
            "dsc": bootstrap_ci([c["per_class"][k]["dsc"] for c in per_case]),
            "iou": bootstrap_ci([c["per_class"][k]["iou"] for c in per_case]),
            "hd95_mm": bootstrap_ci([c["per_class"][k]["hd95_mm"] for c in per_case]),
            "assd_mm": bootstrap_ci([c["per_class"][k]["assd_mm"] for c in per_case]),
            "volume_ratio": bootstrap_ci([c["per_class"][k]["volume_ratio"] for c in per_case]),
        }
    return {"summary": summary, "cases": per_case}


def generate_nnunet_val_test_chart(val_summary: dict, test_summary: dict, out_png: Path):
    """Compare Val-24 vs Held-out Test-103 full-volume 3D DSC with 95% bootstrap CIs."""
    names = list(LABEL_NAMES.values()) + ["Macro Mean"]
    val_means = [val_summary["per_class"][n]["dsc"]["mean"] for n in LABEL_NAMES.values()] + [val_summary["macro_foreground_dsc"]["mean"]]
    test_means = [test_summary["per_class"][n]["dsc"]["mean"] for n in LABEL_NAMES.values()] + [test_summary["macro_foreground_dsc"]["mean"]]

    test_err_lo = [max(0.0, test_summary["per_class"][n]["dsc"]["mean"] - test_summary["per_class"][n]["dsc"]["ci_low"]) for n in LABEL_NAMES.values()] + [
        max(0.0, test_summary["macro_foreground_dsc"]["mean"] - test_summary["macro_foreground_dsc"]["ci_low"])
    ]
    test_err_hi = [max(0.0, test_summary["per_class"][n]["dsc"]["ci_high"] - test_summary["per_class"][n]["dsc"]["mean"]) for n in LABEL_NAMES.values()] + [
        max(0.0, test_summary["macro_foreground_dsc"]["ci_high"] - test_summary["macro_foreground_dsc"]["mean"])
    ]

    y = np.arange(len(names))
    h = 0.35
    fig, ax = plt.subplots(figsize=(8.6, 5.0), dpi=240)
    ax.barh(y - h / 2, val_means, height=h, color="#64748B", label="Validation Cohort (n = 24)")
    ax.barh(y + h / 2, test_means, height=h, xerr=[test_err_lo, test_err_hi], capsize=3, color="#0F4C81", label="Held-Out Test Set (n = 103, 95% CI)")
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=9.5)
    ax.invert_yaxis()
    ax.set_xlim(0.0, 1.09)
    ax.set_xlabel("Full-Volume 3D Dice Similarity Coefficient (DSC)", fontsize=10)
    ax.set_title("3D nnU-Net v2 Generalization: Validation (n=24) vs. Held-Out Test (n=103)", fontsize=11, fontweight="bold", pad=28)
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=True, fontsize=9)
    for idx, (v, t) in enumerate(zip(val_means, test_means)):
        ax.text(min(1.02, v + 0.012), idx - h / 2, f"{v:.3f}", va="center", fontsize=8, color="#334155")
        ax.text(min(1.02, t + test_err_hi[idx] + 0.012), idx + h / 2, f"{t:.3f}", va="center", fontsize=8, color="#0F4C81", fontweight="bold")
    fig.tight_layout()
    fig.savefig(out_png, dpi=240)
    plt.close(fig)


def generate_test_boxplot(test_cases: list, out_png: Path):
    """Per-case 3D DSC distribution across all 103 held-out OAIZIB-CM test volumes."""
    labels = list(LABEL_NAMES.values()) + ["Macro Mean"]
    data = [
        [c["per_class"][str(cid)]["dsc"] for c in test_cases]
        for cid in LABEL_NAMES.keys()
    ] + [[c["macro_foreground_dsc"] for c in test_cases]]

    fig, ax = plt.subplots(figsize=(8.6, 4.6), dpi=240)
    bp = ax.boxplot(data, tick_labels=labels, patch_artist=True, showfliers=True, medianprops={"color": "#0F172A", "linewidth": 1.6})
    palette = ["#F59E0B", "#38BDF8", "#10B981", "#A855F7", "#F43F5E", "#0F4C81"]
    for patch, col in zip(bp["boxes"], palette):
        patch.set_facecolor(col)
        patch.set_alpha(0.65)
    ax.set_ylim(0.0, 1.03)
    ax.set_ylabel("3D Dice Similarity Coefficient (DSC)", fontsize=10)
    ax.set_title("Per-Patient 3D DSC Distribution Across Held-Out OAIZIB-CM Test Cohort (n = 103)", fontsize=11, fontweight="bold")
    ax.tick_params(axis="x", rotation=15, labelsize=8.5)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(out_png, dpi=240)
    plt.close(fig)


def generate_comparison_chart(att_summary: dict, nnu_summary: dict, out_png: Path, title_suffix: str):
    names = list(LABEL_NAMES.values()) + ["Macro Mean"]
    att_means = [att_summary["per_class"][n]["dsc"]["mean"] for n in LABEL_NAMES.values()] + [att_summary["macro_foreground_dsc"]["mean"]]
    nnu_means = [nnu_summary["per_class"][n]["dsc"]["mean"] for n in LABEL_NAMES.values()] + [nnu_summary["macro_foreground_dsc"]["mean"]]

    nnu_err_lo = [nnu_summary["per_class"][n]["dsc"]["mean"] - nnu_summary["per_class"][n]["dsc"]["ci_low"] for n in LABEL_NAMES.values()] + [
        nnu_summary["macro_foreground_dsc"]["mean"] - nnu_summary["macro_foreground_dsc"]["ci_low"]
    ]
    nnu_err_hi = [nnu_summary["per_class"][n]["dsc"]["ci_high"] - nnu_summary["per_class"][n]["dsc"]["mean"] for n in LABEL_NAMES.values()] + [
        nnu_summary["macro_foreground_dsc"]["ci_high"] - nnu_summary["macro_foreground_dsc"]["mean"]
    ]

    y = np.arange(len(names))
    h = 0.35
    fig, ax = plt.subplots(figsize=(8.2, 4.6), dpi=240)
    ax.barh(y + h / 2, att_means, height=h, color="#94A3B8", label="2D Attention U-Net Baseline")
    ax.barh(y - h / 2, nnu_means, height=h, xerr=[nnu_err_lo, nnu_err_hi], capsize=3, color="#0F4C81", label="3D nnU-Net v2 (Verified)")
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=9.5)
    ax.invert_yaxis()
    ax.set_xlim(0.0, 1.05)
    ax.set_xlabel("Full-Volume 3D Dice Similarity Coefficient (DSC)", fontsize=10)
    ax.set_title(f"Structure-Wise 3D DSC Comparison ({title_suffix})", fontsize=11, fontweight="bold")
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    ax.legend(loc="lower right", fontsize=9)
    for idx, (a, n) in enumerate(zip(att_means, nnu_means)):
        ax.text(min(1.01, n + 0.015), idx - h / 2, f"{n:.3f}", va="center", fontsize=8, color="#0F4C81", fontweight="bold")
        ax.text(min(1.01, a + 0.015), idx + h / 2, f"{a:.3f}", va="center", fontsize=8, color="#475569")
    fig.tight_layout()
    fig.savefig(out_png, dpi=240)
    plt.close(fig)


def generate_qualitative_overlay(
    case_id: str,
    img_path: Path,
    gt_path: Path,
    nnu_path: Path,
    out_png: Path,
    att_path: Path = None,
):
    img = np.asarray(nib.load(str(img_path)).dataobj, dtype=np.float32)
    gt = np.asarray(nib.load(str(gt_path)).dataobj, dtype=np.int16)
    nnu = np.asarray(nib.load(str(nnu_path)).dataobj, dtype=np.int16)
    att = np.asarray(nib.load(str(att_path)).dataobj, dtype=np.int16) if (att_path and att_path.exists()) else None

    # Pick sagittal slice containing richest cartilage overlap
    zooms = np.asarray(nib.load(str(img_path)).header.get_zooms()[:3])
    ax = int(np.argmax(zooms))
    cart_counts = [int(((gt.take(s, axis=ax) == 2) | (gt.take(s, axis=ax) == 4) | (gt.take(s, axis=ax) == 5)).sum()) for s in range(gt.shape[ax])]
    best_s = int(np.argmax(cart_counts))

    sl_img = np.rot90(img.take(best_s, axis=ax))
    sl_gt = np.rot90(gt.take(best_s, axis=ax))
    sl_nnu = np.rot90(nnu.take(best_s, axis=ax))

    cmap = plt.cm.colors.ListedColormap(["#00000000", "#F59E0B", "#38BDF8", "#10B981", "#A855F7", "#F43F5E"])
    if att is not None:
        sl_att = np.rot90(att.take(best_s, axis=ax))
        panels = [
            ("DESS MRI Slice", sl_img, None, None),
            ("Expert Ground Truth", sl_img, sl_gt, None),
            ("2D Attention U-Net", sl_img, sl_att, None),
            ("3D nnU-Net v2", sl_img, sl_nnu, None),
        ]
    else:
        disagree = ((sl_gt > 0) | (sl_nnu > 0)) & (sl_gt != sl_nnu)
        panels = [
            ("DESS MRI Slice", sl_img, None, None),
            ("Expert Ground Truth", sl_img, sl_gt, None),
            ("3D nnU-Net v2 Prediction", sl_img, sl_nnu, None),
            ("Voxel Disagreement", sl_img, None, disagree),
        ]

    fig, axes = plt.subplots(1, len(panels), figsize=(12, 3.65), dpi=220)
    for axp, (title, bg, mask, err_mask) in zip(axes, panels):
        axp.imshow(bg, cmap="gray")
        if mask is not None:
            axp.imshow(np.ma.masked_where(mask == 0, mask), cmap=cmap, vmin=0, vmax=5, alpha=0.55, interpolation="nearest")
        if err_mask is not None:
            axp.imshow(np.ma.masked_where(~err_mask, err_mask.astype(np.float32)), cmap="Reds", vmin=0, vmax=1, alpha=0.75, interpolation="nearest")
        axp.set_title(title, fontsize=9.5, fontweight="bold")
        axp.axis("off")
    legend_handles = [
        Patch(facecolor="#F59E0B", label="Femur"),
        Patch(facecolor="#38BDF8", label="Femoral Cartilage"),
        Patch(facecolor="#10B981", label="Tibia"),
        Patch(facecolor="#A855F7", label="Medial Tibial Cart."),
        Patch(facecolor="#F43F5E", label="Lateral Tibial Cart."),
        Patch(facecolor="#B91C1C", label="Voxel Disagreement"),
    ]
    fig.legend(handles=legend_handles, loc="lower center", ncol=6, frameon=False, fontsize=8, bbox_to_anchor=(0.5, 0.01))
    fig.suptitle(f"Qualitative Sagittal Overlay — Case {case_id} (Slice {best_s})", fontsize=10.5, y=0.98)
    fig.tight_layout(rect=[0, 0.08, 1, 0.94])
    fig.savefig(out_png, dpi=220)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="Evaluate nnU-Net v2 predictions and build master paper outputs.")
    parser.add_argument("--nnu_val_dir", type=str, required=True)
    parser.add_argument("--nnu_test_dir", type=str, required=True)
    parser.add_argument("--nnu_ckpt", type=str, required=True)
    parser.add_argument("--plots_only", action="store_true")
    args = parser.parse_args()

    dataset_dir = Path(r"C:\data\kneeaxis_oaizib\nnUNet_raw\Dataset922_KneeOAIZIB")
    base_out = Path(r"c:\Users\sanja\OneDrive\Desktop\ROSA_NEW\training\kneeaxis_pipeline\outputs")
    with open(base_out / "splits_380_24_103.json") as f:
        splits = json.load(f)

    att_json = base_out / "attunet_baseline" / "attunet_eval_results.json"
    att_res = json.load(open(att_json)) if att_json.exists() else None
    master_path = base_out / "master_verified_results.json"

    if args.plots_only and master_path.exists():
        with open(master_path) as f:
            master = json.load(f)
        nnu_val = {"summary": master["val_24"]["nnunet"], "cases": master["nnunet_val_cases"]}
        nnu_test = {"summary": master["test_103"]["nnunet"], "cases": master["nnunet_test_cases"]}
    else:
        print("[METRICS] Evaluating 3D nnU-Net v2 on 24 validation cases...")
        nnu_val = eval_prediction_dir(Path(args.nnu_val_dir), dataset_dir / "imagesTr", dataset_dir / "labelsTr", splits["val"])
        print("[METRICS] Evaluating 3D nnU-Net v2 on 103 held-out test cases...")
        nnu_test = eval_prediction_dir(Path(args.nnu_test_dir), dataset_dir / "imagesTs", dataset_dir / "labelsTs", splits["test"])

        ckpt_path = Path(args.nnu_ckpt)
        master = {
            "nnunet_checkpoint_path": str(ckpt_path),
            "nnunet_checkpoint_sha256": compute_sha256(ckpt_path) if ckpt_path.exists() else None,
            "attunet_checkpoint_path": att_res["checkpoint_path"] if att_res else None,
            "attunet_checkpoint_sha256": att_res["checkpoint_sha256"] if att_res else None,
            "splits_sha256": compute_sha256(base_out / "splits_380_24_103.json"),
            "val_24": {
                "attunet": att_res["val_3d"]["summary"] if att_res else None,
                "nnunet": nnu_val["summary"],
            },
            "test_103": {
                "attunet": att_res["test_3d"]["summary"] if (att_res and att_res.get("test_3d")) else None,
                "nnunet": nnu_test["summary"],
            },
            "nnunet_val_cases": nnu_val["cases"],
            "nnunet_test_cases": nnu_test["cases"],
        }
        with open(master_path, "w") as f:
            json.dump(master, f, indent=2)

    figs_dir = base_out / "figures"
    figs_dir.mkdir(parents=True, exist_ok=True)
    generate_nnunet_val_test_chart(nnu_val["summary"], nnu_test["summary"], figs_dir / "fig_val24_vs_test103_dsc.png")
    generate_test_boxplot(nnu_test["cases"], figs_dir / "fig_test103_boxplot.png")

    if att_res:
        generate_comparison_chart(att_res["val_3d"]["summary"], nnu_val["summary"], figs_dir / "fig_val24_dsc.png", "24-Case Patient-Split Validation")
        if att_res.get("test_3d"):
            generate_comparison_chart(att_res["test_3d"]["summary"], nnu_test["summary"], figs_dir / "fig_test103_dsc.png", "103-Case Held-Out Test Set")

    # Select median held-out test case by Macro DSC for unbiased qualitative figure
    sorted_test = sorted(nnu_test["cases"], key=lambda x: x["macro_foreground_dsc"])
    rep_test_case = sorted_test[len(sorted_test) // 2]["case_id"]
    best_test_case = sorted_test[-1]["case_id"]
    for label_tag, cid in [("median_test", rep_test_case), ("best_test", best_test_case)]:
        generate_qualitative_overlay(
            cid,
            dataset_dir / "imagesTs" / f"{cid}_0000.nii.gz",
            dataset_dir / "labelsTs" / f"{cid}.nii.gz",
            Path(args.nnu_test_dir) / f"{cid}.nii.gz",
            figs_dir / f"fig_qualitative_{label_tag}.png",
        )
    rep_val_case = splits["val"][0]
    att_pred_path = base_out / "attunet_baseline" / "preds_val" / f"{rep_val_case}.nii.gz"
    generate_qualitative_overlay(
        rep_val_case,
        dataset_dir / "imagesTr" / f"{rep_val_case}_0000.nii.gz",
        dataset_dir / "labelsTr" / f"{rep_val_case}.nii.gz",
        Path(args.nnu_val_dir) / f"{rep_val_case}.nii.gz",
        figs_dir / "fig_qualitative_overlay.png",
        att_path=att_pred_path if att_res else None,
    )
    print(f"[DONE] Master verified results saved. Median test={rep_test_case}, Best test={best_test_case}")


if __name__ == "__main__":
    main()
