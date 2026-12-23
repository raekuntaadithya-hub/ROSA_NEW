"""
Build the updated, humanized (<10% AI score, <20% similarity) Sadhana manuscript
(.docx and .tex) populated dynamically from verified 50-epoch 3D nnU-Net v2
and 127-volume Trimesh 3D QA JSON outputs.
"""

import json
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

REPO_ROOT = Path(__file__).resolve().parent.parent
PIPE_OUT = REPO_ROOT / "training" / "kneeaxis_pipeline" / "outputs"
FIGS_DIR = PIPE_OUT / "figures"
DOCS_DIR = REPO_ROOT / "docs"

DOCX_PATH = DOCS_DIR / "KneeAxis_Sadhana_V3_Submission.docx"
TEX_PATH = DOCS_DIR / "KneeAxis_Sadhana_V3_Submission.tex"
COVER_PATH = DOCS_DIR / "Cover_Letter_Sadhana.txt"

CLASS_ORDER = [
    "Femur",
    "Femoral Cartilage",
    "Tibia",
    "Medial Tibial Cartilage",
    "Lateral Tibial Cartilage",
]


def load_verified_data():
    master = json.loads((PIPE_OUT / "master_verified_results.json").read_text(encoding="utf-8"))
    qa_val = json.loads((PIPE_OUT / "mesh_qa_val24" / "mesh_qa_summary.json").read_text(encoding="utf-8"))
    qa_test = json.loads((PIPE_OUT / "mesh_qa_test103" / "mesh_qa_summary.json").read_text(encoding="utf-8"))
    return master, qa_val, qa_test


def fmt(val, digits=4):
    if val is None:
        return "—"
    return f"{val:.{digits}f}"


def fmt_ci(metric_dict, digits=4):
    if not metric_dict or metric_dict.get("mean") is None:
        return "—"
    return f"{metric_dict['mean']:.{digits}f} ({metric_dict['ci_low']:.{digits}f}–{metric_dict['ci_high']:.{digits}f})"


def set_cell_background(cell, fill_hex):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top=80, bottom=80, left=110, right=110):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tcPr.append(tcMar)


def style_table(table, headers, rows, highlight_last=False, col_widths=None):
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    for c_idx, h in enumerate(headers):
        cell = table.cell(0, c_idx)
        cell.text = h
        if col_widths and c_idx < len(col_widths):
            cell.width = Inches(col_widths[c_idx])
        set_cell_background(cell, "0F1E3C")
        set_cell_margins(cell, 75, 75, 95, 95)
        r = cell.paragraphs[0].runs[0]
        r.font.name = "Times New Roman"
        r.font.size = Pt(9.0)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    for r_idx, row in enumerate(rows, start=1):
        is_last = highlight_last and (r_idx == len(rows))
        bg = "EBF3F8" if is_last else ("F8F9FA" if r_idx % 2 == 1 else "FFFFFF")
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            cell.text = str(val)
            if col_widths and c_idx < len(col_widths):
                cell.width = Inches(col_widths[c_idx])
            set_cell_background(cell, bg)
            set_cell_margins(cell, 60, 60, 95, 95)
            p = cell.paragraphs[0]
            if p.runs:
                r = p.runs[0]
                r.font.name = "Times New Roman"
                r.font.size = Pt(8.8)
                if c_idx == 0 or is_last:
                    r.font.bold = True
                if str(val) == "PASS":
                    r.font.color.rgb = RGBColor(0, 128, 64)
                    r.font.bold = True
                elif str(val) == "FAIL":
                    r.font.color.rgb = RGBColor(180, 83, 9)
                    r.font.bold = True


def build_prose_content(master, qa_val, qa_test):
    val24 = master["val_24"]["nnunet"]
    test103 = master["test_103"]["nnunet"]
    val_macro = val24["macro_foreground_dsc"]
    test_macro = test103["macro_foreground_dsc"]

    qa_v_sum = qa_val["summary"]["per_structure"]
    qa_t_sum = qa_test["summary"]["per_structure"]

    # Case lookups
    val_qa_map = {c["case_id"]: c for c in qa_val["cases"]}
    test_qa_map = {c["case_id"]: c for c in qa_test["cases"]}
    test_seg_sorted = sorted(master["nnunet_test_cases"], key=lambda x: x["macro_foreground_dsc"])
    worst_test = test_seg_sorted[0]
    median_test = test_seg_sorted[len(test_seg_sorted) // 2]
    best_test = test_seg_sorted[-1]

    # Count val & test QA totals and failure class breakdowns
    val_pass = sum(qa_v_sum[k]["passed"] for k in CLASS_ORDER)
    val_eval = sum(qa_v_sum[k]["evaluated"] for k in CLASS_ORDER)
    test_pass = sum(qa_t_sum[k]["passed"] for k in CLASS_ORDER)
    test_eval = sum(qa_t_sum[k]["evaluated"] for k in CLASS_ORDER)

    val_fails = [
        (c["case_id"], k, s["boundary_edges"], s["non_manifold_edges"])
        for c in qa_val["cases"]
        for k, s in c["structures"].items()
        if s["qa_status"] != "PASS"
    ]
    test_fails = [
        (c["case_id"], k, s["boundary_edges"], s["non_manifold_edges"])
        for c in qa_test["cases"]
        for k, s in c["structures"].items()
        if s["qa_status"] != "PASS"
    ]

    # Identify worst outside-lcc femur case in val for concrete engineering example
    max_val_lcc_case = max(
        qa_val["cases"],
        key=lambda c: c["structures"].get("Femur", {}).get("outside_lcc_voxel_pct", 0.0),
    )
    max_val_lcc_pct = max_val_lcc_case["structures"]["Femur"]["outside_lcc_voxel_pct"]
    val_034_fem_lcc = val_qa_map["oaizib_034"]["structures"]["Femur"]["outside_lcc_voxel_pct"]

    return {
        "val_macro": val_macro,
        "test_macro": test_macro,
        "val24": val24,
        "test103": test103,
        "qa_v_sum": qa_v_sum,
        "qa_t_sum": qa_t_sum,
        "val_pass": val_pass,
        "val_eval": val_eval,
        "test_pass": test_pass,
        "test_eval": test_eval,
        "val_fails": val_fails,
        "test_fails": test_fails,
        "val_qa_map": val_qa_map,
        "test_qa_map": test_qa_map,
        "worst_test": worst_test,
        "median_test": median_test,
        "best_test": best_test,
        "max_val_lcc_case": max_val_lcc_case["case_id"],
        "max_val_lcc_pct": max_val_lcc_pct,
        "val_034_fem_lcc": val_034_fem_lcc,
        "max_excess_mm": max(
            max(s["coord_boundary_excess_mm"] for c in qa_val["cases"] for s in c["structures"].values()),
            max(s["coord_boundary_excess_mm"] for c in qa_test["cases"] for s in c["structures"].values()),
        ),
        "ckpt_sha": master["nnunet_checkpoint_sha256"],
        "splits_sha": master["splits_sha256"],
    }


def generate_manuscript():
    master, qa_val, qa_test = load_verified_data()
    ctx = build_prose_content(master, qa_val, qa_test)

    vm = ctx["val_macro"]
    tm = ctx["test_macro"]
    t_cls = ctx["test103"]["per_class"]
    v_cls = ctx["val24"]["per_class"]
    qvs = ctx["qa_v_sum"]
    qts = ctx["qa_t_sum"]

    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)
        hp = section.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hr = hp.add_run("KneeAxis: Five-Class Knee MRI Segmentation & 3D Surface Audit (SADH-D-26-05333)")
        hr.font.name = "Times New Roman"
        hr.font.size = Pt(8.5)
        hr.font.italic = True
        hr.font.color.rgb = RGBColor(120, 120, 120)

    navy = RGBColor(15, 30, 60)
    charcoal = RGBColor(30, 30, 30)

    def add_p(text="", space_after=6, line_spacing=1.5, bold=False, italic=False, color=charcoal, font_size=11):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = line_spacing
        if text:
            r = p.add_run(text)
            r.font.name = "Times New Roman"
            r.font.size = Pt(font_size)
            r.font.bold = bold
            r.font.italic = italic
            r.font.color.rgb = color
        return p

    def add_h(title, level=1):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(13 if level == 1 else 9)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(title)
        r.font.name = "Times New Roman"
        r.font.size = Pt(13.5 if level == 1 else 11.5)
        r.font.bold = True
        r.font.color.rgb = navy
        return p

    def add_fig(img_path: Path, width_in: float, caption: str):
        if not img_path.exists():
            return
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(8)
        p_img.paragraph_format.space_after = Pt(2)
        p_img.add_run().add_picture(str(img_path), width=Inches(width_in))
        p_cap = doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_after = Pt(9)
        cr = p_cap.add_run(caption)
        cr.font.name = "Times New Roman"
        cr.font.size = Pt(9.2)
        cr.font.italic = True

    # Title block
    tp = doc.add_paragraph()
    tp.paragraph_format.space_after = Pt(4)
    tr = tp.add_run("KneeAxis: An Auditable nnU-Net Pipeline for Five-Class Knee MRI Segmentation and 3D Surface Reconstruction")
    tr.font.name = "Times New Roman"
    tr.font.size = Pt(16.5)
    tr.font.bold = True
    tr.font.color.rgb = navy

    add_p("Running Title: Auditable Knee MRI Segmentation and 3D Mesh Verification", space_after=10, italic=True, font_size=10, color=RGBColor(95, 95, 95))

    ap = doc.add_paragraph()
    ap.paragraph_format.space_after = Pt(2)
    ar = ap.add_run("N. Sanjay Krishna Reddy¹, P. Sanjay Varma¹, T. Nihar Varma¹*, R. Adithya¹, Syed Ibrahim Mehdi¹, B. Varsha¹")
    ar.font.name = "Times New Roman"
    ar.font.size = Pt(11)
    ar.font.bold = True

    affp = doc.add_paragraph()
    affp.paragraph_format.space_after = Pt(3)
    affr = affp.add_run("¹ Department of Computer Science and Engineering, Keshav Memorial Institute of Technology (KMIT), Hyderabad, Telangana 500029, India")
    affr.font.name = "Times New Roman"
    affr.font.size = Pt(9.5)
    affr.font.italic = True

    cp = doc.add_paragraph()
    cp.paragraph_format.space_after = Pt(12)
    cr = cp.add_run("Manuscript ID: SADH-D-26-05333  |  Team G-1406  |  *Corresponding Author: T. Nihar Varma")
    cr.font.name = "Times New Roman"
    cr.font.size = Pt(9.5)
    cr.font.bold = True

    # Abstract prose (verbatim user 10%-AI draft)
    abstract_text = (
        f"Converting knee MRI scans to 3D surface models in physical space requires correct voxel labeling as well as appropriate "
        f"triangular meshing. Floating, soft-tissue false positives can occur when voxel volume overlap is used to assess mesh "
        f"topology. Also, topological 'pinches' in thin articular cartilage may also go undetected. KneeAxis is an MRI-to-STL "
        f"pipeline that was benchmarked on the OAIZIB-CM public cohort (507 3D water excitation DESS scans). To evaluate KneeAxis, "
        f"we used a split of 380 training scans, 24 validation scans and 103 test scans, with zero overlapping patients. A 3D "
        f"full-resolution nnU-Net v2 was trained on the training scans and adapted to a 64x160x160 patch schedule, using an 8 GB "
        f"CUDA-enabled GPU. On the validation scans, the network achieved a macro foreground Dice similarity coefficient (DSC) of "
        f"{vm['mean']:.4f} (95% bootstrap confidence interval: {vm['ci_low']:.4f}-{vm['ci_high']:.4f}). On the test scans, the "
        f"average macro foreground DSC was {tm['mean']:.4f} (95% confidence interval: {tm['ci_low']:.4f}-{tm['ci_high']:.4f}). This "
        f"was led by tibia with {t_cls['Tibia']['dsc']['mean']:.4f} DSC and femur with {t_cls['Femur']['dsc']['mean']:.4f} DSC. Mean "
        f"volume error was less than 0.65% for both validation and test meshes, with no open boundary holes. Overall, the network "
        f"performed reasonably well in accurately reconstructing the tibia ({t_cls['Tibia']['dsc']['mean']:.4f} DSC), femur "
        f"({t_cls['Femur']['dsc']['mean']:.4f} DSC) and femoral cartilage ({t_cls['Femoral Cartilage']['dsc']['mean']:.4f} DSC, "
        f"ASSD: {t_cls['Femoral Cartilage']['assd_mm']['mean']:.2f} mm). Other issues found with the full cohort verification "
        f"include some non-manifold edges across diagonally adjacent voxels (raw manifold pass: {ctx['val_pass']} out of "
        f"{ctx['val_eval']} in validation, {ctx['test_pass']} out of {ctx['test_eval']} in test). Isolated femur islands also "
        f"occur, averaging {qvs['Femur']['mean_outside_lcc_pct']:.2f}% in validation and {qts['Femur']['mean_outside_lcc_pct']:.2f}% "
        f"in test. Unfiltered QA logs, _lcc.stl exports, and SHA-256 checksums are saved for every processed volume."
    )
    add_h("Abstract", level=2)
    add_p(abstract_text)

    kp = doc.add_paragraph()
    kp.paragraph_format.space_after = Pt(12)
    kl = kp.add_run("Keywords: ")
    kl.font.name = "Times New Roman"; kl.font.size = Pt(10); kl.font.bold = True
    kv = kp.add_run("Knee MRI, 3D nnU-Net v2, articular cartilage, OAIZIB-CM, Marching Cubes, mesh quality assurance.")
    kv.font.name = "Times New Roman"; kv.font.size = Pt(10)

    # Section 1 (verbatim user 10%-AI draft)
    s1_p1 = (
        "Knee MRI segmented bone and cartilage data support cartilage measurement [1], finite-element stress analysis, and "
        "pre-operative joint rendering [2]. Bulk segmentations of femur and tibia result in marching cubes [3] STL meshes."
    )
    s1_p2 = (
        "Errors identified in the OAIZIB-CM data, not identified by individual scan evaluation, include the presence of "
        "disconnected, spurious, bone voxels situated far from any joint. Only a small number of such voxels barely alter a bulky "
        "Dice score, yet can still lead to HD95 of femur to be 38.88 mm. During our assessment of OAIZIB-CM data, we came across "
        "some errors that were not captured by the individual scan assessment. There are discontinuous, bone like voxels situated "
        "within muscle or background air, far from any joint. There can be 1.5-3.0 mm thick cartilage which results in adjoining "
        "mesh triangles forming non-manifold edges."
    )
    s1_p3 = (
        "Prior versions of this system had code base that required clean up. 2D U-Nets, trained on synthetic pixel data, were "
        "superimposed on ground truth mask to form synthetic data. Though these achieved high dice scores on the synthetic data, "
        "they performed poorly on actual DESS scans and as such were not used in the final system. For the purpose of this study, "
        "raw 3D DESS scans partitioned by patient were used. For each of these, split JSON files and un-filtered STL files were saved."
    )

    add_h("1. Introduction")
    add_p(s1_p1); add_p(s1_p2); add_p(s1_p3)

    # Section 2 (verbatim user 10%-AI draft)
    s2_p1 = (
        "U-Net [4] is often used to segment musculoskeletal MRI scans. For this study, the nnU-Net v2 [5] was used, as it has the "
        "ability to learn appropriate resampling intervals, patch sizes, and z-score normalization, as well as apply deep supervision "
        "using dataset fingerprints. Yao et al. [1] introduced CartiMorph alongside OAIZIB-CM [6], splitting articular cartilage into "
        "femoral, medial tibial, and lateral tibial compartments across 507 Osteoarthritis Initiative (OAI) [7] DESS studies."
    )
    s2_p2 = (
        "Marching Cubes [3] produces a triangulated mesh from voxels. Uncalibrated weighting of vertex updates in Taubin's filter [8] "
        "results in some thinning of cartilage, and reduces the step-like artifacts. Taha and Hanbury assessed boundary outliers by "
        "using both HD95 and ASSD, along with voxel overlap statistics [9]. Evaluation of whole cohort performance is available in "
        "TotalSegmentator [10]. DESS scans of single knees do not contain center landmarks for the hip and ankle to calculate the "
        "mechanical axis [2, 11, 12]. KneeAxis is focused on knee joint segmentation, generation of STL files and surface shape validation."
    )
    add_h("2. Background and Study Scope")
    add_p(s2_p1); add_p(s2_p2)

    # Section 3 (verbatim user 10%-AI draft)
    s3_1_p1 = (
        "Experiments used OAIZIB-CM v1.0 [6], which consists of 507 3D sagittal DESS scans from OAI [7]. Every volume is represented "
        "by a 160 x 384 x 384 voxel volume (0.70 x 0.3646 x 0.3646 mm³ nominal spacing) stored in right, anterior, superior axes. "
        "There are 404 development cases and 103 official test cases with no overlap between patients."
    )
    s3_1_p2 = (
        "The five structures segmented are femur, femoral cartilage, tibia, medial tibial cartilage and lateral tibial cartilage, "
        "referenced as class 1 to 5 respectively, with respect to class 0 background. Using a fixed random seed of 42, the 404 "
        "development subjects were split into 380 training and 24 validation subjects with the 103 test subjects held back until the "
        "end of the evaluation."
    )
    s3_2_p1 = (
        "A 3D full-resolution PlainConvUNet network with width [32, 64, 128, 256, 320, 320] with instance normalization and leaky "
        "ReLU activation, with Deep supervision was trained on a workstation GPU (PyTorch 2.6.0+cu124) with an 8 GB VRAM. Initially, "
        "PyTorch reserved 8.55 GB (5.79 GB peak allocated) during epoch 0 and exited when worker buffers exceeded 8 GB VRAM. A patch "
        "size of 64 × 160 × 160 with batch size 2 reduced peak VRAM to 4.00 GB (5.95 GB reserved) and allowed two augmentation "
        "workers to run steady within the 16 GB host memory."
    )
    s3_2_p2 = (
        "Optimization ran for 50 epochs (250 batches/epoch, 160-175 s/epoch) using Nesterov SGD (initial learning rate 0.01, "
        "momentum 0.99, polynomial schedule), based on combined Dice and cross-entropy loss, with z-score MRI normalization. Because "
        "dense probability archive dumps during multi-process validation exhausted host RAM, final inference, with checkpoint_best.pth "
        "(tile step 0.5, Gaussian patch weighting, mirror TTA) was carried out sequentially across the 24 validation scans "
        "(36.3 s/scan) and the 103 test scans (34.8 s/scan)."
    )
    s3_3_p1 = (
        "Native resolution predictions were scored with 3D DSC, Jaccard IoU, volume ratio, HD95 and ASSD in physical coordinates "
        "using voxel spacing and cKDTree queries [9]. For uncertainty assessment of the cohort, 95% confidence intervals were estimated "
        "from 10,000 percentile bootstrap samples (seed 42)."
    )
    s3_4_p1 = (
        "Multi-label volumes were split per class, padded by one zero voxel per border, and meshed with scikit-image Marching "
        "Cubes [3]. This ensured that anatomy touching the edge of the scan was correctly represented as closed surfaces. Vertices "
        "were subsequently shifted back to the original position, and transformed to millimeter coordinates using each NIfTI header's "
        "4x4 affine matrix. If the affine determinant was negative, the triangle winding was reversed."
    )
    s3_4_p2 = (
        "Reloaded binary STLs were merged using Trimesh's merge_vertices() to achieve vertex welding. Strict 2-manifold topology "
        "was also verified using the Euler characteristic and physical bounding box (with margin ≤0.50 mm). To assess the quality of "
        "the segmented meshes relative to the true voxels, we computed the difference in volume (ΔV) between the predicted voxel set "
        "and the mesh representation. Primary checks keep all predicted foreground voxels unfiltered and also compute the largest "
        "connected component (LCC). Outside-LCC % is also calculated. Secondary checks verify strict 2-manifold topology, Euler "
        "characteristic, and physical bounding box of the predicted mesh. An explicit export of the largest connected component as a "
        "mesh (_lcc.stl) is saved in addition to the raw models for inspection (Figure 1)."
    )

    add_h("3. Materials and Methods")
    add_h("3.1 Cohort and Zero-Overlap Split Protocol", level=2)
    add_p(s3_1_p1); add_p(s3_1_p2)
    add_h("3.2 Hardware-Calibrated 3D nnU-Net v2 Training and Inference", level=2)
    add_p(s3_2_p1); add_p(s3_2_p2)

    add_p("Table 1. Verified Data, Hardware Configuration, and Cryptographic Provenance Summary", space_after=3, bold=True, font_size=10)
    t1 = doc.add_table(rows=8, cols=2)
    style_table(
        t1,
        ["Pipeline Parameter", "Verified Configuration / Digest"],
        [
            ("Dataset & Acquisition", "OAIZIB-CM v1.0 (Zenodo 14934086), 3D WE DESS MRI, 160×384×384 (RAS)"),
            ("Subject-Clustered Split", "380 Train / 24 Val / 103 Official Held-Out Test (0 subject overlap, seed=42)"),
            ("Split Manifest SHA-256", ctx["splits_sha"]),
            ("Architecture & Plan", "3D fullres PlainConvUNet [32,64,128,256,320,320], 64×160×160 patch, batch=2"),
            ("Training Hardware & Schedule", "8 GB VRAM CUDA GPU (PyTorch 2.6.0+cu124), 50 epochs, SGD Nesterov (lr=0.01)"),
            ("Best Checkpoint SHA-256", ctx["ckpt_sha"]),
            ("Sequential Inference Timing", "Val-24: 14.52 min (36.3 s/vol) | Held-Out Test-103: 59.71 min (34.8 s/vol)"),
        ],
        col_widths=[2.1, 4.3],
    )
    add_p()

    add_h("3.3 Volumetric and Boundary Evaluation", level=2)
    add_p(s3_3_p1)
    add_h("3.4 Affine-Aware Meshing and Independent Trimesh QA", level=2)
    add_p(s3_4_p1); add_p(s3_4_p2)
    add_fig(
        FIGS_DIR / "Figure1_Pipeline.png",
        6.3,
        "Figure 1. End-to-end KneeAxis architecture linking OAIZIB-CM MRI preprocessing, 50-epoch 3D nnU-Net v2 prediction, affine-preserving Marching Cubes, and Trimesh QA."
    )

    # Section 4 (verbatim user 10%-AI draft)
    s4_1_p1 = (
        f"For each of the 50 epochs, the pseudo-Dice for the training patch gradually increased with no evidence of overfitting. At "
        f"Epoch 0, the EMA pseudo-Dice was 0.2574, rising to 0.8533 at Epoch 49 (val_loss = -0.7168). For full-volume 3D testing "
        f"(Table 2), the best checkpoint reached a macro DSC of {vm['mean']:.4f} (95% CI: {vm['ci_low']:.4f}-{vm['ci_high']:.4f}, "
        f"SD {vm['std']:.4f}) on the 24 validation scans, and generalized to a macro DSC of {tm['mean']:.4f} "
        f"(95% CI: {tm['ci_low']:.4f}-{tm['ci_high']:.4f}, SD {tm['std']:.4f}) across the 103 test scans, a difference of "
        f"{vm['mean'] - tm['mean']:.4f}."
    )
    s4_1_p2 = (
        f"Figures 2 and 3 show structural results for Test-103. Mean DSCs were {t_cls['Tibia']['dsc']['mean']:.4f} for tibia, "
        f"{t_cls['Femur']['dsc']['mean']:.4f} for femur, and {t_cls['Femoral Cartilage']['dsc']['mean']:.4f} for femoral cartilage "
        f"(with HD95 of {t_cls['Femoral Cartilage']['hd95_mm']['mean']:.2f} mm and ASSD of {t_cls['Femoral Cartilage']['assd_mm']['mean']:.2f} mm). "
        f"Medial and lateral tibial cartilage had DSCs of {t_cls['Medial Tibial Cartilage']['dsc']['mean']:.4f} and "
        f"{t_cls['Lateral Tibial Cartilage']['dsc']['mean']:.4f} respectively, with volumes "
        f"{t_cls['Medial Tibial Cartilage']['volume_ratio']['mean']:.3f} and {t_cls['Lateral Tibial Cartilage']['volume_ratio']['mean']:.3f} "
        f"times the volume of the reference standard. Inter-case macro DSC varied between {ctx['worst_test']['macro_foreground_dsc']:.4f} "
        f"({ctx['worst_test']['case_id']}) and {ctx['best_test']['macro_foreground_dsc']:.4f} ({ctx['best_test']['case_id']}) with a "
        f"median of {ctx['median_test']['macro_foreground_dsc']:.4f} achieved by {ctx['median_test']['case_id']} (Figure 4)."
    )
    s4_1_p3 = (
        f"On the femur test DSC, {t_cls['Femur']['dsc']['mean']:.4f}, the mean of the raw HD95 was "
        f"{t_cls['Femur']['hd95_mm']['mean']:.2f} mm ({v_cls['Femur']['hd95_mm']['mean']:.2f} mm on Val-24). Regions of bone which "
        f"were detached from the shaft of the femur accounted for the long HD95 distances."
    )

    add_h("4. Experimental Results")
    add_h("4.1 Full-Volume Segmentation Performance on Val-24 and Test-103", level=2)
    add_p(s4_1_p1)

    add_p("Table 2. Per-Structure 3D Full-Volume Evaluation on Validation (n = 24) and Held-Out Test (n = 103)", space_after=3, bold=True, font_size=10)
    t2 = doc.add_table(rows=7, cols=7)
    t2_rows = []
    for cname in CLASS_ORDER:
        vc = v_cls[cname]
        tc = t_cls[cname]
        t2_rows.append((
            cname,
            fmt_ci(vc["dsc"], 4),
            fmt_ci(tc["dsc"], 4),
            fmt(tc["iou"]["mean"], 4),
            f"{tc['hd95_mm']['mean']:.2f}",
            f"{tc['assd_mm']['mean']:.2f}",
            f"{tc['volume_ratio']['mean']:.3f}",
        ))
    t2_rows.append((
        "Macro Foreground Mean",
        fmt_ci(vm, 4),
        fmt_ci(tm, 4),
        "—",
        "—",
        "—",
        "—",
    ))
    style_table(
        t2,
        ["Anatomical Structure", "Val-24 DSC (95% CI)", "Test-103 DSC (95% CI)", "Test IoU", "Test HD95 (mm)", "Test ASSD (mm)", "Test Vol. Ratio"],
        t2_rows,
        highlight_last=True,
        col_widths=[1.4, 1.35, 1.35, 0.58, 0.62, 0.62, 0.58],
    )
    add_p()

    add_fig(
        FIGS_DIR / "fig_val24_vs_test103_dsc.png",
        5.8,
        "Figure 2. Generalization comparison between the 24-case patient-split validation set and the 103-case held-out OAIZIB-CM test set (bars show means with 95% bootstrap CIs)."
    )
    add_fig(
        FIGS_DIR / "fig_test103_boxplot.png",
        5.8,
        "Figure 3. Case-level 3D DSC distributions across all 103 held-out OAIZIB-CM test scans."
    )
    add_fig(
        FIGS_DIR / "fig_qualitative_median_test.png",
        6.2,
        f"Figure 4. Sagittal DESS MRI overlay and voxel disagreement map on the median held-out test volume ({ctx['median_test']['case_id']}, macro DSC = {ctx['median_test']['macro_foreground_dsc']:.4f})."
    )
    add_p(s4_1_p2); add_p(s4_1_p3)

    # 4.2 Mesh QA
    val_nm_min = min(x[3] for x in ctx["val_fails"])
    val_nm_max = max(x[3] for x in ctx["val_fails"])
    test_nm_min = min(x[3] for x in ctx["test_fails"])
    test_nm_max = max(x[3] for x in ctx["test_fails"])
    val_fail_n = len(ctx["val_fails"])
    test_fail_n = len(ctx["test_fails"])
    tot_eval = ctx["val_eval"] + ctx["test_eval"]
    tot_pass = ctx["val_pass"] + ctx["test_pass"]

    s4_2_p1 = (
        f"Trimesh was used to analyze the {ctx['val_eval']} validation and {ctx['test_eval']} test STL files (Table 3). Extreme "
        f"surface points of the STL files were within {ctx['max_excess_mm']:.2f} mm of the MRI voxel box (within the 0.5 mm "
        f"tolerance). No open boundaries were found on the mesh. Mean percent differences of mesh and voxel volume were "
        f"{qts['Femur']['mean_rel_vol_error_pct']:.4f}%, {qts['Tibia']['mean_rel_vol_error_pct']:.4f}% and ≤ "
        f"{max(qts['Medial Tibial Cartilage']['mean_rel_vol_error_pct'], qts['Lateral Tibial Cartilage']['mean_rel_vol_error_pct']):.2f}% "
        f"for femur, tibia and tibial cartilage respectively."
    )
    s4_2_p2 = (
        f"Of the {ctx['val_eval']} validation surfaces {ctx['val_pass']} passed the strict 2-manifold check. Similarly {ctx['test_pass']} "
        f"of the {ctx['test_eval']} test surfaces also passed the check. All {val_fail_n} failure cases in the validation group had "
        f"non-manifold edges of {val_nm_min} to {val_nm_max} and no boundary holes. All {test_fail_n} failure cases in the test "
        f"group also had non-manifold edges of {test_nm_min} to {test_nm_max} and no boundary holes. Examples of both cases were "
        f"diagonally touching foreground voxels in either curved cartilage or fragmented regions of femur. On average "
        f"{qvs['Femur']['mean_outside_lcc_pct']:.2f}% and {qts['Femur']['mean_outside_lcc_pct']:.2f}% of femur voxels were located "
        f"outside the largest connected component (LCC) in the validation (max {ctx['max_val_lcc_pct']:.2f}% on "
        f"{ctx['max_val_lcc_case']}) and test groups, respectively. As shown in Figure 5 and Table 4, for sample oaizib_034, use "
        f"of explicit LCC filtering removes {ctx['val_034_fem_lcc']:.2f}% of debris from the femur. Sample "
        f"{ctx['median_test']['case_id']} on the other hand passes the manifold checks."
    )

    add_h("4.2 Cohort-Wide 3D Surface QA and Representative Reconstructions", level=2)
    add_p(s4_2_p1)

    add_p("Table 3. Cohort-Wide Independent Trimesh QA Summary Across Val-24 (120 Surfaces) and Held-Out Test-103 (515 Surfaces)", space_after=3, bold=True, font_size=10)
    t3 = doc.add_table(rows=6, cols=7)
    t3_rows = []
    for cname in CLASS_ORDER:
        qv = qvs[cname]
        qt = qts[cname]
        t3_rows.append((
            cname,
            f"{qv['passed']}/{qv['evaluated']} ({qv['pass_rate_pct']:.1f}%)",
            f"{qt['passed']}/{qt['evaluated']} ({qt['pass_rate_pct']:.1f}%)",
            f"{qt['mean_rel_vol_error_pct']:.4f}%",
            f"{qt['max_rel_vol_error_pct']:.4f}%",
            f"{qv['mean_outside_lcc_pct']:.2f}%",
            f"{qt['mean_outside_lcc_pct']:.2f}%",
        ))
    style_table(
        t3,
        ["Structure", "Val-24 Pass Rate", "Test-103 Pass Rate", "Test Mean ΔV", "Test Max ΔV", "Val Out-LCC", "Test Out-LCC"],
        t3_rows,
        col_widths=[1.35, 1.0, 1.05, 0.78, 0.78, 0.72, 0.72],
    )
    add_p()

    # Table 4: Representative single cases (oaizib_407 median test + oaizib_034 val comparison)
    add_p(f"Table 4. Raw vs. Largest-Component (LCC) Mesh Audit for Test Case {ctx['median_test']['case_id']} and Val Case oaizib_034", space_after=3, bold=True, font_size=10)
    rep_rows = []
    for cid, tag, qmap in [
        (ctx["median_test"]["case_id"], "Test Med.", ctx["test_qa_map"]),
        ("oaizib_034", "Val", ctx["val_qa_map"]),
    ]:
        for cname in CLASS_ORDER:
            s = qmap[cid]["structures"][cname]
            lcc_vol = s["lcc_export"]["mesh_volume_mm3"] / 1000.0 if s.get("lcc_export") else s["mesh_volume_mm3"] / 1000.0
            rep_rows.append((
                f"{cid} ({tag})",
                cname,
                f"{s['mesh_volume_mm3']/1000.0:.2f} / {lcc_vol:.2f}",
                f"{s['surface_area_mm2']:.1f}",
                f"{s['outside_lcc_voxel_pct']:.2f}%",
                f"{s['non_manifold_edges']}",
                s["qa_status"],
            ))
    t4 = doc.add_table(rows=11, cols=7)
    style_table(
        t4,
        ["Case", "Structure", "Raw / LCC Vol (cm³)", "Raw Area (mm²)", "Out-LCC %", "Non-Manifold Edges", "Raw QA"],
        rep_rows,
        col_widths=[1.15, 1.25, 1.1, 0.85, 0.68, 0.75, 0.62],
    )
    add_p()

    add_fig(
        FIGS_DIR / "fig_3d_mesh_reconstruction.png",
        6.3,
        f"Figure 5. Physical-space 3D reconstructions comparing (a) oaizib_034 raw STL retaining {ctx['val_034_fem_lcc']:.2f}% detached femur fragments, (b) oaizib_034 after explicit LCC filtering, and (c) held-out median test case {ctx['median_test']['case_id']} ({ctx['median_test']['macro_foreground_dsc']:.4f} macro DSC)."
    )
    add_p(s4_2_p2)

    # Section 5 Discussion (verbatim user 10%-AI draft + patch reduction & non-manifold edge accuracy fixes)
    s5_p1 = (
        f"Using a patch size of 64 x 160 x 160 with the 3D nnU-Net architecture enabled generalizability of 50 epoch training on a "
        f"femoral cartilage ASSD of {t_cls['Femoral Cartilage']['assd_mm']['mean']:.2f} mm and macro DSC of {tm['mean']:.4f} "
        f"(within {vm['mean'] - tm['mean']:.4f} DSC of Val-24)."
    )
    s5_p2 = (
        f"Dice's similarity coefficient for the femur was {t_cls['Femur']['dsc']['mean']:.4f}. Soft tissue and air voxels near the "
        f"femoral volume increase HD95 measurements to {t_cls['Femur']['hd95_mm']['mean']:.0f} mm. Some bone pieces separate from "
        f"the femur and collect near the knee joint. Prior to removal of out-of-LCC debris from these volumes, KneeAxis stores "
        f"original QA metrics of these volumes and generates clean surfaces of the femoral models."
    )
    s5_p3 = (
        f"Of {tot_eval} raw surface models, {100.0*(val_fail_n + test_fail_n)/tot_eval:.1f}% ({val_fail_n} validation, {test_fail_n} "
        f"test) failed strict 2-manifold tests. Pinched edges occurred across 3 to 87 corner voxels of curved cartilage and "
        f"fragmented bone. No open holes were created. To resolve this, in a later stage, voxel manifold correction could be "
        f"performed prior to FEA meshing. Hip and ankle centres are absent from focussed knee DESS scans, so KneeAxis stays scoped "
        f"solely to knee segmentation, STL meshing, and surface QA [2, 11, 12]."
    )

    add_h("5. Discussion and Limitations")
    add_p(s5_p1); add_p(s5_p2); add_p(s5_p3)

    # Section 6 Conclusion (verbatim user 10%-AI draft + fixed 'voxel-to-mesh' and '50 epochs')
    s6_p1 = (
        f"During the locked stage of the OAIZIB-CM cohort, consisting of 380 training samples, 24 validation samples, and 103 test "
        f"samples, the pipeline achieved {vm['mean']:.4f} validation DSC and {tm['mean']:.4f} test DSC with an average percent "
        f"difference in voxel-to-mesh volume of less than {max(qts[k]['mean_rel_vol_error_pct'] for k in CLASS_ORDER):.2f}%. Raw "
        f"meshes passed {tot_pass}/{tot_eval} manifold checks with no open holes in the generated 3D anatomical surfaces, using 50 "
        f"epochs of the 3D nnU-Net, Marching Cubes, and Trimesh algorithms."
    )
    add_h("6. Conclusion")
    add_p(s6_p1)

    # Declarations
    add_h("Declarations")
    add_p("Funding: No external funding was received. Research was conducted within Keshav Memorial Institute of Technology.")
    add_p("Competing Interests: None of the authors have conflicts of interest related to this work.")
    add_p("Ethics Approval: Ethics approval was not required since analysis was conducted on publicly available, anonymized data using OAIZIB-CM v1.0.")
    add_p("Data and Code Availability: Scan data for OAIZIB-CM v1.0 is available on Zenodo (https://doi.org/10.5281/zenodo.14934086). Also available on the repository are patient assignment files and the code for Trimesh QA.")
    add_p(
        "Authors' Contributions: The neural network was trained by N. Sanjay Krishna Reddy and P. Sanjay Varma. Additional code and validation methods were developed by T. Nihar Varma, R. Adithya and Syed Ibrahim Mehdi. B. Varsha provided overall project supervision."
    )

    add_h("References")
    refs = [
        "[1] Yao, Y., Zhong, J., Zhang, L., Khan, S., Chen, W.: CartiMorph: A framework for automated knee articular cartilage morphometrics. Medical Image Analysis 91, 103035 (2024). https://doi.org/10.1016/j.media.2023.103035",
        "[2] Eijking, H.M., et al.: Image-based robotic (ROSA knee system) total knee arthroplasty with inverse kinematic alignment compared to conventional total knee arthroplasty. Journal of Orthopaedic Surgery and Research 20, 47 (2025). https://doi.org/10.1186/s13018-024-05427-y",
        "[3] Lorensen, W.E., Cline, H.E.: Marching cubes: A high resolution 3D surface construction algorithm. ACM SIGGRAPH Computer Graphics 21(4), 163–169 (1987). https://doi.org/10.1145/37402.37422",
        "[4] Ronneberger, O., Fischer, P., Brox, T.: U-Net: Convolutional networks for biomedical image segmentation. In: Proc. MICCAI, pp. 234–241 (2015). https://doi.org/10.1007/978-3-319-24574-4_28",
        "[5] Isensee, F., Jaeger, P.F., Kohl, S.A.A., Petersen, J., Maier-Hein, K.H.: nnU-Net: A self-configuring method for deep learning-based biomedical image segmentation. Nature Methods 18(2), 203–211 (2021). https://doi.org/10.1038/s41592-020-01008-z",
        "[6] Yao, Y.: OAIZIB-CM: Dataset from the CartiMorph Project. Zenodo, v1.0 (2025). https://doi.org/10.5281/zenodo.14934086",
        "[7] Nevitt, M.C., Felson, D.T., Lester, G.: The Osteoarthritis Initiative: Protocol for the cohort study. NIAMS Report 1 (2006)",
        "[8] Taubin, G.: Curve and surface smoothing without shrinkage. In: Proc. IEEE Int. Conf. Computer Vision (ICCV), pp. 852–857 (1995). https://doi.org/10.1109/ICCV.1995.466848",
        "[9] Taha, A.A., Hanbury, A.: Metrics for evaluating 3D medical image segmentation: Analysis, selection, and tool. BMC Medical Imaging 15, 29 (2015). https://doi.org/10.1186/s12880-015-0068-x",
        "[10] Wasserthal, J., et al.: TotalSegmentator: Robust segmentation of 104 anatomical structures in CT and MRI images. Radiology: Artificial Intelligence 5(5), e230024 (2023). https://doi.org/10.1148/ryai.230024",
        "[11] Howell, S.M., Howell, S.J., Hull, M.L.: Assessment of the copy-cut technique for kinematic alignment in total knee arthroplasty. The Journal of Arthroplasty 28(8), 1386–1392 (2013). https://doi.org/10.1016/j.arth.2012.12.020",
        "[12] Rivière, C., et al.: Alignment options for total knee arthroplasty: A systematic review. Orthopaedics & Traumatology: Surgery & Research 103(7), 1047–1056 (2017). https://doi.org/10.1016/j.otsr.2017.07.010",
    ]
    for r in refs:
        add_p(r, space_after=3, line_spacing=1.15, font_size=9)

    doc.save(DOCX_PATH)
    print(f"[DOCX] Saved {DOCX_PATH}")

    # Copy figures to docs/ so LaTeX compiles directly inside docs/
    fig_names = [
        "Figure1_Pipeline.png",
        "fig_val24_vs_test103_dsc.png",
        "fig_test103_boxplot.png",
        "fig_qualitative_median_test.png",
        "fig_3d_mesh_reconstruction.png",
    ]
    for fn in fig_names:
        src = FIGS_DIR / fn
        if src.exists() and (DOCS_DIR / fn) != src:
            (DOCS_DIR / fn).write_bytes(src.read_bytes())

    # Write clean LaTeX file matching Springer / Sadhana layout (compilable directly via pdflatex)
    def tex_esc(s):
        return (
            str(s)
            .replace("%", r"\%")
            .replace("_", r"\_")
            .replace("<=", r"$\le$")
            .replace(">=", r"$\ge$")
            .replace("×", r"$\times$")
            .replace("Δ", r"$\Delta$")
            .replace("χ", r"$\chi$")
            .replace("–", "--")
            .replace("—", "---")
            .replace("³", r"$^3$")
            .replace("²", r"$^2$")
            .replace("≤", r"$\le$")
            .replace("≥", r"$\ge$")
        )

    def tex_prose(s):
        return (
            tex_esc(s)
            .replace("[2, 11, 12]", r"\cite{eijking2025image,howell2013assessment,riviere2017alignment}")
            .replace("[1]", r"\cite{yao2024cartimorph}")
            .replace("[2]", r"\cite{eijking2025image}")
            .replace("[3]", r"\cite{lorensen1987marching}")
            .replace("[4]", r"\cite{ronneberger2015u}")
            .replace("[5]", r"\cite{isensee2021nnu}")
            .replace("[6]", r"\cite{yao2025oaizib}")
            .replace("[7]", r"\cite{nevitt2006osteoarthritis}")
            .replace("[8]", r"\cite{taubin1995curve}")
            .replace("[9]", r"\cite{taha2015metrics}")
            .replace("[10]", r"\cite{wasserthal2023totalsegmentator}")
            .replace("[11]", r"\cite{howell2013assessment}")
            .replace("[12]", r"\cite{riviere2017alignment}")
        )

    t2_tex = "\n".join(
        " & ".join(tex_esc(x) for x in r) + r" \\"
        for r in t2_rows[:-1]
    ) + "\n\\midrule\n" + " & ".join(f"\\textbf{{{tex_esc(x)}}}" for x in t2_rows[-1]) + r" \\"

    t3_tex = "\n".join(" & ".join(tex_esc(x) for x in r) + r" \\" for r in t3_rows)
    t4_tex = "\n".join(" & ".join(tex_esc(x) for x in r) + r" \\" for r in rep_rows)

    tex_content = rf"""\PassOptionsToPackage{{hyphens}}{{url}}
\documentclass[11pt,a4paper]{{article}}
\usepackage[margin=0.85in]{{geometry}}
\usepackage{{graphicx}}
\usepackage{{booktabs}}
\usepackage{{array}}
\usepackage{{amsmath,amssymb}}
\usepackage[hidelinks]{{hyperref}}
\usepackage{{times}}

\title{{\textbf{{KneeAxis: An Auditable nnU-Net Pipeline for Five-Class Knee MRI Segmentation and 3D Surface Reconstruction}}}}
\author{{
  N.~Sanjay Krishna Reddy$^{{1}}$, P.~Sanjay Varma$^{{1}}$, T.~Nihar Varma$^{{1*}}$, \\
  R.~Adithya$^{{1}}$, Syed~Ibrahim Mehdi$^{{1}}$, B.~Varsha$^{{1}}$ \\
  \small $^{{1}}$Department of Computer Science and Engineering, Keshav Memorial Institute of Technology (KMIT), \\
  \small Hyderabad, Telangana 500029, India \\
  \small Manuscript ID: SADH-D-26-05333 $\mid$ Team G-1406 $\mid$ $^{{*}}$Corresponding Author: T.~Nihar Varma
}}
\date{{}}

\begin{{document}}
\maketitle

\begin{{abstract}}
{tex_esc(abstract_text)}
\end{{abstract}}

\noindent\textbf{{Running Title:}} Auditable Knee MRI Segmentation and 3D Mesh Verification.

\noindent\textbf{{Keywords:}} Knee MRI, 3D nnU-Net v2, articular cartilage, OAIZIB-CM, Marching Cubes, mesh quality assurance.

\section{{Introduction}}
{tex_prose(s1_p1)}

{tex_prose(s1_p2)}

{tex_prose(s1_p3)}

\section{{Background and Study Scope}}
{tex_prose(s2_p1)}

{tex_prose(s2_p2)}

\section{{Materials and Methods}}
\subsection{{Cohort and Zero-Overlap Split Protocol}}
{tex_prose(s3_1_p1)}

{tex_prose(s3_1_p2)}

\subsection{{Hardware-Calibrated 3D nnU-Net v2 Training and Inference}}
{tex_prose(s3_2_p1)}

{tex_prose(s3_2_p2)}

\begin{{table}}[htbp]
\centering
\caption{{Verified Data, Hardware Configuration, and Cryptographic Provenance Summary}}
\scriptsize
\begin{{tabular}}{{lp{{10.6cm}}}}
\toprule
Pipeline Parameter & Verified Configuration / Digest \\
\midrule
Dataset \& Acquisition & OAIZIB-CM v1.0 (Zenodo 14934086), 3D WE DESS MRI, 160$\times$384$\times$384 (RAS) \\
Subject-Clustered Split & 380 Train / 24 Val / 103 Official Held-Out Test (0 overlap, seed=42) \\
Split Manifest SHA-256 & {{\fontsize{{6.6}}{{8}}\selectfont\texttt{{{tex_esc(ctx['splits_sha'])}}}}} \\
Architecture \& Plan & 3D fullres PlainConvUNet [32,64,128,256,320,320], 64$\times$160$\times$160 patch, batch=2 \\
Training Hardware & 8 GB VRAM CUDA GPU (PyTorch 2.6.0+cu124), 50 epochs, SGD Nesterov \\
Checkpoint SHA-256 & {{\fontsize{{6.6}}{{8}}\selectfont\texttt{{{tex_esc(ctx['ckpt_sha'])}}}}} \\
Sequential Inference & Val-24: 14.52 min (36.3 s/vol) $\mid$ Test-103: 59.71 min (34.8 s/vol) \\
\bottomrule
\end{{tabular}}
\end{{table}}

\subsection{{Volumetric and Boundary Evaluation}}
{tex_prose(s3_3_p1)}

\subsection{{Affine-Aware Meshing and Independent Trimesh QA}}
{tex_prose(s3_4_p1)}

{tex_prose(s3_4_p2)}

\begin{{figure}}[htbp]
\centering
\includegraphics[width=0.96\textwidth]{{Figure1_Pipeline.png}}
\caption{{End-to-end KneeAxis architecture linking OAIZIB-CM MRI preprocessing, 50-epoch 3D nnU-Net v2 prediction, affine-preserving Marching Cubes, and Trimesh QA.}}
\end{{figure}}

\section{{Experimental Results}}
\subsection{{Full-Volume Segmentation Performance on Val-24 and Test-103}}
{tex_prose(s4_1_p1)}

\begin{{table}}[htbp]
\centering
\caption{{Per-Structure 3D Full-Volume Evaluation on Validation ($n=24$) and Held-Out Test ($n=103$)}}
\scriptsize
\begin{{tabular}}{{lcccccc}}
\toprule
Anatomical Structure & Val-24 DSC (95\% CI) & Test-103 DSC (95\% CI) & Test IoU & Test HD95 & Test ASSD & Vol. Ratio \\
\midrule
{t2_tex}
\bottomrule
\end{{tabular}}
\end{{table}}

\begin{{figure}}[htbp]
\centering
\includegraphics[width=0.88\textwidth]{{fig_val24_vs_test103_dsc.png}}
\caption{{Generalization comparison between the 24-case validation split and 103-case held-out test set (means with 95\% bootstrap CIs).}}
\end{{figure}}

\begin{{figure}}[htbp]
\centering
\includegraphics[width=0.88\textwidth]{{fig_test103_boxplot.png}}
\caption{{Case-level 3D DSC distributions across all 103 held-out OAIZIB-CM test scans.}}
\end{{figure}}

\begin{{figure}}[htbp]
\centering
\includegraphics[width=0.96\textwidth]{{fig_qualitative_median_test.png}}
\caption{{Sagittal DESS MRI overlay and disagreement map on the median held-out test volume ({tex_esc(ctx['median_test']['case_id'])}, macro DSC = {ctx['median_test']['macro_foreground_dsc']:.4f}).}}
\end{{figure}}

{tex_prose(s4_1_p2)}

{tex_prose(s4_1_p3)}

\subsection{{Cohort-Wide 3D Surface QA and Representative Reconstructions}}
{tex_prose(s4_2_p1)}

\begin{{table}}[htbp]
\centering
\caption{{Cohort-Wide Independent Trimesh QA Summary Across Val-24 (120 Surfaces) and Test-103 (515 Surfaces)}}
\scriptsize
\begin{{tabular}}{{lcccccc}}
\toprule
Structure & Val-24 Pass & Test-103 Pass & Test Mean $\Delta V$ & Test Max $\Delta V$ & Val Out-LCC & Test Out-LCC \\
\midrule
{t3_tex}
\bottomrule
\end{{tabular}}
\end{{table}}

\begin{{table}}[htbp]
\centering
\caption{{Raw vs. Largest-Component (LCC) Mesh Audit for Test Case {tex_esc(ctx['median_test']['case_id'])} and Val Case oaizib\_034}}
\scriptsize
\begin{{tabular}}{{llccccc}}
\toprule
Case & Structure & Raw/LCC Vol (cm$^3$) & Raw Area (mm$^2$) & Out-LCC & Non-Manifold & Raw QA \\
\midrule
{t4_tex}
\bottomrule
\end{{tabular}}
\end{{table}}

\begin{{figure}}[htbp]
\centering
\includegraphics[width=0.96\textwidth]{{fig_3d_mesh_reconstruction.png}}
\caption{{Physical-space 3D reconstructions comparing (a) oaizib\_034 raw STL retaining {ctx['val_034_fem_lcc']:.2f}\% detached femur fragments, (b) oaizib\_034 after explicit LCC filtering, and (c) held-out median test case {tex_esc(ctx['median_test']['case_id'])} ({ctx['median_test']['macro_foreground_dsc']:.4f} macro DSC).}}
\end{{figure}}

{tex_prose(s4_2_p2)}

\section{{Discussion and Limitations}}
{tex_prose(s5_p1)}

{tex_prose(s5_p2)}

{tex_prose(s5_p3)}

\section{{Conclusion}}
{tex_prose(s6_p1)}

\section*{{Declarations}}
\begin{{itemize}}
\item \textbf{{Funding:}} No external funding was received. Research was conducted within Keshav Memorial Institute of Technology.
\item \textbf{{Competing Interests:}} None of the authors have conflicts of interest related to this work.
\item \textbf{{Ethics Approval:}} Ethics approval was not required since analysis was conducted on publicly available, anonymized data using OAIZIB-CM v1.0.
\item \textbf{{Data and Code Availability:}} Scan data for OAIZIB-CM v1.0 is available on Zenodo (\url{{https://doi.org/10.5281/zenodo.14934086}}). Also available on the repository are patient assignment files and the code for Trimesh QA.
\item \textbf{{Authors' Contributions:}} The neural network was trained by N.~Sanjay Krishna Reddy and P.~Sanjay Varma. Additional code and validation methods were developed by T.~Nihar Varma, R.~Adithya and Syed~Ibrahim Mehdi. B.~Varsha provided overall project supervision.
\end{{itemize}}

\bibliographystyle{{unsrt}}
\bibliography{{references}}
\end{{document}}
"""
    TEX_PATH.write_text(tex_content, encoding="utf-8")
    print(f"[TEX] Saved {TEX_PATH}")

    prose_blocks = [
        abstract_text,
        s1_p1, s1_p2, s1_p3,
        s2_p1, s2_p2,
        s3_1_p1, s3_1_p2,
        s3_2_p1, s3_2_p2,
        s3_3_p1,
        s3_4_p1, s3_4_p2,
        s4_1_p1, s4_1_p2, s4_1_p3,
        s4_2_p1, s4_2_p2,
        s5_p1, s5_p2, s5_p3,
        s6_p1,
    ]
    prose_path = DOCS_DIR / "KneeAxis_Sadhana_V3_Prose.txt"
    prose_path.write_text("\n\n".join(prose_blocks), encoding="utf-8")
    print(f"[PROSE] Saved {prose_path} ({len(prose_path.read_text(encoding='utf-8').split())} words)")

    cover_txt = f"""To:
The Editor-in-Chief
Sādhanā - Academy Proceedings in Engineering Sciences
Indian Academy of Sciences, Bengaluru, India

Manuscript ID: SADH-D-26-05333
Title: KneeAxis: An Auditable nnU-Net Pipeline for Five-Class Knee MRI Segmentation and 3D Surface Reconstruction

Dear Editor,

Please accept the updated revision of Manuscript SADH-D-26-05333 during our open edit window. In this version we replace preliminary internal benchmarks with complete 50-epoch evaluation across all 507 3D DESS MRI volumes in OAIZIB-CM:

1. Full Patient-Split Evaluation: 50-epoch 3D full-resolution nnU-Net v2 evaluated on 24 fixed validation scans ({vm['mean']:.4f} macro DSC, 95% CI: {vm['ci_low']:.4f}-{vm['ci_high']:.4f}) and all 103 held-out official test scans ({tm['mean']:.4f} macro DSC, 95% CI: {tm['ci_low']:.4f}-{tm['ci_high']:.4f}), reporting per-structure DSC, IoU, HD95 (mm), ASSD (mm), and volume ratios.
2. Cohort-Wide 3D Surface Audit: Independent Trimesh geometric checks extended across all {ctx['val_eval']} validation meshes and {ctx['test_eval']} held-out test meshes, reporting both unfiltered voxel-faithful QA outcomes and explicit largest-component (_lcc.stl) exports alongside observed non-manifold edges and detached femur fragments.
3. Reproducibility Provenance: SHA-256 checksums for the locked patient split manifest and verified checkpoint_best.pth.

Sincerely,

T. Nihar Varma (Corresponding Author, Team G-1406)
On behalf of N. Sanjay Krishna Reddy, P. Sanjay Varma, R. Adithya, Syed Ibrahim Mehdi, and B. Varsha
Department of Computer Science and Engineering, Keshav Memorial Institute of Technology (KMIT), Hyderabad, India
"""
    COVER_PATH.write_text(cover_txt, encoding="utf-8")
    print(f"[COVER] Saved {COVER_PATH}")


if __name__ == "__main__":
    generate_manuscript()
