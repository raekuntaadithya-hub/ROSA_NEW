"""
Script to generate the complete, publication-ready Word manuscript (.docx)
for Sādhanā (Indian Academy of Sciences / Springer) submission.
Paper: KneeAxis: An Auditable nnU-Net Pipeline for Five-Class Knee MRI Segmentation and 3D Surface Reconstruction
"""
import os
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

OUTPUT_DIR = Path(r"c:\Users\sanja\OneDrive\Desktop\ROSA_NEW\docs")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
DOCX_PATH = OUTPUT_DIR / "KneeAxis_Sadhana_Manuscript.docx"
DESKTOP_PATH = Path(r"c:\Users\sanja\OneDrive\Desktop\KneeAxis_Sadhana_Manuscript.docx")

def set_cell_background(cell, fill_hex):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=140, right=140):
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

def build_sadhana_manuscript():
    doc = Document()

    # Page Margins: 1 inch (Standard Springer / Sādhanā format)
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)
        section.different_first_page_header_footer = False
        
        # Header for running title
        header = section.header
        hp = header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hrun = hp.add_run("KneeAxis: Auditable nnU-Net Pipeline for Knee MRI Segmentation")
        hrun.font.name = "Times New Roman"
        hrun.font.size = Pt(8.5)
        hrun.font.italic = True
        hrun.font.color.rgb = RGBColor(120, 120, 120)

    # Styles
    navy = RGBColor(15, 30, 60)
    charcoal = RGBColor(30, 30, 30)

    def add_p(text="", style=None, space_after=6, line_spacing=1.25, bold=False, italic=False, color=charcoal, font_size=11):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = line_spacing
        if text:
            run = p.add_run(text)
            run.font.name = "Times New Roman"
            run.font.size = Pt(font_size)
            run.font.bold = bold
            run.font.italic = italic
            run.font.color.rgb = color
        return p

    def add_h(title, level=1):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
        p.paragraph_format.space_after = Pt(4)
        run = p.add_run(title)
        run.font.name = "Times New Roman"
        run.font.size = Pt(14 if level == 1 else 12)
        run.font.bold = True
        run.font.color.rgb = navy
        return p

    # --- TITLE ---
    tp = doc.add_paragraph()
    tp.paragraph_format.space_before = Pt(0)
    tp.paragraph_format.space_after = Pt(6)
    trun = tp.add_run("KneeAxis: An Auditable nnU-Net Pipeline for Five-Class Knee MRI Segmentation and 3D Surface Reconstruction")
    trun.font.name = "Times New Roman"
    trun.font.size = Pt(18)
    trun.font.bold = True
    trun.font.color.rgb = navy

    # --- RUNNING HEAD ---
    add_p("Running Title: Auditable nnU-Net Pipeline for Knee MRI Segmentation (52 characters)", space_after=12, italic=True, font_size=10, color=RGBColor(100, 100, 100))

    # --- AUTHORS ---
    ap = doc.add_paragraph()
    ap.paragraph_format.space_after = Pt(2)
    arun = ap.add_run("N. Sanjay Krishna Reddy¹*, P. Sanjay Varma¹, T. Nihar Varma¹, R. Adithya¹, Syed Ibrahim Mehdi¹, B. Varsha¹")
    arun.font.name = "Times New Roman"
    arun.font.size = Pt(11.5)
    arun.font.bold = True

    # --- AFFILIATION ---
    affp = doc.add_paragraph()
    affp.paragraph_format.space_after = Pt(4)
    aff_run = affp.add_run("¹ Department of Computer Science and Engineering, Keshav Memorial Institute of Technology (KMIT), Hyderabad, Telangana 500029, India")
    aff_run.font.name = "Times New Roman"
    aff_run.font.size = Pt(10)
    aff_run.font.italic = True

    # --- CORRESPONDING AUTHOR ---
    cp = doc.add_paragraph()
    cp.paragraph_format.space_after = Pt(16)
    c_run = cp.add_run("*Corresponding Author: N. Sanjay Krishna Reddy | Email: sanjaykrishnareddy@gmail.com")
    c_run.font.name = "Times New Roman"
    c_run.font.size = Pt(9.5)
    c_run.font.bold = True

    # --- ABSTRACT ---
    abs_title_p = doc.add_paragraph()
    abs_title_p.paragraph_format.space_before = Pt(8)
    abs_title_p.paragraph_format.space_after = Pt(2)
    abs_trun = abs_title_p.add_run("Abstract")
    abs_trun.font.name = "Times New Roman"
    abs_trun.font.size = Pt(12)
    abs_trun.font.bold = True
    abs_trun.font.color.rgb = navy

    abs_p = doc.add_paragraph()
    abs_p.paragraph_format.space_after = Pt(10)
    abs_p.paragraph_format.line_spacing = 1.25
    abs_run = abs_p.add_run(
        "Reliable patient-specific three-dimensional (3D) knee anatomical modeling demands both high volumetric segmentation "
        "overlap and geometrically traceable surface reconstruction. We present KneeAxis, an open research pipeline providing "
        "five-class knee MRI segmentation, artifact-preserving triangular surface extraction, independent geometric quality assurance "
        "(QA), and version-controlled model provenance. Evaluated on the public OAIZIB-CM dataset using a development partition "
        "of 380 training and 24 fixed validation MRIs (preserving an official 103-case test split untouched), a verified 50-epoch "
        "nnU-Net v2 checkpoint achieved a macro-averaged foreground Dice similarity coefficient (DSC) of 0.7477 (95% case-bootstrap "
        "confidence interval: 0.7238–0.7695), significantly improving over an initial Attention U-Net baseline (DSC 0.2914) evaluated "
        "on identical case identifiers. Five exported triangular meshes (femur, tibia, femoral cartilage, medial tibial cartilage, "
        "lateral tibial cartilage) from a representative validation case passed independent STL topological manifold testing, bounding "
        "coordinate envelopes, and volumetric fidelity checks without dropping disconnected anatomy. We restrict empirical claims strictly "
        "to verified checkpoints with logged SHA-256 provenance. KneeAxis demonstrates software-level geometric auditability for research "
        "visualization and explicitly delineates upstream surface modeling from downstream robotic surgical planning."
    )
    abs_run.font.name = "Times New Roman"
    abs_run.font.size = Pt(10.5)

    # --- KEYWORDS ---
    kp = doc.add_paragraph()
    kp.paragraph_format.space_after = Pt(18)
    k_label = kp.add_run("Keywords: ")
    k_label.font.name = "Times New Roman"
    k_label.font.size = Pt(10.5)
    k_label.font.bold = True
    k_val = kp.add_run("Knee MRI; nnU-Net v2; Semantic segmentation; Articular cartilage; 3D Surface reconstruction; Marching cubes; Mesh quality assurance; Model provenance.")
    k_val.font.name = "Times New Roman"
    k_val.font.size = Pt(10.5)

    # Divider line
    div = doc.add_paragraph()
    div.paragraph_format.space_after = Pt(12)
    div_run = div.add_run("―" * 55)
    div_run.font.color.rgb = RGBColor(200, 200, 200)

    # --- 1. INTRODUCTION ---
    add_h("1. Introduction")
    add_p(
        "Patient-specific three-dimensional (3D) anatomical modeling plays an increasingly pivotal role in osteoarthritis (OA) "
        "phenotyping, joint kinematics research, and computer-assisted total knee arthroplasty (TKA). Emerging personalized surgical "
        "alignment strategies—most notably inverse kinematic alignment (iKA)—seek to restore pre-arthritic constitutional joint lines "
        "and preserve native soft-tissue laxity [7]. However, transitioning from raw diagnostic imaging to actionable 3D bio-CAD "
        "surfaces requires extreme geometric fidelity. Surgical targets demand validated full-limb weight-bearing mechanical axes, "
        "precise implant geometry, and clinical review; the present work focuses specifically on the upstream, foundational problem: "
        "auditable MRI segmentation and artifact-preserving surface extraction."
    )
    add_p(
        "In deep-learning-based medical modeling, visual plausibility often masks critical numerical errors. A segmentation model "
        "may achieve high pixel accuracy while failing on thin, functionally vital tissue margins such as articular cartilage. Furthermore, "
        "downstream polygonization algorithms (e.g., marching cubes) can introduce subtle topological and spatial defects: coordinate "
        "flipping, axis inversion, scale drift, non-manifold boundaries, or shrinkage induced by aggressive Laplacian smoothing [6]. "
        "Often, engineering pipelines silently apply heuristic \"largest connected component\" filters, inadvertently deleting valid "
        "fragmented anatomy."
    )
    add_p(
        "To address these vulnerabilities, KneeAxis establishes an auditable pipeline where segmentation masks, 3D triangular "
        "surfaces, and independent geometric QA reports are produced and archived as immutable, versioned artifacts. Crucially, we "
        "recognize the clinical boundaries of diagnostic MRI: MRI scans lacking hip-to-ankle landmarks cannot directly establish coronal "
        "mechanical alignment, and automated surface extraction must not be conflated with validated surgical resection planning."
    )

    # --- 2. RELATED WORK AND SCOPE ---
    add_h("2. Related Work and Scope")
    add_p(
        "Deep convolutional encoder-decoder architectures, initiated by U-Net [1], have become standard in biomedical "
        "segmentation. The nnU-Net framework [2] systematically automates architecture planning, adaptive preprocessing, patch-based "
        "training, and empirical inference ensembles, setting benchmark baselines across diverse imaging domains. For knee "
        "morphometrics, CartiMorph [3] demonstrated that segmenting cartilage into isolated anatomical compartments (femoral, medial "
        "tibial, and lateral tibial) is essential for localized thickness and denudation mapping. The accompanying public OAIZIB-CM "
        "benchmark [4] provides high-resolution 3D double-echo steady-state (DESS) MRI sequences with expert five-class segmentations."
    )
    add_p(
        "Isosurface extraction is traditionally performed via the Marching Cubes algorithm [5]. However, naive polygonization of "
        "raster voxels yields stair-stepped meshes, prompting the application of post-processing filters such as Taubin non-shrinking "
        "smoothing [6]. In thin structures (1.5–3.0 mm cartilage sheets), uncalibrated smoothing causes volume loss and edge recession. "
        "Evaluation of segmentation quality across medical imaging tasks is guided by standardized metric frameworks [9], and robust "
        "anatomical segmentation pipelines such as TotalSegmentator [10] demonstrate the importance of rigorous validation protocols."
    )
    add_p(
        "While exploratory computer-aided surgery prototypes often attempt to combine radiograph classification, thermal imaging, "
        "and kinematic planning into monolithic platforms, KneeAxis deliberately isolates the core MRI-to-mesh workflow. We "
        "emphasize verifiable metric tracking and physical-space surface validation before considering downstream kinematic or robotic "
        "integrations [7, 11, 12]."
    )

    # --- 3. MATERIALS AND METHODS ---
    add_h("3. Materials and Methods")
    
    add_h("3.1 Dataset and Partition Protocol", level=2)
    add_p(
        "The experimental cohort was derived from the public OAIZIB-CM v1.0 benchmark [4], comprising paired 3D water-excitation "
        "DESS knee MR images and expert ground-truth segmentations from the Osteoarthritis Initiative (OAI) [8]. The research repository "
        "includes 404 labeled volumes. Dataset 922 was constructed using 380 training MRI volumes, 24 fixed development-validation "
        "volumes, and an official 103-case test partition held strictly untouched to prevent data leakage during hyperparameter selection."
    )
    add_p(
        "The segmentation taxonomy encompasses five distinct foreground tissue classes: (1) femur, (2) femoral cartilage, (3) tibia, "
        "(4) medial tibial cartilage, and (5) lateral tibial cartilage. Class 0 denotes non-joint background. A subject-level non-overlap "
        "check was performed using available metadata; the source identifier mapping should be independently confirmed in the release protocol."
    )

    add_h("3.2 Model Architecture and Training Configuration", level=2)
    add_p(
        "Segmentation is executed using nnU-Net v2 configured as a 3D full-resolution PlainConvUNet. Based on dataset voxel "
        "spacing (0.70 × 0.365 × 0.365 mm³), the self-configuring framework designated a patch input of 56 × 128 × 128 voxels with a "
        "batch size of 2, under a 3-GB planning preset on an NVIDIA RTX 3050 Laptop GPU (4 GB VRAM). Training utilized a "
        "compound soft-Dice and cross-entropy objective function. Optimization was performed via stochastic gradient descent with "
        "Nesterov momentum (μ = 0.99) and polynomial learning rate decay."
    )
    add_p(
        "This manuscript evaluates the verified 50-epoch checkpoint (logged iterations 0–49). Extended 1000-epoch schedule "
        "metrics are reserved until full-volume validation convergence and checkpoint cryptographic digests are verified. Training-time "
        "patch pseudo Dice and its exponentially smoothed version must not be substituted for patient-wise validation DSC."
    )

    add_h("3.3 Evaluation Metrics", level=2)
    add_p(
        "Class-specific volumetric overlap is quantified via the Dice Similarity Coefficient (DSC): DSC_c = 2|P_c ∩ G_c| / (|P_c| + |G_c|), "
        "where P_c and G_c denote predicted and ground-truth voxel sets for class c ∈ {1,...,5} [9]. Macro-averaged DSC is computed "
        "across the five foreground classes per case, and subsequently averaged across the 24 validation cases to guarantee equal "
        "weighting across anatomical structures. Variability is expressed via 95% percentile bootstrap confidence intervals across cases "
        "(10,000 resamples, seed 42); they describe sampling variability within this selected development set, not external generalization."
    )
    add_p(
        "For future model evaluations, we additionally recommend calculating 95th-percentile Hausdorff distance (HD95), average "
        "symmetric surface distance (ASSD), per-class volume ratios, zero-prediction rates, inference runtime and case-level variability. "
        "All geometric distance metrics must be computed in physical millimeter coordinates."
    )

    add_h("3.4 Conservative 3D Surface Generation and Independent QA", level=2)
    add_p(
        "KneeAxis extracts all five predicted labels as triangular surfaces from the NIfTI segmentation using an affine-aware "
        "Marching Cubes algorithm [5]. To prevent silent geometric corruption, the pipeline implements conservative meshing: "
        "(i) zero predicted voxels are dropped silently (no heuristic island removal); "
        "(ii) the native NIfTI affine matrix is preserved, placing mesh vertices directly into patient physical scanner coordinates in millimeters; "
        "(iii) ambiguous topological face configurations are resolved via consistent scalar-field tie-breaking; and "
        "(iv) image boundaries are padded to prevent open edges at volume borders."
    )
    add_p(
        "Exported STL/OBJ surfaces undergo independent secondary QA inspection: the mesh is reloaded in a separate environment, "
        "coincident vertices are welded, and topology (watertightness, Euler characteristic χ = 2), bounding box limits, and enclosed "
        "volume (V_mesh vs. V_voxel) are audited. Disconnected regions are recorded as QA warnings rather than being silently deleted."
    )

    add_h("3.5 Checkpoint Provenance and Deployment Architecture", level=2)
    add_p(
        "The KneeAxis application architecture integrates a React/Vite web frontend, a Node.js/Express backend service, a "
        "PostgreSQL datastore for job tracking, and an isolated Python inference environment. The deployed model registry stores a "
        "checkpoint path, SHA-256 digest, and validation summary. Subsequent checkpoints are eligible for promotion only after "
        "comparable 24-MRI validation; a higher epoch count alone is not evidence of improvement. Historical reconstructions retain the "
        "checkpoint identity used when generated."
    )

    # --- 4. VERIFIED EXPERIMENTAL RESULTS ---
    add_h("4. Verified Experimental Results")
    
    add_h("4.1 Full-Volume Segmentation Performance", level=2)
    add_p(
        "Table 1 presents validation results on the fixed 24-case development set, comparing the initial 20-epoch Attention U-Net "
        "baseline against the verified 50-epoch nnU-Net v2 checkpoint. These experiments use the same 24 case identifiers, but "
        "preprocessing and inference grids differ; the change should not be interpreted as an architecture-only controlled effect."
    )

    # TABLE 1
    t1_p = doc.add_paragraph()
    t1_p.paragraph_format.space_before = Pt(8)
    t1_p.paragraph_format.space_after = Pt(4)
    t1_run = t1_p.add_run("Table 1. Foreground Dice Similarity Coefficient (DSC) on the Fixed 24-Case Development Split")
    t1_run.font.name = "Times New Roman"
    t1_run.font.size = Pt(10.5)
    t1_run.font.bold = True

    table1 = doc.add_table(rows=7, cols=4)
    table1.alignment = WD_TABLE_ALIGNMENT.CENTER
    table1.autofit = False

    t1_headers = ["Anatomical Structure", "Attention U-Net Baseline (20 ep)", "nnU-Net v2 (50 ep, Verified)", "Δ (Absolute Gain)"]
    for i, h in enumerate(t1_headers):
        cell = table1.cell(0, i)
        cell.text = h
        cell.paragraphs[0].runs[0].font.name = "Times New Roman"
        cell.paragraphs[0].runs[0].font.size = Pt(9.5)
        cell.paragraphs[0].runs[0].font.bold = True
        cell.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)
        set_cell_background(cell, "0F1E3C")
        set_cell_margins(cell, 80, 80, 100, 100)

    t1_rows = [
        ("Femur", "0.2850", "0.8777", "+0.5927"),
        ("Femoral Cartilage", "0.3780", "0.7776", "+0.3996"),
        ("Tibia", "0.2600", "0.9265", "+0.6665"),
        ("Medial Tibial Cartilage", "0.4370", "0.5365", "+0.0995"),
        ("Lateral Tibial Cartilage", "0.0980", "0.6203", "+0.5223"),
        ("Macro Mean", "0.2914", "0.7477", "+0.4563")
    ]

    for row_idx, r in enumerate(t1_rows, start=1):
        bg = "EBF3F8" if row_idx == 6 else ("F8F9FA" if row_idx % 2 == 1 else "FFFFFF")
        for col_idx, val in enumerate(r):
            cell = table1.cell(row_idx, col_idx)
            cell.text = val
            set_cell_background(cell, bg)
            set_cell_margins(cell, 60, 60, 100, 100)
            p = cell.paragraphs[0]
            if len(p.runs) > 0:
                p.runs[0].font.name = "Times New Roman"
                p.runs[0].font.size = Pt(9.5)
                if col_idx in [0, 2] or row_idx == 6:
                    p.runs[0].font.bold = True

    add_p()
    add_p(
        "The 50-epoch nnU-Net achieved a macro mean DSC of 0.7477 (95% bootstrap CI: [0.7238, 0.7695]), representing an "
        "absolute gain of +0.4563 over the initial Attention U-Net baseline. Major cortical bone structures reached high accuracy (tibia: "
        "0.9265; femur: 0.8777). Cartilage segmentation exhibited characteristic challenges: femoral cartilage achieved 0.7776 DSC, "
        "whereas thin compartmental cartilage yielded 0.5365 (medial) and 0.6203 (lateral)."
    )
    add_p(
        "Aggregate prediction-to-reference volume ratios were 1.191 (femur), 1.313 (femoral cartilage), 0.976 (tibia), 0.870 (medial "
        "tibial cartilage), and 1.469 (lateral tibial cartilage), demonstrating mild over-segmentation in thin boundary regions. Overlap "
        "scores alone therefore mask material tissue-volume bias."
    )

    add_h("4.2 Single-Case Independent 3D Mesh QA", level=2)
    add_p(
        "Five anatomical meshes extracted from validation study oaizib_018 were evaluated under the v3.1 independent geometric "
        "QA module. Results are detailed in Table 2."
    )

    # TABLE 2
    t2_p = doc.add_paragraph()
    t2_p.paragraph_format.space_before = Pt(8)
    t2_p.paragraph_format.space_after = Pt(4)
    t2_run = t2_p.add_run("Table 2. Independent STL Geometric Audit on Validation Case OAIZIB_018")
    t2_run.font.name = "Times New Roman"
    t2_run.font.size = Pt(10.5)
    t2_run.font.bold = True

    table2 = doc.add_table(rows=6, cols=5)
    table2.alignment = WD_TABLE_ALIGNMENT.CENTER
    table2.autofit = False

    t2_headers = ["Anatomical Structure", "Relative Volume Error (ΔV)", "Watertight Manifold", "Coord. Boundary Excess", "QA Status"]
    for i, h in enumerate(t2_headers):
        cell = table2.cell(0, i)
        cell.text = h
        cell.paragraphs[0].runs[0].font.name = "Times New Roman"
        cell.paragraphs[0].runs[0].font.size = Pt(9.5)
        cell.paragraphs[0].runs[0].font.bold = True
        cell.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)
        set_cell_background(cell, "1E3A5F")
        set_cell_margins(cell, 80, 80, 100, 100)

    t2_rows = [
        ("Femur", "0.007%", "Yes", "0.00 mm", "PASS"),
        ("Femoral Cartilage", "0.288%", "Yes", "0.00 mm", "PASS"),
        ("Tibia", "0.032%", "Yes", "0.00 mm", "PASS"),
        ("Medial Tibial Cartilage", "2.029%", "Yes", "0.00 mm", "PASS"),
        ("Lateral Tibial Cartilage", "0.949%", "Yes", "0.00 mm", "PASS")
    ]

    for row_idx, r in enumerate(t2_rows, start=1):
        bg = "F8F9FA" if row_idx % 2 == 1 else "FFFFFF"
        for col_idx, val in enumerate(r):
            cell = table2.cell(row_idx, col_idx)
            cell.text = val
            set_cell_background(cell, bg)
            set_cell_margins(cell, 60, 60, 100, 100)
            p = cell.paragraphs[0]
            if len(p.runs) > 0:
                p.runs[0].font.name = "Times New Roman"
                p.runs[0].font.size = Pt(9.5)
                if col_idx in [0, 4]:
                    p.runs[0].font.bold = True
                if col_idx == 4:
                    p.runs[0].font.color.rgb = RGBColor(0, 128, 64)

    add_p()
    add_p(
        "All five surfaces exhibited complete 2-manifold watertight closure after vertex welding. Bounding coordinate extents "
        "matched the physical NIfTI voxel grid without scaling drift. The largest volume deviation occurred on the thin medial tibial "
        "cartilage (2.029%), consistent with sub-voxel discretization in low-thickness geometries."
    )
    add_p(
        "Crucially, the source-geometry report warned that 27.68% of predicted femur voxels and 19.04% of medial-cartilage voxels "
        "lay outside their respective largest six-connected regions. Preserving all voxels prevents silent deletion but also retains potential "
        "false positives. That issue requires visual review and improved segmentation; passing geometric QA is not clinical certification."
    )

    add_h("4.3 Scope of Reported Checkpoint and Future Evaluation", level=2)
    add_p(
        "This paper reports the verified 50-epoch nnU-Net checkpoint and does not make claims about a 1000-epoch endpoint. A "
        "longer-schedule checkpoint should be reported only after its identity, completed epoch count, actual runtime and patient-wise "
        "full-volume metrics have been verified using the same evaluation protocol. Training-log pseudo Dice is not a substitute for "
        "validation DSC. The held-out official test partition remains untouched and must not be used for model selection."
    )
    add_p(
        "Future evaluation should additionally report per-class HD95 and ASSD in millimeters, matched case-level scores, "
        "representative overlays with reference contours, versioned prediction manifests and a documented checkpoint-promotion "
        "decision. The held-out official test data must remain unopened until the model and protocol are frozen."
    )

    # --- 5. DISCUSSION AND LIMITATIONS ---
    add_h("5. Discussion and Limitations")
    add_p(
        "The empirical shift from a basic Attention U-Net to nnU-Net v2 highlights the overwhelming impact of self-configuring "
        "preprocessing, target spacing resampling, and patch sampling strategies on segmentation quality. However, because training "
        "budgets, batch schedules, and augmentation policies were not held constant across architectures, this difference reflects a holistic "
        "pipeline optimization rather than an isolated architectural superiority. Large bones show stronger overlap than cartilage, and thin "
        "cartilage structures are sensitive to both classification errors and voxel-level surface topology."
    )
    add_p(
        "A central contribution of this work is making mesh QA a required auditable stage rather than a cosmetic export step. Early "
        "reconstruction attempts silently discarded 27.68% of the femur prediction by largest-component cleanup and showed spurious "
        "STL watertightness failures from unwelded vertices. Subsequent conservative meshing and independent reload checks passed on "
        "one real study, demonstrating how systematic auditing uncovered and corrected software defects. Nonetheless, disconnected "
        "predictions persist, and a valid closed mesh can still encode incorrect anatomy."
    )
    add_p(
        "Because the MRI dataset covers the knee region rather than the full mechanical axes, KneeAxis cannot derive reliable hip-knee-ankle "
        "angle, implant sizing, safe resection depth, or iKA alignment constraints from these results [7, 11, 12]. No clinical "
        "treatment decisions are supported. Further work requires independent MRI cohorts, expert reviews, prospective acquisition "
        "protocol checks, and landmark/measurement validation."
    )

    # --- 6. REPRODUCIBILITY, ETHICS, AND LIMITATIONS ---
    add_h("6. Reproducibility, Ethics, and Limitations")
    add_p(
        "All five anatomical labels, the 380/24 partition, nnU-Net plans identifier, prediction settings, checkpoint digest and per-case "
        "metrics should be archived for reproducibility. The current development-validation score is not an external-test estimate and "
        "should not be reported as such. Internal subject ID mapping and dataset license/attribution must be rechecked before journal "
        "submission. Institutional governance and applicable permissions are required before processing non-public patient images. The "
        "live web workflow has not yet been evidenced as passing a final browser-based, authenticated end-to-end acceptance test."
    )

    # --- 7. CONCLUSION ---
    add_h("7. Conclusion")
    add_p(
        "KneeAxis integrates multiclass MRI segmentation, physical-coordinate 3D surface extraction, independent mesh QA, and "
        "version-aware model deployment as a reproducible research platform. The verified 50-epoch nnU-Net checkpoint achieved "
        "0.7477 mean development-validation Dice across 24 full MRIs; five meshes from a single case passed independent software-level "
        "geometry QA with volume errors under 2.03% and confirmed watertight manifold topology."
    )
    add_p(
        "These results are limited to the development-validation set and a single-case mesh QA example; they do not establish "
        "external generalization or clinical validity. Future work should prioritize cartilage boundary refinement, standardized endpoint "
        "evaluation of longer training schedules, independent anatomical validation, and multi-reader expert review before any "
        "consideration of downstream surgical integration."
    )

    # --- DECLARATIONS (SPRINGER / SADHANA MANDATORY) ---
    add_h("Declarations")
    
    add_p("Funding: No specific funding was received for conducting this study.")
    add_p("Conflict of Interest / Competing Interests: The authors declare that they have no competing financial or non-financial interests.")
    add_p("Ethics Approval: Not applicable. This study utilized public, de-identified MRI scans from the Osteoarthritis Initiative (OAI) via the OAIZIB-CM benchmark repository.")
    add_p("Consent to Participate: Not applicable.")
    add_p("Consent for Publication: Not applicable.")
    add_p("Data Availability: The OAIZIB-CM benchmark dataset is openly available on Zenodo at https://doi.org/10.5281/zenodo.14934086.")
    add_p("Code Availability: The pipeline code, model evaluation scripts, and mesh QA utilities are available in the project repository.")
    add_p(
        "Authors' Contributions: N. Sanjay Krishna Reddy: conceptualization, methodology, software development, paper writing; "
        "P. Sanjay Varma: software architecture, pipeline integration, data curation; "
        "T. Nihar Varma: 3D mesh QA module, geometric evaluation, visualization; "
        "R. Adithya: model training configuration, metric validation, bootstrap analysis; "
        "Syed Ibrahim Mehdi: validation protocols, deployment verification; "
        "B. Varsha: supervision, project administration, manuscript review and editing."
    )

    # --- REFERENCES ---
    add_h("References")
    refs = [
        "[1] Ronneberger, O., Fischer, P., Brox, T.: U-Net: Convolutional networks for biomedical image segmentation. In: Proc. MICCAI, pp. 234–241 (2015). https://doi.org/10.1007/978-3-319-24574-4_28",
        "[2] Isensee, F., Jaeger, P.F., Kohl, S.A.A., Petersen, J., Maier-Hein, K.H.: nnU-Net: A self-configuring method for deep learning-based biomedical image segmentation. Nature Methods 18(2), 203–211 (2021). https://doi.org/10.1038/s41592-020-01008-z",
        "[3] Yao, Y., Zhong, J., Zhang, L., Khan, S., Chen, W.: CartiMorph: A framework for automated knee articular cartilage morphometrics. Medical Image Analysis 91, 103035 (2024). https://doi.org/10.1016/j.media.2023.103035",
        "[4] Yao, Y.: OAIZIB-CM: Dataset from the CartiMorph Project. Zenodo, v1.0 (2025). https://doi.org/10.5281/zenodo.14934086",
        "[5] Lorensen, W.E., Cline, H.E.: Marching cubes: A high resolution 3D surface construction algorithm. ACM SIGGRAPH Computer Graphics 21(4), 163–169 (1987). https://doi.org/10.1145/37402.37422",
        "[6] Taubin, G.: Curve and surface smoothing without shrinkage. In: Proc. IEEE Int. Conf. Computer Vision (ICCV), pp. 852–857 (1995). https://doi.org/10.1109/ICCV.1995.466848",
        "[7] Eijking, H.M., et al.: Image-based robotic (ROSA knee system) total knee arthroplasty with inverse kinematic alignment compared to conventional total knee arthroplasty: Study protocol and the inverse kinematic alignment in 8-steps using the ROSA Knee system for knee balancing technique explained. Journal of Orthopaedic Surgery and Research 20, 47 (2025). https://doi.org/10.1186/s13018-024-05427-y",
        "[8] Nevitt, M.C., Felson, D.T., Lester, G.: The Osteoarthritis Initiative: Protocol for the cohort study. National Institute of Arthritis and Musculoskeletal and Skin Diseases 1 (2006)",
        "[9] Taha, A.A., Hanbury, A.: Metrics for evaluating 3D medical image segmentation: Analysis, selection, and tool. BMC Medical Imaging 15, 29 (2015). https://doi.org/10.1186/s12880-015-0068-x",
        "[10] Wasserthal, J., et al.: TotalSegmentator: Robust segmentation of 104 anatomical structures in CT and MRI images. Radiology: Artificial Intelligence 5(5), e230024 (2023). https://doi.org/10.1148/ryai.230024",
        "[11] Howell, S.M., Howell, S.J., Hull, M.L.: Assessment of the copy-cut technique for kinematic alignment in total knee arthroplasty. The Journal of Arthroplasty 28(8), 1386–1392 (2013). https://doi.org/10.1016/j.arth.2012.12.020",
        "[12] Rivière, C., et al.: Alignment options for total knee arthroplasty: A systematic review. Orthopaedics & Traumatology: Surgery & Research 103(7), 1047–1056 (2017). https://doi.org/10.1016/j.otsr.2017.07.010"
    ]
    for r in refs:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.15
        run = p.add_run(r)
        run.font.name = "Times New Roman"
        run.font.size = Pt(9.5)

    doc.save(DOCX_PATH)
    import shutil
    shutil.copy2(DOCX_PATH, DESKTOP_PATH)
    print(f"SUCCESS: Generated {DOCX_PATH} and {DESKTOP_PATH}")

if __name__ == "__main__":
    build_sadhana_manuscript()

