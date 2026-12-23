"""
Builds the PDF audit report with ReportLab (pure Python - no browser needed,
so the site runs on any host).
"""
from datetime import datetime
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

APP_DIR = Path(__file__).parent
BRAND = "P-Card Solutions"
TAGLINE = "AUDITING &amp; CONSULTING"

NAVY = colors.HexColor("#0b2545")
INK = colors.HexColor("#14213d")
MUTED = colors.HexColor("#5b6b82")
LINE = colors.HexColor("#e2e8f0")
GREEN = colors.HexColor("#1e7a4c")
GREEN_SOFT = colors.HexColor("#e3f3ea")
RED = colors.HexColor("#b3261e")
RED_SOFT = colors.HexColor("#fbe6e4")
AMBER = colors.HexColor("#a86a00")
TIER_COLOR = {"pass": GREEN, "partial": AMBER, "fail": RED}


def find_asset(name):
    """Find a bundled file whether it sits in static/, templates/, or loose
    next to app.py."""
    for d in (APP_DIR / "static", APP_DIR / "templates", APP_DIR):
        p = d / name
        if p.is_file():
            return p
    return None


def _style(name, **kw):
    base = dict(fontName="Helvetica", fontSize=9.5, leading=12.5, textColor=INK)
    base.update(kw)
    return ParagraphStyle(name, **base)


S_BRAND = _style("brand", fontName="Helvetica-Bold", fontSize=15, leading=18, textColor=NAVY)
S_TAG = _style("tag", fontSize=7.5, leading=10, textColor=MUTED)
S_DOC = _style("doc", fontSize=8.5, leading=11, textColor=MUTED, alignment=TA_RIGHT)
S_TITLE = _style("title", fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=NAVY)
S_META = _style("meta", fontSize=8.5, leading=11, textColor=MUTED)
S_TH = _style("th", fontName="Helvetica-Bold", fontSize=7.5, leading=9, textColor=MUTED)
S_CODE = _style("code", fontName="Helvetica-Bold", textColor=NAVY)
S_ITEM = _style("item", fontName="Helvetica-Bold", textColor=NAVY)
S_CRIT = _style("crit", fontSize=8, leading=10.5, textColor=MUTED)
S_NOTE = _style("note", fontSize=9, leading=12)
S_FOOT = _style("foot", fontSize=7.5, leading=10, textColor=MUTED)


def _fmt_date(iso):
    try:
        d = datetime.fromisoformat(iso)
    except Exception:
        d = datetime.utcnow()
    return f"{d:%B} {d.day}, {d.year}"


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(0.6 * inch, 0.45 * inch, f"{BRAND}  |  Compliance Audit Report")
    canvas.drawRightString(letter[0] - 0.6 * inch, 0.45 * inch, f"Page {doc.page}")
    canvas.restoreState()


def render_report_pdf(items, summary, out_path, files=None, generated=None):
    width = letter[0] - 1.2 * inch
    story = []

    # Header: logo + brand on the left, document type on the right
    logo_path = find_asset("logo.png")
    logo = Image(str(logo_path), width=0.55 * inch, height=0.43 * inch) if logo_path else ""
    brand = [Paragraph(BRAND, S_BRAND), Paragraph(TAGLINE, S_TAG)]
    doc_type = Paragraph("<b><font color='#0b2545' size='11'>Compliance Audit Report</font></b><br/>South Carolina P-Card reconciliation", S_DOC)
    head = Table([[logo, brand, doc_type]], colWidths=[0.7 * inch, 2.6 * inch, width - 3.3 * inch])
    head.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("LINEBELOW", (0, 0), (-1, 0), 1.5, NAVY),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story += [head, Spacer(1, 18), Paragraph("P-Card Reconciliation Audit", S_TITLE), Spacer(1, 3)]

    meta = f"Generated {_fmt_date(generated)}"
    if files:
        shown = ", ".join(escape(f) for f in files[:6])
        if len(files) > 6:
            shown += f" and {len(files) - 6} more"
        meta += f"  &middot;  Files reviewed: {shown}"
    story += [Paragraph(meta, S_META), Spacer(1, 14)]

    # Summary boxes
    total = summary.get("total", 0)
    passed = summary.get("compliant_count", 0)
    if total:
        tier_color = TIER_COLOR.get(summary.get("tier"), RED)
        def box(n, label, color=NAVY):
            return [Paragraph(f"<font size='20' color='{color.hexval()}'><b>{n}</b></font>", _style("n", leading=24)),
                    Paragraph(label, S_META)]
        score = [Paragraph(f"<font size='24' color='#ffffff'><b>{summary.get('pct', 0)}%</b></font>", _style("p", leading=28)),
                 Paragraph("<font color='#ffffff'>Overall compliance</font>", S_META)]
        gap = 0.12 * inch
        w = (width - 2.0 * inch - 3 * gap) / 3
        summ = Table([[score, "", box(passed, "Checks passed", GREEN), "", box(total - passed, "Checks failed", RED if total - passed else NAVY), "", box(total, "Total checks")]],
                     colWidths=[2.0 * inch, gap, w, gap, w, gap, w])
        summ.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, 0), tier_color),
            ("BOX", (2, 0), (2, 0), 0.75, LINE), ("BOX", (4, 0), (4, 0), 0.75, LINE), ("BOX", (6, 0), (6, 0), 0.75, LINE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ("LEFTPADDING", (1, 0), (1, 0), 0), ("LEFTPADDING", (3, 0), (3, 0), 0), ("LEFTPADDING", (5, 0), (5, 0), 0),
        ]))
        story += [summ, Spacer(1, 18)]

    # Checklist
    rows = [[Paragraph("#", S_TH), Paragraph("CHECK", S_TH), Paragraph("RESULT", S_TH), Paragraph("FINDINGS", S_TH)]]
    fail_rows = []
    for i, it in enumerate(items, start=1):
        ok = it.get("compliant") == "Y"
        if not ok:
            fail_rows.append(i)
        result = Paragraph(f"<font color='{GREEN.hexval() if ok else RED.hexval()}'><b>{'Pass' if ok else 'Fail'}</b></font>", S_NOTE)
        rows.append([
            Paragraph(escape(str(it.get("id", ""))), S_CODE),
            [Paragraph(escape(str(it.get("item", ""))), S_ITEM), Spacer(1, 2), Paragraph(escape(str(it.get("criteria", ""))), S_CRIT)],
            result,
            Paragraph(escape(str(it.get("notes", ""))), S_NOTE),
        ])
    table = Table(rows, colWidths=[0.45 * inch, 2.45 * inch, 0.65 * inch, width - 3.55 * inch], repeatRows=1)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 1.2, NAVY),
        ("LINEBELOW", (0, 1), (-1, -1), 0.5, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]
    for r in fail_rows:
        style.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#fff8f7")))
    table.setStyle(TableStyle(style))
    story += [table, Spacer(1, 18)]

    story.append(Paragraph(
        "This report was produced by an automated review to help with monthly P-Card reconciliation. It is not an "
        "official audit determination. Confirm every finding against the source documents and your agency's P-Card policy. "
        f"&copy; {datetime.utcnow().year} {BRAND}", S_FOOT))

    doc = SimpleDocTemplate(str(out_path), pagesize=letter, leftMargin=0.6 * inch, rightMargin=0.6 * inch,
                            topMargin=0.55 * inch, bottomMargin=0.75 * inch,
                            title="P-Card Compliance Audit Report", author=BRAND)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out_path
