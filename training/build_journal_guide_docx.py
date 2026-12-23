"""Build a formatted Word document summarizing verified free ($0) Q1 journals for KneeAxis."""

from pathlib import Path
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Inches, Pt, RGBColor

from build_humanized_sadhana import DOCS_DIR, set_cell_background, set_cell_margins

OUT_DOCX = DOCS_DIR / "KneeAxis_Free_Q1_Journal_Shortlist.docx"

NAVY = RGBColor(15, 39, 74)
SLATE = RGBColor(55, 65, 81)
DARK = RGBColor(25, 25, 25)
GREEN = RGBColor(6, 95, 70)
RED = RGBColor(153, 27, 27)
BLUE_LINK = RGBColor(29, 78, 216)


def add_bottom_border(paragraph, color_hex="0F274A", size="12"):
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:bottom w:val="single" w:sz="{size}" w:space="4" w:color="{color_hex}"/>'
        f"</w:pBdr>"
    )
    pPr.append(pBdr)


def add_callout_box(doc, title: str, bullets: list[str], fill_hex="F0F4F8", border_hex="0F274A"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    cell = tbl.cell(0, 0)
    cell.width = Inches(7.0)
    set_cell_background(cell, fill_hex)
    set_cell_margins(cell, top=110, bottom=110, left=160, right=140)
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{border_hex}"/>'
        f'<w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/>'
        f"</w:tcBorders>"
    )
    tcPr.append(tcBorders)

    p0 = cell.paragraphs[0]
    p0.paragraph_format.space_after = Pt(4)
    r0 = p0.add_run(title)
    r0.font.name = "Calibri"
    r0.font.size = Pt(10.5)
    r0.font.bold = True
    r0.font.color.rgb = NAVY if border_hex == "0F274A" else RED

    for idx, b in enumerate(bullets):
        p = cell.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.18)
        p.paragraph_format.first_line_indent = Inches(-0.14)
        p.paragraph_format.space_after = Pt(2 if idx < len(bullets) - 1 else 0)
        p.paragraph_format.line_spacing = 1.15
        rb = p.add_run("• " + b)
        rb.font.name = "Calibri"
        rb.font.size = Pt(9.5)
        rb.font.color.rgb = DARK

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)


def add_styled_table(
    doc,
    headers,
    rows,
    col_widths,
    header_hex="0F274A",
    zebra_hex="F8FAFC",
    highlight_free=True,
):
    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False

    # Repeat header row on page breaks & keep rows from splitting across pages
    trPr_hdr = tbl.rows[0]._tr.get_or_add_trPr()
    trPr_hdr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    trPr_hdr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))

    # Subtle outer/inner light borders
    tblPr = tbl._tbl.tblPr
    tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
            f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="94A3B8"/>'
            f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
            f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
            f"</w:tblBorders>"
        )
    )

    for c_idx, h in enumerate(headers):
        cell = tbl.cell(0, c_idx)
        cell.text = h
        cell.width = Inches(col_widths[c_idx])
        set_cell_background(cell, header_hex)
        set_cell_margins(cell, top=80, bottom=80, left=85, right=85)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        r = p.runs[0]
        r.font.name = "Calibri"
        r.font.size = Pt(9.0)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    for r_idx, row in enumerate(rows, start=1):
        trPr = tbl.rows[r_idx]._tr.get_or_add_trPr()
        trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        bg = zebra_hex if r_idx % 2 == 1 else "FFFFFF"
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            cell.text = str(val)
            cell.width = Inches(col_widths[c_idx])
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=65, bottom=65, left=85, right=85)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.12
            if p.runs:
                r = p.runs[0]
                r.font.name = "Calibri"
                r.font.size = Pt(8.6)
                r.font.color.rgb = DARK
                if c_idx == 0:
                    r.font.bold = True
                if highlight_free and "$0" in str(val):
                    r.font.color.rgb = GREEN
                    r.font.bold = True
                if any(tag in str(val) for tag in ("DELISTED", "ON HOLD", "AVOID", "PAID APC", "MANDATORY FEES", "NO WoS/JCR")):
                    r.font.color.rgb = RED
                    r.font.bold = True

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)


def add_section_heading(doc, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(11)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(12.5)
    r.font.bold = True
    r.font.color.rgb = NAVY
    add_bottom_border(p, "CBD5E1", "6")
    return p


def add_body_p(doc, text: str, bold_prefix: str = "", space_after: float = 4.5, size: float = 9.8):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.18
    if bold_prefix:
        rp = p.add_run(bold_prefix)
        rp.font.name = "Calibri"
        rp.font.size = Pt(size)
        rp.font.bold = True
        rp.font.color.rgb = DARK
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(size)
    r.font.color.rgb = DARK
    return p


def build_doc():
    doc = Document()
    for s in doc.sections:
        s.page_width = Inches(8.5)
        s.page_height = Inches(11.0)
        s.top_margin = Inches(0.65)
        s.bottom_margin = Inches(0.65)
        s.left_margin = Inches(0.75)
        s.right_margin = Inches(0.75)

    # Header block
    tp = doc.add_paragraph()
    tp.paragraph_format.space_after = Pt(2)
    tr = tp.add_run("KneeAxis — Free ($0) Q1 Journal Shortlist & Speed Guide")
    tr.font.name = "Calibri"
    tr.font.size = Pt(16.5)
    tr.font.bold = True
    tr.font.color.rgb = NAVY

    sub = doc.add_paragraph()
    sub.paragraph_format.space_after = Pt(8)
    sr = sub.add_run(
        "Target Paper: KneeAxis (5-Class Knee MRI 3D nnU-Net v2 + Marching Cubes STL Mesh QA)  |  Team G-1406 (KMIT)  |  Verified Dec 2026"
    )
    sr.font.name = "Calibri"
    sr.font.size = Pt(9.2)
    sr.font.italic = True
    sr.font.color.rgb = SLATE
    add_bottom_border(sub, "0F274A", "12")

    # Section 1: Rules
    add_callout_box(
        doc,
        "3 Critical Rules Before Submitting (Save 3–6 Months & Avoid Hidden Fees)",
        [
            "How $0 Publishing Works: Almost all Q1 Elsevier, Springer, Wiley, and IOP journals are Hybrid. At acceptance, decline the paid Open Access / Open Choice option ($3,000–$5,000) and select Traditional Subscription Publishing — your cost is $0. Only Diamond/Sponsored OA journals (e.g., VCIBA) are both Open Access and $0.",
            "'Time to First Decision' is NOT 'Acceptance Time': Dashboard averages like '5–14 days to first decision' include fast desk rejections. Real Q1 peer review to final acceptance typically takes ~2 to 5 months.",
            "Confirm Q1 Type & Avoid Double Submission: Check whether your college requires Scopus SJR Q1 or Clarivate WoS JCR Q1 (both are listed below). Never submit elsewhere while SADH-D-26-05333 (Sadhana: SJR Q2 / JCR Q2-Q3, $0 sub, ~57d median first decision) is active — withdraw first or wait for their decision.",
        ],
    )

    # Section 2: Tier 1
    add_section_heading(doc, "1. Tier 1 — Fastest Realistic Free ($0) Q1 Journals + Strong Scope Fit")
    add_body_p(
        doc,
        "Ordered by best combination of short turnaround, zero author fee, and realistic acceptance odds for an applied 3D nnU-Net v2 segmentation + STL quality-assurance paper.",
    )

    t1_headers = ["Journal & Publisher", "Quartile & Indexing", "Fee ($0 Rule)", "Verified Speed", "KneeAxis Fit & Notes"]
    t1_widths = [1.55, 1.15, 0.95, 1.55, 1.80]
    t1_rows = [
        [
            "1. Visual Computing for Industry, Biomedicine, and Art (VCIBA)\nSpringerOpen",
            "SJR: Q1 (CG/CAD, CVPR, Software, Med)\nVerify WoS/Scopus live",
            "$0 True Free OA\n(China Graphics Society sponsors APC; confirm on vciba.springeropen.com)",
            "1st decision: ~5d\nSubmission to accept: ~42–135 days (~1.5–4.5 mo)",
            "Best overall match. Explicitly targets 3D visual computing, biomedical reconstruction, and STL/mesh quality.",
        ],
        [
            "2. Biomedical Signal Processing and Control (BSPC)\nElsevier",
            "SJR: Q1 (Biomed Eng, Sig Proc, Health Info)\nWoS JCR: Q2 (SCIE active, IF ~5.1–5.7)",
            "$0 Subscription\n(Decline optional OA)",
            "1st decision: ~10–18d (4–8 wk if reviewed)\nAccept: ~2–5 mo (~60–90+d tracked)",
            "Very high acceptance fit for applied 3D nnU-Net MRI segmentation benchmarks.",
        ],
        [
            "3. Journal of Medical Systems (JOMS)\nSpringer",
            "SJR: Q1\nWoS JCR: Q1 (Med Info, IF 8.8, SCIE/PubMed)",
            "$0 Subscription\n(Decline ~$4,990 OA)",
            "1st decision: 8d median\nAccept: ~76–137 days (~2.5–4.5 mo)",
            "Strong fit if framed around auditable MRI-to-STL software QA, hashes, & hardware workflow.",
        ],
        [
            "4. Image and Vision Computing (IVC)\nElsevier",
            "SJR: Q1 (CVPR)\nWoS JCR: Q1–Q2 (SCIE active)",
            "$0 Subscription\n(Decline optional OA)",
            "Accept: ~2–4 months\n(for smooth reviews)",
            "Solid CV/3D mesh geometry venue; emphasize 3D surface topology and boundary error.",
        ],
        [
            "5. Journal of Imaging Informatics in Medicine (JIIM)\nSpringer (formerly JDI)",
            "SJR: Q1 (Radiology & CS Apps)\nWoS JCR: Q2 (IF ~3.1)",
            "$0 Subscription\n(Decline ~$4k–$4.7k OA)",
            "1st decision: ~4–5d median\nReview: ~93d median (3–6 mo total)",
            "Directly scoped to medical imaging informatics, MRI AI workflows, & clinical QA.",
        ],
        [
            "6. Pattern Recognition Letters (PRL)\nElsevier",
            "SJR: Q1 (CVPR)\nWoS JCR: Q2 (CS AI, SCIE active)",
            "$0 Subscription\n(Decline optional OA)",
            "Initial: ~2–3 wk (2.3 mo 1st round)\nAccept: ~3–3.5 mo avg (3–7 mo range)",
            "Strict concise format (~7 pages max, ~250-word abstract limit — check Guide for Authors).",
        ],
        [
            "7. Measurement\nElsevier",
            "SJR: Q1\nWoS JCR: Q1 (Instrumentation / Eng, SCIE)",
            "$0 Subscription\n(Decline optional OA)",
            "1st decision: ~6–27d\nAccept: ~114–170 days (~4–5.5 mo)",
            "Strong fit if framed as 3D dimensional metrology (ΔV, ≤ 0.50 mm bounds, HD95, ASSD).",
        ],
    ]
    add_styled_table(doc, t1_headers, t1_rows, t1_widths)

    # Section 3: Tier 2
    add_section_heading(doc, "2. Tier 2 — Additional Free ($0) Q1 & High-Fit Q1/Q2 Backups")
    add_body_p(
        doc,
        "Strong journals with longer review queues (~4–6 months), strict IEEE free-page limits, Q2 rankings, or heavier clinical validation expectations.",
    )

    t2_headers = ["Journal & Publisher", "Quartile & Indexing", "Fee ($0 Rule)", "Typical Speed", "Suitability / Caveat"]
    t2_widths = [1.65, 1.15, 1.05, 1.35, 1.80]
    t2_rows = [
        [
            "Computerized Medical Imaging and Graphics (CMIG) — Elsevier",
            "JCR: Q1 (Radiology) / Q2 (BME)\nSJR: Q1",
            "$0 Subscription",
            "Desk: ~3–6d\nPost-review: ~70d\nAccept: 144–149d (~5 mo)",
            "Exact topical bullseye for KneeAxis; steady ~5-month review.",
        ],
        [
            "Computer Methods and Programs in Biomedicine (CMPB) — Elsevier",
            "JCR: Q1 & SJR: Q1\n(IF 6.4, CiteScore 11.9)",
            "$0 Subscription",
            "Desk: ~15d · 1st rev: 7–8 wk\nAccept: ~152d (~5 mo)",
            "High methodological bar; strong biomedical software + mesh pipeline fit.",
        ],
        [
            "Biocybernetics and Biomedical Engineering (BBE) — Elsevier",
            "SJR: Q1\nWoS SCIE: Q1–Q2 (IF ~4.9–5.1)",
            "$0 Subscription",
            "1st decision: ~12–14d\nAccept: ~160+ days",
            "Good applied biomedical engineering & medical MRI scope.",
        ],
        [
            "Artificial Intelligence in Medicine (AIIM) — Elsevier",
            "JCR: Q1 & SJR: Q1\n(AI, Med Info, BME)",
            "$0 Subscription",
            "1st review: 3–5 mo\nAccept: 4–6 months",
            "Tough clinical AI rigor; expects clear clinical relevance.",
        ],
        [
            "Journal of Biomedical Informatics (JBI) — Elsevier",
            "JCR: Q1 & SJR: Q1",
            "$0 Subscription",
            "Desk: ~21d · 1st rev: ~3 mo\nAccept: 142–146d",
            "Strong if positioned as reproducible clinical informatics pipeline.",
        ],
        [
            "Journal of Biomechanics\nElsevier",
            "SJR: Q1 (Orthopedics & Biomechanics)",
            "$0 Subscription",
            "Desk: ~7–9d · Rev: ~2.6 mo\nAccept: 124–135d",
            "Frame around FE-ready knee bone/cartilage STL mesh fidelity.",
        ],
        [
            "IEEE Trans. on Medical Robotics and Bionics (T-MRB)",
            "Q1 (Surgery / BME / Robotics, IF ~3.7–4.3)",
            "$0 up to 12 pages\n($175/extra page)",
            "1st decision: ~4–8 weeks",
            "Double-anonymous review; tie KneeAxis to pre-op TKA modeling.",
        ],
        [
            "IEEE J. of Biomedical and Health Informatics (JBHI)",
            "JCR: Q1 & SJR: Q1\n(IF ~5.9–7.7)",
            "$0 up to 8 pages\n($250–$350/extra page)",
            "1st decision: ~2–4 mo\n(longer with revisions)",
            "Very selective; keep under 8 double-column IEEE pages.",
        ],
        [
            "IEEE Trans. on Instrumentation and Measurement (TIM)",
            "JCR: Q1 & SJR: Q1\n(IF ~7.0)",
            "$0 within page limit\n($220–$265/extra page)",
            "1st review: ~8–10 wk\nAccept: ~4–5 months",
            "Metrology framing (3D volume error, bounding box, HD95/ASSD).",
        ],
        [
            "Physics in Medicine & Biology (PMB) — IOP Publishing",
            "JCR / SJR: Q1–Q2\n(Radiology / BME)",
            "$0 Subscription",
            "1st decision: ~few weeks–2 mo",
            "Strong medical imaging/physics journal; hybrid subscription is free.",
        ],
        [
            "European Radiology (Springer) / Academic Radiology (Elsevier) / JMRI (Wiley)",
            "JCR: Q1 & SJR: Q1",
            "$0 Subscription",
            "1st decision: ~22d–6 wk\nEur Radiol accept: ~100d",
            "Clinical radiology focus — risky without radiologist reader validation.",
        ],
        [
            "Medical Image Analysis (Elsevier) / IEEE TMI",
            "Top-5 JCR Q1 & SJR Q1",
            "$0 sub / $0 ≤ 8p ($250–$350/extra p)",
            "MedIA 1st dec: ~7–12d\nMulti-round months",
            "NOT recommended for fast acceptance: demands new ML theory or multi-center validation.",
        ],
        [
            "Fast Q1/Q2 Alternatives (if Q2 accepted): Computers & Graphics (Elsevier) / MAGMA / IJCARS / MBEC / Skeletal Radiology",
            "Q1–Q2 (SJR/JCR vary; check exact category)",
            "$0 Subscription",
            "C&G accept: ~91d (~3 mo)\nMAGMA 1st dec: ~30d\nSkeletal Rad accept: ~3 mo",
            "Computers & Graphics (Q2, ~91d accept) fits STL mesh/3D QA very well; IJCARS & MBEC fit clinical knee 3D workflows.",
        ],
    ]
    add_styled_table(doc, t2_headers, t2_rows, t2_widths)

    # Section 4: Traps to Avoid
    add_section_heading(doc, "3. Traps & Red-Flag Journals to AVOID")
    add_body_p(
        doc,
        "Many students submit to these journals based on outdated blogs and lose either their degree credit (delisting) or $2,000+ in unexpected APC bills.",
    )

    t3_headers = ["Journal / Platform", "Issue Category", "Verified Status / Fee Warning"]
    t3_widths = [2.15, 1.45, 3.40]
    t3_rows = [
        [
            "Computers in Biology and Medicine (Elsevier)",
            "DELISTED (WoS)",
            "Removed / discontinued from Clarivate Web of Science Core Collection on Nov 17, 2025 (only Scopus remains; papers after Vol. 172 are not WoS-indexed).",
        ],
        [
            "Alexandria Engineering Journal (Elsevier)",
            "ON HOLD / DELISTED + PAID APC",
            "Placed 'On Hold' by Clarivate WoS, discontinued from Scopus in mid-2026, and charges ~$2,300–$2,470 APC.",
        ],
        [
            "Neural Computing and Applications (Springer)",
            "AVOID (WoS Flags)",
            "Faces Clarivate delisting/audit flags in indexing trackers despite Scopus inclusion.",
        ],
        [
            "Multimedia Tools and Applications (Springer)",
            "AVOID (Very Slow + Scrutiny)",
            "$0 subscription (SJR Q1 Media Tech / Q2 CS), BUT review takes 5–12 months (300+ days) and faces high-volume database scrutiny.",
        ],
        [
            "IEEE Access · Scientific Reports · PLOS ONE · Frontiers · MDPI (Diagnostics, Sensors, Bioengineering) · BMC Medical Imaging · BioMedical Eng OnLine · Heliyon · Informatics in Medicine Unlocked",
            "PAID APC TRAPS",
            "Gold Open Access — NOT free. Mandatory APCs range from ~$1,995 to ~$3,290+ (Heliyon also suffered prior WoS hold & mass retractions).",
        ],
        [
            "IEEE Signal Processing Letters (SPL)",
            "MANDATORY FEES + LENGTH LIMIT",
            "Fast review (~3–6 wk), BUT strict ~4–5 page limit and mandatory IEEE SPS publication/page charges upon submission.",
        ],
        [
            "JOSS · MELBA",
            "NO WoS/JCR Q1 QUARTILE",
            "Truly $0 Diamond OA, BUT JOSS is not indexed in Web of Science (no Q1/Q2 rank) and MELBA lacks established WoS/Scopus Q1 status.",
        ],
    ]
    add_styled_table(
        doc,
        t3_headers,
        t3_rows,
        t3_widths,
        header_hex="7F1D1D",
        zebra_hex="FEF2F2",
        highlight_free=False,
    )

    # Section 5: Action Plan
    add_section_heading(doc, "4. Recommended Submission Order & Pre-Upload Checklist")
    add_callout_box(
        doc,
        "Recommended Action Plan for Team G-1406",
        [
            "1st Pick (Fastest Free Q1 + Best Scope Match): Visual Computing for Industry, Biomedicine, and Art (VCIBA) — confirm on vciba.springeropen.com that China Graphics Society APC sponsorship remains active on the day of submission.",
            "2nd Pick (Both WoS JCR Q1 & Scopus SJR Q1 + $0): Journal of Medical Systems (Springer) [auditability/QA framing] OR Measurement (Elsevier) [3D geometric & volumetric metrology framing].",
            "3rd Pick (Pragmatic Acceptance Odds + $0): Biomedical Signal Processing and Control (Elsevier) [if SJR Q1 suffices] OR Computerized Medical Imaging and Graphics (CMIG, Elsevier) [if WoS JCR Q1 in Radiology is needed].",
            "Day-of-Submission Check: Always verify the journal's ISSN on mjl.clarivate.com (ensure NOT 'On Hold') and Scimago/Scopus before uploading.",
            "Manuscript Prep: Before submitting anywhere new, restore full Title, Authors, KMIT affiliation, and References [1]-[12] onto the V4 Turnitin-passing prose (V5), remove '(RTX 4060)' inside Figure 1 box 2, and formally withdraw SADH-D-26-05333 if switching away from Sadhana.",
        ],
        fill_hex="ECFDF5",
        border_hex="065F46",
    )

    doc.save(OUT_DOCX)
    print(f"Created: {OUT_DOCX} ({OUT_DOCX.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build_doc()
