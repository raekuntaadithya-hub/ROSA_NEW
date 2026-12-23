"""
Generate a crisp, unclipped Figure1_Pipeline.png summarizing the audited
KneeAxis 3D nnU-Net v2 + Conservative / LCC Mesh QA architecture.
"""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT_FIGS = [
    Path(r"c:\Users\sanja\OneDrive\Desktop\ROSA_NEW\docs\Figure1_Pipeline.png"),
    Path(r"c:\Users\sanja\OneDrive\Desktop\ROSA_NEW\training\kneeaxis_pipeline\outputs\figures\Figure1_Pipeline.png"),
]

BOXES = [
    ("1. OAIZIB-CM MRI", "3D WE DESS (RAS)\n380 Train / 24 Val\n103 Held-Out Test", "#EEF2FF", "#3730A3"),
    ("2. 3D nnU-Net v2", "6-Stage PlainConvUNet\nPatch 64×160×160\n50 Epochs (RTX 4060)", "#E0F2FE", "#075985"),
    ("3. 5-Class Masks", "Femur, Tibia &\n3 Cartilage Sheets\nFull-Vol 3D DSC / HD95", "#ECFDF5", "#065F46"),
    ("4. Marching Cubes", "1-Vox Pad + NIfTI Affine\nPhysical Coords (mm)\nRaw & Explicit LCC STL", "#FEF3C7", "#92400E"),
    ("5. Trimesh QA & App", "2-Manifold, Euler χ,\nΔV %, Outside-LCC %\nSHA-256 + WebGL STL", "#F3E8FF", "#6B21A8"),
]


def main():
    fig, ax = plt.subplots(figsize=(13.0, 3.0), dpi=260)
    ax.set_xlim(0.0, 15.6)
    ax.set_ylim(0.0, 3.4)
    ax.axis("off")

    w, h = 2.65, 2.0
    y0 = 0.65
    xs = [0.35 + i * 3.05 for i in range(len(BOXES))]

    for i, ((title, body, bg, fg), x) in enumerate(zip(BOXES, xs)):
        box = FancyBboxPatch(
            (x, y0), w, h,
            boxstyle="round,pad=0.12,rounding_size=0.18",
            facecolor=bg, edgecolor=fg, linewidth=1.6,
        )
        ax.add_patch(box)
        ax.text(x + w / 2, y0 + h - 0.38, title, ha="center", va="center", fontsize=10.0, fontweight="bold", color=fg)
        ax.text(x + w / 2, y0 + 0.72, body, ha="center", va="center", fontsize=8.3, color="#1E293B", linespacing=1.35)
        if i < len(BOXES) - 1:
            arr = FancyArrowPatch(
                (x + w + 0.14, y0 + h / 2),
                (xs[i + 1] - 0.14, y0 + h / 2),
                arrowstyle="-|>,head_length=6,head_width=4",
                linewidth=1.7, color="#334155",
            )
            ax.add_patch(arr)

    ax.text(7.8, 3.08, "KneeAxis: Auditable Five-Class Knee MRI Segmentation, Physical-Space Meshing & QA Pipeline",
            ha="center", va="center", fontsize=11.0, fontweight="bold", color="#0F172A")
    fig.subplots_adjust(left=0.01, right=0.99, top=0.97, bottom=0.03)
    for out in OUT_FIGS:
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out, dpi=260, bbox_inches="tight", pad_inches=0.12)
        print(f"Saved {out}")
    plt.close(fig)


if __name__ == "__main__":
    main()
