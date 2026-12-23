#!/usr/bin/env python3
"""
Generate the revised IEEE-formatted KneeAxis research paper as DOCX.
"""

import os
from docx import Document
from docx.shared import Pt, Inches, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml

OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "KneeAxis_IEEE_Research_Paper.docx")
DESKTOP_COPY = os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop", "KneeAxis_IEEE_Research_Paper.docx")


def set_cell_shading(cell, color_hex):
    """Set background shading on a table cell."""
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{color_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_borders(cell, top=None, bottom=None, left=None, right=None):
    """Set borders on individual cell edges."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = parse_xml(f'<w:tcBorders {nsdecls("w")}></w:tcBorders>')
    for edge, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        if val:
            border = parse_xml(
                f'<w:{edge} {nsdecls("w")} w:val="{val["val"]}" w:sz="{val["sz"]}" w:space="0" w:color="{val["color"]}"/>'
            )
            tcBorders.append(border)
    tcPr.append(tcBorders)


def add_ieee_table_borders(table):
    """Apply IEEE-style borders: top/bottom rules only, header bottom rule."""
    border_top = {"val": "single", "sz": "12", "color": "000000"}
    border_bottom = {"val": "single", "sz": "12", "color": "000000"}
    border_header_bottom = {"val": "single", "sz": "6", "color": "000000"}
    border_none = {"val": "none", "sz": "0", "color": "auto"}

    for i, row in enumerate(table.rows):
        for j, cell in enumerate(row.cells):
            top = border_top if i == 0 else border_none
            bottom_b = border_bottom if i == len(table.rows) - 1 else (
                border_header_bottom if i == 0 else border_none
            )
            set_cell_borders(cell, top=top, bottom=bottom_b, left=border_none, right=border_none)


def make_run(paragraph, text, bold=False, italic=False, size=10, font_name="Times New Roman", color=None, superscript=False):
    """Add a styled run to a paragraph."""
    run = paragraph.add_run(text)
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(size)
    run.font.name = font_name
    if color:
        run.font.color.rgb = RGBColor(*color)
    if superscript:
        run.font.superscript = True
    return run


def add_heading_ieee(doc, text, level=1):
    """Add an IEEE-style section heading."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf = p.paragraph_format
    pf.space_before = Pt(12)
    pf.space_after = Pt(4)

    if level == 1:
        # Roman numeral section headings - centered, caps
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        make_run(p, text.upper(), bold=False, size=10)
    elif level == 2:
        # Italic subsection headings
        make_run(p, text, bold=False, italic=True, size=10)
    return p


def add_body(doc, text, first_indent=True):
    """Add body text paragraph."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(2)
    pf.line_spacing = Pt(12)
    if first_indent:
        pf.first_line_indent = Cm(0.75)
    make_run(p, text, size=10)
    return p


def add_body_mixed(doc, parts, first_indent=True):
    """Add body text with mixed formatting. parts is a list of (text, kwargs) tuples."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(2)
    pf.line_spacing = Pt(12)
    if first_indent:
        pf.first_line_indent = Cm(0.75)
    for text, kwargs in parts:
        make_run(p, text, size=10, **kwargs)
    return p


def add_table_caption(doc, text):
    """Add a table caption above the table (IEEE style)."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.space_before = Pt(8)
    pf.space_after = Pt(4)
    make_run(p, text, bold=False, size=9)
    return p


def add_table_note(doc, text):
    """Add a footnote below a table."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.space_before = Pt(2)
    pf.space_after = Pt(6)
    pf.first_line_indent = Cm(0)
    make_run(p, text, italic=True, size=8)
    return p


def build_paper(doc):
    """Build the complete IEEE paper."""

    # --- Page setup ---
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(1.0)
    section.left_margin = Inches(0.65)
    section.right_margin = Inches(0.65)

    # ======================= TITLE =======================
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.space_before = Pt(6)
    pf.space_after = Pt(8)
    make_run(p, "KneeAxis: An Auditable nnU-Net Pipeline for\nFive-Class Knee MRI Segmentation and\n3D Surface Reconstruction", bold=False, size=22)

    # ======================= AUTHORS =======================
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.space_after = Pt(2)
    make_run(p, "N. Sanjay Krishna Reddy, P. Sanjay Varma, T. Nihar Varma, R. Adithya, Syed Ibrahim Mehdi", bold=False, size=11)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.space_after = Pt(2)
    make_run(p, "Team G-1406 | Department of Computer Science and Engineering", italic=True, size=10)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.space_after = Pt(2)
    make_run(p, "Keshav Memorial Institute of Technology, Hyderabad, India", italic=True, size=10)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.space_after = Pt(10)
    make_run(p, "Faculty Mentor: B. Varsha", italic=True, size=10)

    # ======================= ABSTRACT =======================
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.space_before = Pt(4)
    pf.space_after = Pt(4)
    pf.first_line_indent = Cm(0)
    make_run(p, "Abstract", bold=True, italic=True, size=9)
    make_run(p, "—Reliable patient-specific three-dimensional (3D) knee modeling demands both high volumetric segmentation overlap and geometrically traceable surface reconstruction. We present ", italic=False, size=9)
    make_run(p, "KneeAxis", bold=True, size=9)
    make_run(p, ", an open research pipeline providing five-class knee MRI segmentation, artifact-preserving triangular surface extraction, independent geometric quality assurance (QA), and version-controlled model provenance. Evaluated on the public OAIZIB-CM dataset using a development partition of 380 training and 24 fixed validation MRIs (preserving an official 103-case test split untouched), a verified 50-epoch nnU-Net v2 checkpoint achieved a macro-averaged foreground Dice similarity coefficient (DSC) of 0.7477 (95\u0025 case-bootstrap confidence interval: 0.7238\u20130.7695), improving over an initial Attention U-Net baseline (DSC 0.2914) evaluated on identical case identifiers. Five exported triangular meshes (femur, tibia, femoral cartilage, medial tibial cartilage, lateral tibial cartilage) from a representative validation case passed independent STL topological manifold testing, bounding coordinate envelopes, and volumetric fidelity checks without dropping disconnected anatomy. We restrict empirical claims strictly to verified checkpoints with logged SHA-256 provenance. KneeAxis demonstrates software-level geometric auditability for research visualization and explicitly delineates upstream surface modeling from downstream robotic surgical planning.", size=9)

    # Index Terms
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.space_before = Pt(2)
    pf.space_after = Pt(8)
    pf.first_line_indent = Cm(0)
    make_run(p, "Index Terms", bold=True, italic=True, size=9)
    make_run(p, "—Knee MRI, nnU-Net v2, semantic segmentation, articular cartilage, 3D surface reconstruction, marching cubes, mesh quality assurance, model provenance.", italic=False, size=9)

    # ======================= I. INTRODUCTION =======================
    add_heading_ieee(doc, "I. Introduction")

    add_body(doc,
        "Patient-specific three-dimensional (3D) anatomical modeling plays an increasingly pivotal role in "
        "osteoarthritis (OA) phenotyping, joint kinematics research, and computer-assisted total knee "
        "arthroplasty (TKA). Emerging personalized surgical alignment strategies\u2014most notably inverse "
        "kinematic alignment (iKA)\u2014seek to restore pre-arthritic constitutional joint lines and preserve "
        "native soft-tissue laxity [7]. However, transitioning from raw diagnostic imaging to actionable "
        "3D bio-CAD surfaces requires extreme geometric fidelity. Surgical targets demand validated "
        "full-limb weight-bearing mechanical axes, precise implant geometry, and clinical review; the "
        "present work focuses specifically on the upstream, foundational problem: auditable MRI "
        "segmentation and artifact-preserving surface extraction."
    )

    add_body(doc,
        "In deep-learning-based medical modeling, visual plausibility often masks critical numerical "
        "errors. A segmentation model may achieve high pixel accuracy while failing on thin, functionally "
        "vital tissue margins such as articular cartilage. Furthermore, downstream polygonization "
        "algorithms (e.g., marching cubes) can introduce subtle topological and spatial defects: "
        "coordinate flipping, axis inversion, scale drift, non-manifold boundaries, or shrinkage induced "
        "by aggressive Laplacian smoothing [6]. Often, engineering pipelines silently apply heuristic "
        "\u201clargest connected component\u201d filters, inadvertently deleting valid fragmented anatomy."
    )

    add_body(doc,
        "To address these vulnerabilities, KneeAxis establishes an auditable pipeline where "
        "segmentation masks, 3D triangular surfaces, and independent geometric QA reports are produced "
        "and archived as immutable, versioned artifacts. Crucially, we recognize the clinical boundaries "
        "of diagnostic MRI: MRI scans lacking hip-to-ankle landmarks cannot directly establish coronal "
        "mechanical alignment, and automated surface extraction must not be conflated with validated "
        "surgical resection planning."
    )

    # ======================= II. RELATED WORK AND SCOPE =======================
    add_heading_ieee(doc, "II. Related Work and Scope")

    add_body(doc,
        "Deep convolutional encoder-decoder architectures, initiated by U-Net [1], have become standard "
        "in biomedical segmentation. The nnU-Net framework [2] systematically automates architecture "
        "planning, adaptive preprocessing, patch-based training, and empirical inference ensembles, "
        "setting benchmark baselines across diverse imaging domains. For knee morphometrics, CartiMorph "
        "[3] demonstrated that segmenting cartilage into isolated anatomical compartments (femoral, "
        "medial tibial, and lateral tibial) is essential for localized thickness and denudation mapping. "
        "The accompanying public OAIZIB-CM benchmark [4] provides high-resolution 3D double-echo "
        "steady-state (DESS) MRI sequences with expert five-class segmentations."
    )

    add_body(doc,
        "Isosurface extraction is traditionally performed via the Marching Cubes algorithm [5]. However, "
        "naive polygonization of raster voxels yields stair-stepped meshes, prompting the application of "
        "post-processing filters such as Taubin non-shrinking smoothing [6]. In thin structures "
        "(1.5\u20133.0 mm cartilage sheets), uncalibrated smoothing causes volume loss and edge recession. "
        "Evaluation of segmentation quality across medical imaging tasks is guided by standardized metric "
        "frameworks [9], and robust anatomical segmentation pipelines such as TotalSegmentator [10] "
        "demonstrate the importance of rigorous validation protocols."
    )

    add_body(doc,
        "While exploratory computer-aided surgery prototypes often attempt to combine radiograph "
        "classification, thermal imaging, and kinematic planning into monolithic platforms, KneeAxis "
        "deliberately isolates the core MRI-to-mesh workflow. We emphasize verifiable metric tracking "
        "and physical-space surface validation before considering downstream kinematic or robotic "
        "integrations [7], [11], [12]."
    )

    # ======================= III. MATERIALS AND METHODS =======================
    add_heading_ieee(doc, "III. Materials and Methods")

    add_heading_ieee(doc, "A. Dataset and Partition Protocol", level=2)
    add_body(doc,
        "The experimental cohort was derived from the public OAIZIB-CM v1.0 benchmark [4], comprising "
        "paired 3D water-excitation DESS knee MR images and expert ground-truth segmentations from the "
        "Osteoarthritis Initiative (OAI) [8]. The research repository includes 404 labeled volumes. "
        "Dataset 922 was constructed using 380 training MRI volumes, 24 fixed development-validation "
        "volumes, and an official 103-case test partition held strictly untouched to prevent data leakage "
        "during hyperparameter selection."
    )

    add_body(doc,
        "The segmentation taxonomy encompasses five distinct foreground tissue classes: (1) femur, "
        "(2) femoral cartilage, (3) tibia, (4) medial tibial cartilage, and (5) lateral tibial "
        "cartilage. Class 0 denotes non-joint background. A subject-level non-overlap check was "
        "performed using available metadata; the source identifier mapping should be independently "
        "confirmed in the release protocol."
    )

    add_heading_ieee(doc, "B. Model Architecture and Training Configuration", level=2)
    add_body(doc,
        "Segmentation is executed using nnU-Net v2 configured as a 3D full-resolution PlainConvUNet. "
        "Based on dataset voxel spacing (0.70 \u00d7 0.365 \u00d7 0.365 mm\u00b3), the self-configuring framework "
        "designated a patch input of 56 \u00d7 128 \u00d7 128 voxels with a batch size of 2, under a 3-GB "
        "planning preset on an NVIDIA RTX 3050 Laptop GPU (4 GB VRAM). Training utilized a compound "
        "soft-Dice and cross-entropy objective function. Optimization was performed via stochastic "
        "gradient descent with Nesterov momentum (\u03bc = 0.99) and polynomial learning rate decay."
    )

    add_body(doc,
        "This manuscript evaluates the verified 50-epoch checkpoint (logged iterations 0\u201349). "
        "Extended 1000-epoch schedule metrics are reserved until full-volume validation convergence "
        "and checkpoint cryptographic digests are verified. Training-time patch pseudo Dice and its "
        "exponentially smoothed version must not be substituted for patient-wise validation DSC."
    )

    add_heading_ieee(doc, "C. Evaluation Metrics", level=2)
    add_body(doc,
        "Class-specific volumetric overlap is quantified via the Dice Similarity Coefficient (DSC): "
        "DSC\u2081 = 2|P\u2081 \u2229 G\u2081| / (|P\u2081| + |G\u2081|), where P\u2081 and G\u2081 denote predicted and ground-truth "
        "voxel sets for class c \u2208 {1,...,5} [9]. Macro-averaged DSC is computed across the five "
        "foreground classes per case, and subsequently averaged across the 24 validation cases to "
        "guarantee equal weighting across anatomical structures. Variability is expressed via 95\u0025 "
        "percentile bootstrap confidence intervals across cases (10,000 resamples, seed 42); they "
        "describe sampling variability within this selected development set, not external generalization."
    )

    add_body(doc,
        "For future model evaluations, we additionally recommend calculating 95th-percentile Hausdorff "
        "distance (HD95), average symmetric surface distance (ASSD), per-class volume ratios, "
        "zero-prediction rates, inference runtime and case-level variability. All geometric distance "
        "metrics must be computed in physical millimeter coordinates."
    )

    add_heading_ieee(doc, "D. Conservative 3D Surface Generation and Independent QA", level=2)
    add_body(doc,
        "KneeAxis extracts all five predicted labels as triangular surfaces from the NIfTI segmentation "
        "using an affine-aware Marching Cubes algorithm [5]. To prevent silent geometric corruption, "
        "the pipeline implements conservative meshing: (i) zero predicted voxels are dropped silently "
        "(no heuristic island removal); (ii) the native NIfTI affine matrix is preserved, placing mesh "
        "vertices directly into patient physical scanner coordinates in millimeters; (iii) ambiguous "
        "topological face configurations are resolved via consistent scalar-field tie-breaking; and "
        "(iv) image boundaries are padded to prevent open edges at volume borders."
    )

    add_body(doc,
        "Exported STL/OBJ surfaces undergo independent secondary QA inspection: the mesh is reloaded "
        "in a separate environment, coincident vertices are welded, and topology (watertightness, Euler "
        "characteristic \u03c7 = 2), bounding box limits, and enclosed volume (V_mesh vs. V_voxel) are "
        "audited. Disconnected regions are recorded as QA warnings rather than being silently deleted."
    )

    add_heading_ieee(doc, "E. Checkpoint Provenance and Deployment Architecture", level=2)
    add_body(doc,
        "The KneeAxis application architecture integrates a React/Vite web frontend, a Node.js/Express "
        "backend service, a PostgreSQL datastore for job tracking, and an isolated Python inference "
        "environment. The deployed model registry stores a checkpoint path, SHA-256 digest, and "
        "validation summary. Subsequent checkpoints are eligible for promotion only after comparable "
        "24-MRI validation; a higher epoch count alone is not evidence of improvement. Historical "
        "reconstructions retain the checkpoint identity used when generated."
    )

    # ======================= IV. VERIFIED EXPERIMENTAL RESULTS =======================
    add_heading_ieee(doc, "IV. Verified Experimental Results")

    add_heading_ieee(doc, "A. Full-Volume Segmentation Performance", level=2)
    add_body(doc,
        "Table I presents validation results on the fixed 24-case development set, comparing the "
        "initial 20-epoch Attention U-Net baseline against the verified 50-epoch nnU-Net v2 checkpoint. "
        "These experiments use the same 24 case identifiers, but preprocessing and inference grids "
        "differ; the change should not be interpreted as an architecture-only controlled effect.",
        first_indent=True
    )

    # ----- TABLE I -----
    add_table_caption(doc, "TABLE I\nFOREGROUND DSC ON THE FIXED 24-CASE DEVELOPMENT SPLIT")

    headers = ["Anatomical Structure", "Att. U-Net\nBaseline (20 ep)", "nnU-Net v2\n(50 ep, Verified)", "\u0394 (Absolute)"]
    rows_data = [
        ["Femur",                     "0.2850", "0.8777", "+0.5927"],
        ["Femoral Cartilage",         "0.3780", "0.7776", "+0.3996"],
        ["Tibia",                     "0.2600", "0.9265", "+0.6665"],
        ["Medial Tibial Cartilage",   "0.4370", "0.5365", "+0.0995"],
        ["Lateral Tibial Cartilage",  "0.0980", "0.6203", "+0.5223"],
        ["Macro Mean",                "0.2914", "0.7477", "+0.4563"],
    ]

    table1 = doc.add_table(rows=1 + len(rows_data), cols=4)
    table1.alignment = WD_TABLE_ALIGNMENT.CENTER
    table1.autofit = True

    # Header row
    for j, h in enumerate(headers):
        cell = table1.rows[0].cells[j]
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        make_run(p, h, bold=True, size=8)
        set_cell_shading(cell, "D9E2F3")

    # Data rows
    for i, row_data in enumerate(rows_data):
        is_last = (i == len(rows_data) - 1)
        for j, val in enumerate(row_data):
            cell = table1.rows[i + 1].cells[j]
            cell.text = ""
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if j > 0 else WD_ALIGN_PARAGRAPH.LEFT
            make_run(p, val, bold=is_last, size=8)

    add_ieee_table_borders(table1)

    add_table_note(doc,
        "Note: Extended 1000-epoch schedule metrics are reserved until full-volume validation "
        "convergence and checkpoint cryptographic digests are verified."
    )

    add_body(doc,
        "The 50-epoch nnU-Net achieved a macro mean DSC of 0.7477 (95\u0025 bootstrap CI: "
        "[0.7238, 0.7695]), representing an absolute gain of +0.4563 over the initial Attention U-Net "
        "baseline. Major cortical bone structures reached high accuracy (tibia: 0.9265; femur: 0.8777). "
        "Cartilage segmentation exhibited characteristic challenges: femoral cartilage achieved 0.7776 "
        "DSC, whereas thin compartmental cartilage yielded 0.5365 (medial) and 0.6203 (lateral)."
    )

    add_body(doc,
        "Aggregate prediction-to-reference volume ratios were 1.191 (femur), 1.313 (femoral cartilage), "
        "0.976 (tibia), 0.870 (medial tibial cartilage), and 1.469 (lateral tibial cartilage), "
        "demonstrating mild over-segmentation in thin boundary regions. Overlap scores alone therefore "
        "mask material tissue-volume bias."
    )

    # ----- Section B -----
    add_heading_ieee(doc, "B. Single-Case Independent 3D Mesh QA", level=2)
    add_body(doc,
        "Five anatomical meshes extracted from validation study oaizib_018 were evaluated under the "
        "v3.1 independent geometric QA module. Results are detailed in Table II."
    )

    # ----- TABLE II -----
    add_table_caption(doc, "TABLE II\nINDEPENDENT STL GEOMETRIC AUDIT ON VALIDATION CASE OAIZIB_018")

    headers2 = ["Anatomical Structure", "Relative Volume\nError (\u0394V)", "Watertight\nManifold", "Coord. Boundary\nExcess", "QA Status"]
    rows_data2 = [
        ["Femur",                     "0.007%",  "Yes", "0.00 mm", "PASS"],
        ["Femoral Cartilage",         "0.288%",  "Yes", "0.00 mm", "PASS"],
        ["Tibia",                     "0.032%",  "Yes", "0.00 mm", "PASS"],
        ["Medial Tibial Cartilage",   "2.029%",  "Yes", "0.00 mm", "PASS"],
        ["Lateral Tibial Cartilage",  "0.949%",  "Yes", "0.00 mm", "PASS"],
    ]

    table2 = doc.add_table(rows=1 + len(rows_data2), cols=5)
    table2.alignment = WD_TABLE_ALIGNMENT.CENTER
    table2.autofit = True

    for j, h in enumerate(headers2):
        cell = table2.rows[0].cells[j]
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        make_run(p, h, bold=True, size=8)
        set_cell_shading(cell, "D9E2F3")

    for i, row_data in enumerate(rows_data2):
        for j, val in enumerate(row_data):
            cell = table2.rows[i + 1].cells[j]
            cell.text = ""
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if j > 0 else WD_ALIGN_PARAGRAPH.LEFT
            bld = (j == 4)  # Bold the QA Status column
            make_run(p, val, bold=bld, size=8)

    add_ieee_table_borders(table2)

    add_body(doc,
        "All five surfaces exhibited complete 2-manifold watertight closure after vertex welding. "
        "Bounding coordinate extents matched the physical NIfTI voxel grid without scaling drift. "
        "The largest volume deviation occurred on the thin medial tibial cartilage (2.029\u0025), "
        "consistent with sub-voxel discretization in low-thickness geometries."
    )

    add_body(doc,
        "Crucially, the source-geometry report warned that 27.68\u0025 of predicted femur voxels and "
        "19.04\u0025 of medial-cartilage voxels lay outside their respective largest six-connected "
        "regions. Preserving all voxels prevents silent deletion but also retains potential false "
        "positives. That issue requires visual review and improved segmentation; passing geometric QA "
        "is not clinical certification."
    )

    # ----- Section C -----
    add_heading_ieee(doc, "C. Scope of Reported Checkpoint and Future Evaluation", level=2)
    add_body(doc,
        "This paper reports the verified 50-epoch nnU-Net checkpoint and does not make claims about "
        "a 1000-epoch endpoint. A longer-schedule checkpoint should be reported only after its identity, "
        "completed epoch count, actual runtime and patient-wise full-volume metrics have been verified "
        "using the same evaluation protocol. Training-log pseudo Dice is not a substitute for validation "
        "DSC. The held-out official test partition remains untouched and must not be used for model "
        "selection."
    )

    add_body(doc,
        "Future evaluation should additionally report per-class HD95 and ASSD in millimeters, matched "
        "case-level scores, representative overlays with reference contours, versioned prediction "
        "manifests and a documented checkpoint-promotion decision. The held-out official test data "
        "must remain unopened until the model and protocol are frozen."
    )

    # ======================= V. DISCUSSION =======================
    add_heading_ieee(doc, "V. Discussion and Limitations")

    add_body(doc,
        "The empirical shift from a basic Attention U-Net to nnU-Net v2 highlights the overwhelming "
        "impact of self-configuring preprocessing, target spacing resampling, and patch sampling "
        "strategies on segmentation quality. However, because training budgets, batch schedules, and "
        "augmentation policies were not held constant across architectures, this difference reflects "
        "a holistic pipeline optimization rather than an isolated architectural superiority. Large bones "
        "show stronger overlap than cartilage, and thin cartilage structures are sensitive to both "
        "classification errors and voxel-level surface topology."
    )

    add_body(doc,
        "A central contribution of this work is making mesh QA a required auditable stage rather than "
        "a cosmetic export step. Early reconstruction attempts silently discarded 27.68\u0025 of the femur "
        "prediction by largest-component cleanup and showed spurious STL watertightness failures from "
        "unwelded vertices. Subsequent conservative meshing and independent reload checks passed on one "
        "real study, demonstrating how systematic auditing uncovered and corrected software defects. "
        "Nonetheless, disconnected predictions persist, and a valid closed mesh can still encode "
        "incorrect anatomy."
    )

    add_body(doc,
        "Because the MRI dataset covers the knee region rather than the full mechanical axes, KneeAxis "
        "cannot derive reliable hip-knee-ankle angle, implant sizing, safe resection depth, or iKA "
        "alignment constraints from these results [7], [11], [12]. No clinical treatment decisions are "
        "supported. Further work requires independent MRI cohorts, expert reviews, prospective "
        "acquisition protocol checks, and landmark/measurement validation."
    )

    # ======================= VI. REPRODUCIBILITY =======================
    add_heading_ieee(doc, "VI. Reproducibility, Ethics, and Limitations")

    add_body(doc,
        "All five anatomical labels, the 380/24 partition, nnU-Net plans identifier, prediction "
        "settings, checkpoint digest and per-case metrics should be archived for reproducibility. "
        "The current development-validation score is not an external-test estimate and should not be "
        "reported as such. Internal subject ID mapping and dataset license/attribution must be rechecked "
        "before journal submission. Institutional governance and applicable permissions are required "
        "before processing non-public patient images. The live web workflow has not yet been evidenced "
        "as passing a final browser-based, authenticated end-to-end acceptance test."
    )

    # ======================= VII. CONCLUSION =======================
    add_heading_ieee(doc, "VII. Conclusion")

    add_body(doc,
        "KneeAxis integrates multiclass MRI segmentation, physical-coordinate 3D surface extraction, "
        "independent mesh QA, and version-aware model deployment as a reproducible research platform. "
        "The verified 50-epoch nnU-Net checkpoint achieved 0.7477 mean development-validation Dice "
        "across 24 full MRIs; five meshes from a single case passed independent software-level geometry "
        "QA with volume errors under 2.03\u0025 and confirmed watertight manifold topology."
    )

    add_body(doc,
        "These results are limited to the development-validation set and a single-case mesh QA example; "
        "they do not establish external generalization or clinical validity. Future work should "
        "prioritize cartilage boundary refinement, standardized endpoint evaluation of longer training "
        "schedules, independent anatomical validation, and multi-reader expert review before any "
        "consideration of downstream surgical integration."
    )

    # ======================= REFERENCES =======================
    add_heading_ieee(doc, "References")

    refs = [
        '[1]  O. Ronneberger, P. Fischer, and T. Brox, \u201cU-Net: Convolutional networks for biomedical '
        'image segmentation,\u201d in Proc. MICCAI, 2015, pp. 234\u2013241. doi: 10.1007/978-3-319-24574-4_28.',

        '[2]  F. Isensee, P. F. Jaeger, S. A. A. Kohl, J. Petersen, and K. H. Maier-Hein, \u201cnnU-Net: '
        'A self-configuring method for deep learning-based biomedical image segmentation,\u201d Nature Methods, '
        'vol. 18, no. 2, pp. 203\u2013211, 2021. doi: 10.1038/s41592-020-01008-z.',

        '[3]  Y. Yao, J. Zhong, L. Zhang, S. Khan, and W. Chen, \u201cCartiMorph: A framework for automated '
        'knee articular cartilage morphometrics,\u201d Medical Image Analysis, vol. 91, Art. no. 103035, 2024. '
        'doi: 10.1016/j.media.2023.103035.',

        '[4]  Y. Yao, \u201cOAIZIB-CM: Dataset from the CartiMorph Project,\u201d Zenodo, v1.0, 2025. '
        'doi: 10.5281/zenodo.14934086.',

        '[5]  W. E. Lorensen and H. E. Cline, \u201cMarching cubes: A high resolution 3D surface construction '
        'algorithm,\u201d ACM SIGGRAPH Computer Graphics, vol. 21, no. 4, pp. 163\u2013169, 1987. '
        'doi: 10.1145/37402.37422.',

        '[6]  G. Taubin, \u201cCurve and surface smoothing without shrinkage,\u201d in Proc. IEEE Int. Conf. Computer '
        'Vision (ICCV), 1995, pp. 852\u2013857. doi: 10.1109/ICCV.1995.466848.',

        '[7]  H. M. Eijking et al., \u201cImage-based robotic (ROSA knee system) total knee arthroplasty with '
        'inverse kinematic alignment compared to conventional total knee arthroplasty: Study protocol and '
        'the inverse kinematic alignment in 8-steps using the ROSA Knee system for knee balancing technique '
        'explained,\u201d Journal of Orthopaedic Surgery and Research, vol. 20, Art. no. 47, 2025. '
        'doi: 10.1186/s13018-024-05427-y.',

        '[8]  M. C. Nevitt, D. T. Felson, and G. Lester, \u201cThe Osteoarthritis Initiative: Protocol for '
        'the cohort study,\u201d National Institute of Arthritis and Musculoskeletal and Skin Diseases, '
        'vol. 1, 2006.',

        '[9]  A. A. Taha and A. Hanbury, \u201cMetrics for evaluating 3D medical image segmentation: Analysis, '
        'selection, and tool,\u201d BMC Medical Imaging, vol. 15, Art. no. 29, 2015. '
        'doi: 10.1186/s12880-015-0068-x.',

        '[10] J. Wasserthal et al., \u201cTotalSegmentator: Robust segmentation of 104 anatomical structures '
        'in CT and MRI images,\u201d Radiology: Artificial Intelligence, vol. 5, no. 5, p. e230024, 2023. '
        'doi: 10.1148/ryai.230024.',

        '[11] S. M. Howell, S. J. Howell, and M. L. Hull, \u201cAssessment of the copy-cut technique for '
        'kinematic alignment in total knee arthroplasty,\u201d The Journal of Arthroplasty, vol. 28, no. 8, '
        'pp. 1386\u20131392, 2013. doi: 10.1016/j.arth.2012.12.020.',

        '[12] C. Rivi\u00e8re et al., \u201cAlignment options for total knee arthroplasty: A systematic review,\u201d '
        'Orthopaedics & Traumatology: Surgery & Research, vol. 103, no. 7, pp. 1047\u20131056, 2017. '
        'doi: 10.1016/j.otsr.2017.07.010.',
    ]

    for ref in refs:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf = p.paragraph_format
        pf.space_before = Pt(1)
        pf.space_after = Pt(1)
        pf.first_line_indent = Cm(0)
        pf.left_indent = Cm(0.5)
        # Hanging indent
        pf.first_line_indent = Cm(-0.5)
        make_run(p, ref, size=8)


def main():
    doc = Document()

    # Set default font
    style = doc.styles["Normal"]
    font = style.font
    font.name = "Times New Roman"
    font.size = Pt(10)

    build_paper(doc)

    doc.save(OUTPUT_PATH)
    print(f"[OK] Saved: {OUTPUT_PATH}")

    # Copy to Desktop
    import shutil
    shutil.copy2(OUTPUT_PATH, DESKTOP_COPY)
    print(f"[OK] Desktop copy: {DESKTOP_COPY}")


if __name__ == "__main__":
    main()
