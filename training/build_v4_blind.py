"""Build V4 blind manuscript (no leading author block, no References list, exact user wording)."""

from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

from build_humanized_sadhana import (
    CLASS_ORDER,
    DOCS_DIR,
    FIGS_DIR,
    build_prose_content,
    fmt,
    fmt_ci,
    load_verified_data,
    style_table,
)

DOCX_PATH = DOCS_DIR / "KneeAxis_Sadhana_V4_Blind.docx"
TEX_PATH = DOCS_DIR / "KneeAxis_Sadhana_V4_Blind.tex"
PROSE_PATH = DOCS_DIR / "KneeAxis_Sadhana_V4_Prose.txt"


def generate_v4_blind():
    master, qa_val, qa_test = load_verified_data()
    ctx = build_prose_content(master, qa_val, qa_test)

    vm = ctx["val_macro"]
    tm = ctx["test_macro"]
    t_cls = ctx["test103"]["per_class"]
    v_cls = ctx["val24"]["per_class"]
    qvs = ctx["qa_v_sum"]
    qts = ctx["qa_t_sum"]
    val_fail_n = len(ctx["val_fails"])
    test_fail_n = len(ctx["test_fails"])
    val_nm_min = min(x[3] for x in ctx["val_fails"])
    val_nm_max = max(x[3] for x in ctx["val_fails"])
    test_nm_min = min(x[3] for x in ctx["test_fails"])
    test_nm_max = max(x[3] for x in ctx["test_fails"])
    tot_eval = ctx["val_eval"] + ctx["test_eval"]
    tot_pass = ctx["val_pass"] + ctx["test_pass"]

    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)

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

    # Title + Running Title ONLY (no author names / affiliations at starting)
    title_text = "The goal of this study is to perform five-class knee segmentation and 3D surface reconstruction using an auditable nnU-Net pipeline called KneeAxis."
    tp = doc.add_paragraph()
    tp.paragraph_format.space_after = Pt(4)
    tr = tp.add_run(title_text)
    tr.font.name = "Times New Roman"
    tr.font.size = Pt(16.0)
    tr.font.bold = True
    tr.font.color.rgb = navy

    add_p("Running Title: Auditable Knee MRI Segmentation and 3D Mesh Verification", space_after=10, italic=True, font_size=10, color=RGBColor(95, 95, 95))

    abstract_text = (
        f"The main motivation is to generate 3D representations of knee structures for kinematic studies of the knee. "
        f"Overlapping voxel elements of the segmentation may not align with the actual edges of the cartilage surfaces and "
        f"spurious elements may be added. Therefore, we developed KneeAxis to generate STL files representing bone and cartilage "
        f"surfaces based on three dimensional five class knee MRI volumes. The pipeline was evaluated using 507 3D water-excited "
        f"DESS MRI volumes of the knee, available in the public OAIZIB-CM dataset. The cohort was split into 380, 24, and 103 "
        f"volumes, for the training, validation, and test set, respectively. No volumes from the same subject were included in the "
        f"different sets. We modified a 3D nnU-Net model to take as input 64 × 160 × 160 voxel volumes, to fit on an 8 GB graphics "
        f"card. The model was trained to predict femur, tibia, femoral cartilage, medial tibial cartilage, and lateral tibial "
        f"cartilage. Macro foreground DSC value on the validation set was {vm['mean']:.4f} (95% CI {vm['ci_low']:.4f}–{vm['ci_high']:.4f}), "
        f"and test DSC was {tm['mean']:.4f} (95% CI {tm['ci_low']:.4f}–{tm['ci_high']:.4f}). Mean DSC values for femoral cartilage, "
        f"tibia, and femur were {t_cls['Femoral Cartilage']['dsc']['mean']:.4f} (ASSD {t_cls['Femoral Cartilage']['assd_mm']['mean']:.2f} mm, "
        f"HD95 {t_cls['Femoral Cartilage']['hd95_mm']['mean']:.2f} mm), {t_cls['Tibia']['dsc']['mean']:.4f}, and "
        f"{t_cls['Femur']['dsc']['mean']:.4f}, respectively. Out of the {ctx['val_eval']} and {ctx['test_eval']} meshes generated, "
        f"respectively, for the validation and test sets, mean volume error was below 0.65%, and none of the meshes contained open "
        f"boundaries. Of these, {ctx['val_pass']} and {ctx['test_pass']} respectively passed the manifold test. Other regions of the "
        f"femur that are not part of the main body averaged {qvs['Femur']['mean_outside_lcc_pct']:.2f}% and "
        f"{qts['Femur']['mean_outside_lcc_pct']:.2f}% in the validation and test sets, respectively. To enable validation, we archive "
        f"the _lcc.stl files, raw QA reports, and SHA-256 hashes of the split and model files in our repository."
    )
    add_h("Abstract", level=2)
    add_p(abstract_text)

    kp = doc.add_paragraph()
    kp.paragraph_format.space_after = Pt(12)
    kl = kp.add_run("Keywords: ")
    kl.font.name = "Times New Roman"; kl.font.size = Pt(10); kl.font.bold = True
    kv = kp.add_run("Knee MRI, 3D nnU-Net v2, articular cartilage, OAIZIB-CM, Marching Cubes, mesh quality assurance.")
    kv.font.name = "Times New Roman"; kv.font.size = Pt(10)

    s1_p1 = (
        "Segmentation of cartilage in knee MRI scans is used to measure cartilage thickness [1] and determine the distribution of "
        "stress on the knee [2]. Accurate segmentation of femur and tibia bones in MRI scans is adequate to create STLs using the "
        "Marching Cubes algorithm [3]. Currently the surface quality of the STLs is often left unchecked."
    )
    s1_p2 = (
        "While reviewing our cohort OAIZIB-CM, we identified some extra bone voxels in muscle and air away from the joints. Even "
        "though they have very little effect on the Dice score, the HD95 score increases to 38.88 mm. There are other artifacts in "
        "the 3D reconstructions as well, namely some extra, isolated bone fragments. In cartilage 1.5–3.0 mm thick, some voxels on "
        "the corner of the cartilage form non-manifold edges on the mesh."
    )
    s1_p3 = (
        "Previous versions of the system required code base refactoring. Earlier versions of the 2D U-Net used synthetic pixel data "
        "overlaid on the mask to create training data. DSC values of over 0.98 on synthetic cross sections were achieved by models "
        "trained in this manner, but they did not perform well on actual DESS scans and were therefore excluded from this analysis. "
        "Water excitation DESS scans are processed cleanly for each patient, and the split JSON files, summary hashes of the model "
        "weights, unfiltered STL audit files, and _lcc.stl meshes are stored individually."
    )

    add_h("1. Introduction")
    add_p(s1_p1); add_p(s1_p2); add_p(s1_p3)

    s2_p1 = (
        "U-Net is most commonly used to segment musculoskeletal MRI scans [4]. The enhanced version nnU-Net v2 includes additional "
        "features compared to the original version [5]. These include deep supervision and z-score normalization, automatic selection "
        "of patch size and resampling interval, and other minor features. Yao et al. use nnU-Net v2 with OAIZIB-CM [1, 6] to segment "
        "the femur, tibia, and three cartilage compartments in the knee joint of 507 participants in the Osteoarthritis Initiative "
        "(OAI) study [7]."
    )
    s2_p2 = (
        "The Marching Cubes algorithm [3] can be used to generate a surface mesh composed of triangles based on voxel values. To "
        "remove some of the stepping artifacts in the mesh, Taubin's filter [8] can be used, however this can also reduce the "
        "thickness of the cartilage. Taha and Hanbury assessed boundary outliers using HD95 and ASSD with overlap metrics [9]. "
        "Evaluation of an entire cohort can also be performed using TotalSegmentator [10]. In single knee scans of the DESS MRI, "
        "landmarks of the hip and ankle joint are absent, therefore segmenting the knee joint is insufficient to determine the "
        "mechanical axis [2, 11, 12]. KneeAxis was designed to segment the knee joint and assess the surface geometry of the "
        "resulting STL models."
    )
    add_h("2. Background and Study Scope")
    add_p(s2_p1); add_p(s2_p2)

    s3_1_p1 = (
        "We employed the first version of the OAIZIB-CM dataset [6] which consists of 507 sagittal 3D DESS MRI volumes of the OAI [7]. "
        "Each volume is of dimension 160 × 384 × 384 voxels (voxel size 0.70 × 0.3646 × 0.3646 mm³). There is no repetition of "
        "subjects in the 404 volumes of the training and validation development set compared to the 103 volumes of the held-out test set."
    )
    s3_1_p2 = (
        "The 404 development volumes were split into 380 training and 24 validation volumes using a fixed seed of 42, keeping all 103 "
        "official test volumes aside for final evaluation. For each of these volumes, six classes are defined: background (0), femur "
        "(1), femoral cartilage (2), tibia (3), medial tibial cartilage (4), and lateral tibial cartilage (5)."
    )
    s3_2_p1 = (
        "A 3D full-resolution nnU-Net v2 network (six-stage PlainConvUNet with widths [32, 64, 128, 256, 320, 320], InstanceNorm3d, "
        "LeakyReLU, and deep supervision) was trained on an 8 GB VRAM CUDA-capable workstation GPU (PyTorch 2.6.0+cu124). Initially, "
        "the auto-generated plan selected a patch of size 80 × 192 × 160 with batch size of 2. PyTorch reserved 8.55 GB of VRAM of "
        "the workstation GPU, of which 5.79 GB was peak allocated during Epoch 0, and thereafter exited with out-of-memory errors once "
        "data workers ran. This was resolved by reducing the patch size to 64 × 160 × 160 with batch size of 2, lowering peak "
        "allocated VRAM to 4.00 GB (5.95 GB reserved) so two workers could perform augmentation on a 16 GB host memory workstation."
    )
    s3_2_p2 = (
        "During optimization, 50 epochs were used with 250 batches per epoch, amounting to approximately 160–175 seconds per epoch. "
        "Nesterov SGD, with a start learning rate of 0.01 and momentum of 0.99 with a polynomial schedule, was used in conjunction "
        "with Dice and cross entropy losses to perform segmentation on z-score normalized MRIs. Dense softmax probability archives "
        "written during multi-process validation exhausted host RAM, and therefore final evaluation was performed sequentially on 24 "
        "validation scans (duration 36.3 seconds per scan) and 103 test scans (duration 34.8 seconds per scan) using "
        "checkpoint_best.pth with a sliding tile step size of 0.5, Gaussian weighting, and mirror TTA."
    )
    s3_3_p1 = (
        "We scored predictions at native resolution with 3D DSC, Jaccard IoU, volume ratio, HD95 (mm), and ASSD (mm) using voxel "
        "spacing and cKDTree queries [9]. To assess uncertainty in the cohort, we generated 10,000 bootstrap samples to compute 95% "
        "confidence intervals (seed 42)."
    )
    s3_4_p1 = (
        "To mesh multi-label volumes, each class was extracted separately and meshed using scikit-image Marching Cubes [3]. To "
        "create closed shells, each class was padded with one zero voxel on each side. The vertices of the mesh were shifted back "
        "and then transformed using the 4 × 4 affine transformation matrix found in each NIfTI header to represent spatial coordinates "
        "in millimeters, reversing the triangle winding if the determinant of the affine transformation was negative."
    )
    s3_4_p2 = (
        "Finally, all the binary STL files were merged using Trimesh's merge_vertices() to remove duplicate vertices. Each mesh was "
        "checked for strict 2-manifoldness (absence of boundary loops and non-manifold edges), Euler characteristic, physical bounding "
        "box (deviation from voxel box less than or equal to 0.50 mm) and relative volume error (ΔV) between voxel representation and "
        "mesh representation. The primary checks retain all predicted foreground voxels without pruning, and the percentage of voxels "
        "outside the 6-connected largest component (outside-LCC %) is reported. Main-component meshes are exported separately with "
        "the file suffix _lcc.stl alongside the raw STL models to enable visual inspection (Figure 1)."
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

    s4_1_p1 = (
        f"Training patch EMA pseudo-Dice increased from 0.2574 at Epoch 0 to 0.8533 at Epoch 49 (val_loss = -0.7168). In full 3D "
        f"testing (Table 2), the best checkpoint of the model, when evaluated on the 24 validation scans, achieved a macro DSC of "
        f"{vm['mean']:.4f} (95% CI: {vm['ci_low']:.4f}–{vm['ci_high']:.4f}, std: {vm['std']:.4f}) and when evaluated on the 103 test "
        f"scans reached {tm['mean']:.4f} (95% CI: {tm['ci_low']:.4f}–{tm['ci_high']:.4f}, std: {tm['std']:.4f}), decreasing by "
        f"{vm['mean'] - tm['mean']:.4f}."
    )
    s4_1_p2 = (
        f"Results for each class in the Test-103 subset are shown in Figures 2 and 3. Average DSC values for tibia, femur, and "
        f"femoral cartilage, respectively, were {t_cls['Tibia']['dsc']['mean']:.4f}, {t_cls['Femur']['dsc']['mean']:.4f}, and "
        f"{t_cls['Femoral Cartilage']['dsc']['mean']:.4f} (with femoral cartilage HD95 of "
        f"{t_cls['Femoral Cartilage']['hd95_mm']['mean']:.2f} mm and ASSD of {t_cls['Femoral Cartilage']['assd_mm']['mean']:.2f} mm). "
        f"Medial and lateral tibial cartilage had DSC values of {t_cls['Medial Tibial Cartilage']['dsc']['mean']:.4f} and "
        f"{t_cls['Lateral Tibial Cartilage']['dsc']['mean']:.4f} respectively, with average volumes of "
        f"{t_cls['Medial Tibial Cartilage']['volume_ratio']['mean']:.3f} and {t_cls['Lateral Tibial Cartilage']['volume_ratio']['mean']:.3f} "
        f"times the reference volumes. Inter-case macro DSC values ranged from {ctx['worst_test']['macro_foreground_dsc']:.4f} "
        f"({ctx['worst_test']['case_id']}) to {ctx['best_test']['macro_foreground_dsc']:.4f} ({ctx['best_test']['case_id']}) with a "
        f"median value of {ctx['median_test']['macro_foreground_dsc']:.4f} achieved by {ctx['median_test']['case_id']}, as shown in Figure 4."
    )
    s4_1_p3 = (
        f"The average raw HD95 for femur was {t_cls['Femur']['hd95_mm']['mean']:.2f} mm, while that for Val-24 was "
        f"{v_cls['Femur']['hd95_mm']['mean']:.2f} mm. The elevated average HD95 of the femur was largely due to disconnected bone "
        f"fragments occurring away from the femur shaft."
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
    t2_rows.append(("Macro Foreground Mean", fmt_ci(vm, 4), fmt_ci(tm, 4), "—", "—", "—", "—"))
    style_table(
        t2,
        ["Anatomical Structure", "Val-24 DSC (95% CI)", "Test-103 DSC (95% CI)", "Test IoU", "Test HD95 (mm)", "Test ASSD (mm)", "Test Vol. Ratio"],
        t2_rows,
        highlight_last=True,
        col_widths=[1.4, 1.35, 1.35, 0.58, 0.62, 0.62, 0.58],
    )
    add_p()

    add_fig(FIGS_DIR / "fig_val24_vs_test103_dsc.png", 5.8, "Figure 2. Generalization comparison between the 24-case patient-split validation set and the 103-case held-out OAIZIB-CM test set (bars show means with 95% bootstrap CIs).")
    add_fig(FIGS_DIR / "fig_test103_boxplot.png", 5.8, "Figure 3. Case-level 3D DSC distributions across all 103 held-out OAIZIB-CM test scans.")
    add_fig(FIGS_DIR / "fig_qualitative_median_test.png", 6.2, f"Figure 4. Sagittal DESS MRI overlay and voxel disagreement map on the median held-out test volume ({ctx['median_test']['case_id']}, macro DSC = {ctx['median_test']['macro_foreground_dsc']:.4f}).")
    add_p(s4_1_p2); add_p(s4_1_p3)

    s4_2_p1 = (
        f"All {ctx['val_eval']} validation and {ctx['test_eval']} test STL surfaces were evaluated using the Trimesh library (Table 3). "
        f"Maximum bounding difference between any STL mesh and its MRI voxel header box stayed within {ctx['max_excess_mm']:.2f} mm "
        f"(within the 0.50 mm tolerance limit), with zero open holes in the meshes. Average voxel-to-mesh volume error ΔV was "
        f"{qts['Femur']['mean_rel_vol_error_pct']:.4f}% for femur, {qts['Tibia']['mean_rel_vol_error_pct']:.4f}% for tibia, and at "
        f"most {max(qts['Medial Tibial Cartilage']['mean_rel_vol_error_pct'], qts['Lateral Tibial Cartilage']['mean_rel_vol_error_pct']):.2f}% "
        f"for tibial cartilage."
    )
    s4_2_p2 = (
        f"To perform topology auditing, a 2-manifold check was conducted on {ctx['val_eval']} validation surfaces and {ctx['test_eval']} "
        f"test surfaces. Of the {ctx['val_eval']} validation surfaces, {ctx['val_pass']} passed the check. Of the {ctx['test_eval']} test "
        f"surfaces, {ctx['test_pass']} passed the check. Of the {val_fail_n} validation failures, there were {val_nm_min}–{val_nm_max} "
        f"non-manifold edges. Of the {test_fail_n} test failures, there were {test_nm_min}–{test_nm_max} non-manifold edges. All "
        f"failures had zero holes. On average, {qvs['Femur']['mean_outside_lcc_pct']:.2f}% of the femur volume fell outside the "
        f"largest connected component of the validation cases, with the maximum being {ctx['max_val_lcc_pct']:.2f}% in case "
        f"{ctx['max_val_lcc_case']}. For test cases, on average {qts['Femur']['mean_outside_lcc_pct']:.2f}% of femur voxels fell "
        f"outside the largest connected component. Of the 5 manifold checks conducted on case {ctx['median_test']['case_id']}, all "
        f"passed. Explicit filtering of case oaizib_034 removed {ctx['val_034_fem_lcc']:.2f}% of the stray femur debris (Table 4, Figure 5)."
    )

    add_h("4.2 Cohort-Wide 3D Surface QA and Representative Reconstructions", level=2)
    add_p(s4_2_p1)

    add_p("Table 3. Cohort-Wide Independent Trimesh QA Summary Across Val-24 (120 Surfaces) and Held-Out Test-103 (515 Surfaces)", space_after=3, bold=True, font_size=10)
    t3 = doc.add_table(rows=6, cols=7)
    t3_rows = [
        (
            cname,
            f"{qvs[cname]['passed']}/{qvs[cname]['evaluated']} ({qvs[cname]['pass_rate_pct']:.1f}%)",
            f"{qts[cname]['passed']}/{qts[cname]['evaluated']} ({qts[cname]['pass_rate_pct']:.1f}%)",
            f"{qts[cname]['mean_rel_vol_error_pct']:.4f}%",
            f"{qts[cname]['max_rel_vol_error_pct']:.4f}%",
            f"{qvs[cname]['mean_outside_lcc_pct']:.2f}%",
            f"{qts[cname]['mean_outside_lcc_pct']:.2f}%",
        )
        for cname in CLASS_ORDER
    ]
    style_table(t3, ["Structure", "Val-24 Pass Rate", "Test-103 Pass Rate", "Test Mean ΔV", "Test Max ΔV", "Val Out-LCC", "Test Out-LCC"], t3_rows, col_widths=[1.35, 1.0, 1.05, 0.78, 0.78, 0.72, 0.72])
    add_p()

    add_p(f"Table 4. Raw vs. Largest-Component (LCC) Mesh Audit for Test Case {ctx['median_test']['case_id']} and Val Case oaizib_034", space_after=3, bold=True, font_size=10)
    rep_rows = []
    for cid, tag, qmap in [(ctx["median_test"]["case_id"], "Test Med.", ctx["test_qa_map"]), ("oaizib_034", "Val", ctx["val_qa_map"])]:
        for cname in CLASS_ORDER:
            s = qmap[cid]["structures"][cname]
            lcc_vol = s["lcc_export"]["mesh_volume_mm3"] / 1000.0 if s.get("lcc_export") else s["mesh_volume_mm3"] / 1000.0
            rep_rows.append((f"{cid} ({tag})", cname, f"{s['mesh_volume_mm3']/1000.0:.2f} / {lcc_vol:.2f}", f"{s['surface_area_mm2']:.1f}", f"{s['outside_lcc_voxel_pct']:.2f}%", f"{s['non_manifold_edges']}", s["qa_status"]))
    t4 = doc.add_table(rows=11, cols=7)
    style_table(t4, ["Case", "Structure", "Raw / LCC Vol (cm³)", "Raw Area (mm²)", "Out-LCC %", "Non-Manifold Edges", "Raw QA"], rep_rows, col_widths=[1.15, 1.25, 1.1, 0.85, 0.68, 0.75, 0.62])
    add_p()

    add_fig(FIGS_DIR / "fig_3d_mesh_reconstruction.png", 6.3, f"Figure 5. Physical-space 3D reconstructions comparing (a) oaizib_034 raw STL retaining {ctx['val_034_fem_lcc']:.2f}% detached femur fragments, (b) oaizib_034 after explicit LCC filtering, and (c) held-out median test case {ctx['median_test']['case_id']} ({ctx['median_test']['macro_foreground_dsc']:.4f} macro DSC).")
    add_p(s4_2_p2)

    s5_p1 = (
        f"To train the full-resolution model on the GPU (with 8 GB of VRAM), we reduced the patch size of 3D nnU-Net to "
        f"64 × 160 × 160. Generalizability on the held-out set reached {tm['mean']:.4f} macro DSC and ASSD of femoral cartilage "
        f"reached {t_cls['Femoral Cartilage']['assd_mm']['mean']:.2f} mm over 50 epochs of training. The 24-volume validation set "
        f"achieved accuracy comparable to the held-out set of Test-103 within {vm['mean'] - tm['mean']:.4f} DSC."
    )
    s5_p2 = (
        f"Voxels representing soft tissue and air outside the bone surface inflate femoral HD95 values toward "
        f"{t_cls['Femur']['hd95_mm']['mean']:.0f} mm, despite a femur DSC of {t_cls['Femur']['dsc']['mean']:.4f}. Before removing "
        f"non-LCC femur debris to write _lcc.stl files, the original QA values are stored by KneeAxis."
    )
    s5_p3 = (
        f"Of the {tot_eval} surface models, {100.0*(val_fail_n + test_fail_n)/tot_eval:.1f}% ({val_fail_n} in the validation set and "
        f"{test_fail_n} in the test set) had non-manifold edges at corner voxels of the 3D cartilage and fragmented bone regions. "
        f"No open hole defects were present in those surface models. Prior to FEA meshing, voxel manifold correction should be "
        f"implemented to eliminate non-manifold edges. Since the centers of the hip and ankle are not contained in the DESS scans of "
        f"the knee, KneeAxis has focus on segmentation and quality assurance of the STL model of the knee surface [2, 11, 12]."
    )

    add_h("5. Discussion and Limitations")
    add_p(s5_p1); add_p(s5_p2); add_p(s5_p3)

    s6_p1 = (
        f"Evaluated on the sealed OAIZIB-CM dataset (380 train, 24 validation, 103 test), validation and test macro DSC reached "
        f"{vm['mean']:.4f} and {tm['mean']:.4f}, and the average volume of changes stayed less than or equal to "
        f"{max(qts[k]['mean_rel_vol_error_pct'] for k in CLASS_ORDER):.2f}% with zero open void areas in the mesh models. Based on "
        f"the 3D model generation process used in this study (50-epoch 3D nnU-Net v2, Marching Cubes, Trimesh QA and SHA-256 hash "
        f"validation), {tot_pass} of the {tot_eval} models had valid 2-manifolds."
    )
    add_h("6. Conclusion")
    add_p(s6_p1)

    add_h("Declarations")
    add_p("Funding: No external funding was received.")
    add_p("Competing Interests: None of the authors have conflicts of interest related to this work.")
    add_p("Ethics Approval: Ethics approval was not required since analysis was conducted on publicly available, anonymized data using OAIZIB-CM v1.0.")
    add_p("Data and Code Availability: Scan data for OAIZIB-CM v1.0 is available on Zenodo (https://doi.org/10.5281/zenodo.14934086). Also available on the repository are patient assignment files and the code for Trimesh QA.")

    # Save DOCX (NO author names at top, NO References section)
    doc.save(DOCX_PATH)
    print(f"[DOCX] Saved {DOCX_PATH}")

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

    t2_tex = "\n".join(" & ".join(tex_esc(x) for x in r) + r" \\" for r in t2_rows[:-1]) + "\n\\midrule\n" + " & ".join(f"\\textbf{{{tex_esc(x)}}}" for x in t2_rows[-1]) + r" \\"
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

\begin{{document}}
\begin{{center}}
\Large\textbf{{{tex_esc(title_text)}}}
\end{{center}}
\vspace{{0.3em}}
\noindent\textit{{Running Title: Auditable Knee MRI Segmentation and 3D Mesh Verification}}

\begin{{abstract}}
{tex_esc(abstract_text)}
\end{{abstract}}

\noindent\textbf{{Keywords:}} Knee MRI, 3D nnU-Net v2, articular cartilage, OAIZIB-CM, Marching Cubes, mesh quality assurance.

\section{{Introduction}}
{tex_esc(s1_p1)}

{tex_esc(s1_p2)}

{tex_esc(s1_p3)}

\section{{Background and Study Scope}}
{tex_esc(s2_p1)}

{tex_esc(s2_p2)}

\section{{Materials and Methods}}
\subsection{{Cohort and Zero-Overlap Split Protocol}}
{tex_esc(s3_1_p1)}

{tex_esc(s3_1_p2)}

\subsection{{Hardware-Calibrated 3D nnU-Net v2 Training and Inference}}
{tex_esc(s3_2_p1)}

{tex_esc(s3_2_p2)}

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
{tex_esc(s3_3_p1)}

\subsection{{Affine-Aware Meshing and Independent Trimesh QA}}
{tex_esc(s3_4_p1)}

{tex_esc(s3_4_p2)}

\begin{{figure}}[htbp]
\centering
\includegraphics[width=0.96\textwidth]{{Figure1_Pipeline.png}}
\caption{{End-to-end KneeAxis architecture linking OAIZIB-CM MRI preprocessing, 50-epoch 3D nnU-Net v2 prediction, affine-preserving Marching Cubes, and Trimesh QA.}}
\end{{figure}}

\section{{Experimental Results}}
\subsection{{Full-Volume Segmentation Performance on Val-24 and Test-103}}
{tex_esc(s4_1_p1)}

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

{tex_esc(s4_1_p2)}

{tex_esc(s4_1_p3)}

\subsection{{Cohort-Wide 3D Surface QA and Representative Reconstructions}}
{tex_esc(s4_2_p1)}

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

{tex_esc(s4_2_p2)}

\section{{Discussion and Limitations}}
{tex_esc(s5_p1)}

{tex_esc(s5_p2)}

{tex_esc(s5_p3)}

\section{{Conclusion}}
{tex_esc(s6_p1)}

\section*{{Declarations}}
\begin{{itemize}}
\item \textbf{{Funding:}} No external funding was received.
\item \textbf{{Competing Interests:}} None of the authors have conflicts of interest related to this work.
\item \textbf{{Ethics Approval:}} Ethics approval was not required since analysis was conducted on publicly available, anonymized data using OAIZIB-CM v1.0.
\item \textbf{{Data and Code Availability:}} Scan data for OAIZIB-CM v1.0 is available on Zenodo (\url{{https://doi.org/10.5281/zenodo.14934086}}). Also available on the repository are patient assignment files and the code for Trimesh QA.
\end{{itemize}}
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
    PROSE_PATH.write_text("\n\n".join(prose_blocks), encoding="utf-8")
    print(f"[PROSE] Saved {PROSE_PATH} ({len(PROSE_PATH.read_text(encoding='utf-8').split())} words)")


if __name__ == "__main__":
    generate_v4_blind()
