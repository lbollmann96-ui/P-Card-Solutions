"""
Builds the PDF audit report with ReportLab.
Pure Python - no browser needed, so the site runs on any host.
"""
from datetime import datetime
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate
from reportlab.platypus import Spacer, Table, TableStyle

APP_DIR = Path(__file__).parent
BRAND = "P-Card Solutions"
TAGLINE = "AUDITING &amp; CONSULTING"

NAVY = colors.HexColor("#0b2545")
INK = colors.HexColor("#14213d")
MUTED = colors.HexColor("#5b6b82")
LINE = colors.HexColor("#e2e8f0")
GREEN = colors.HexColor("#1e7a4c")
RED = colors.HexColor("#b3261e")
AMBER = colors.HexColor("#a86a00")
FAIL_BG = colors.HexColor("#fff8f7")
TIER_COLOR = {"pass": GREEN, "partial": AMBER, "fail": RED}

DISCLAIMER = (
    "This report was produced by an automated review to help with "
    "monthly P-Card reconciliation. It is not an official audit "
    "determination. Confirm every finding against the source "
    "documents and your agency's P-Card policy."
)


def find_asset(name):
    """Find a bundled file in static/, templates/, or next to app.py."""
    for d in (APP_DIR / "static", APP_DIR / "templates", APP_DIR):
        p = d / name
        if p.is_file():
            return p
    return None


def _style(name, **kw):
    base = dict(fontName="Helvetica", fontSize=9.5,
                leading=12.5, textColor=INK)
    base.update(kw)
    return ParagraphStyle(name, **base)


S_BRAND = _style("brand", fontName="Helvetica-Bold",
                 fontSize=15, leading=18, textColor=NAVY)
S_TAG = _style("tag", fontSize=7.5, leading=10, textColor=MUTED)
S_DOC = _style("doc", fontSize=8.5, leading=11,
               textColor=MUTED, alignment=TA_RIGHT)
S_TITLE = _style("title", fontName="Helvetica-Bold",
                 fontSize=18, leading=22, textColor=NAVY)
S_META = _style("meta", fontSize=8.5, leading=11, textColor=MUTED)
S_TH = _style("th", fontName="Helvetica-Bold",
              fontSize=7.5, leading=9, textColor=MUTED)
S_CODE = _style("code", fontName="Helvetica-Bold", textColor=NAVY)
S_ITEM = _style("item", fontName="Helvetica-Bold", textColor=NAVY)
S_CRIT = _style("crit", fontSize=8, leading=10.5, textColor=MUTED)
S_NOTE = _style("note", fontSize=9, leading=12)
S_FOOT = _style("foot", fontSize=7.5, leading=10, textColor=MUTED)
S_BIG = _style("big", leading=24)
S_PCT = _style("pct", leading=28)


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
    left = f"{BRAND}  |  Compliance Audit Report"
    canvas.drawString(0.6 * inch, 0.45 * inch, left)
    right_x = letter[0] - 0.6 * inch
    canvas.drawRightString(right_x, 0.45 * inch, f"Page {doc.page}")
    canvas.restoreState()


def _header(width):
    logo_path = find_asset("logo.png")
    logo = ""
    if logo_path:
        logo = Image(str(logo_path),
                     width=0.55 * inch, height=0.43 * inch)
    brand = [Paragraph(BRAND, S_BRAND), Paragraph(TAGLINE, S_TAG)]
    doc_text = (
        "<b><font color='#0b2545' size='11'>"
        "Compliance Audit Report</font></b><br/>"
        "South Carolina P-Card reconciliation"
    )
    doc_type = Paragraph(doc_text, S_DOC)
    widths = [0.7 * inch, 2.6 * inch, width - 3.3 * inch]
    head = Table([[logo, brand, doc_type]], colWidths=widths)
    head.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("LINEBELOW", (0, 0), (-1, 0), 1.5, NAVY),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    return head


def _stat_box(n, label, color=NAVY):
    hexval = color.hexval()
    num = f"<font size='20' color='{hexval}'><b>{n}</b></font>"
    return [Paragraph(num, S_BIG), Paragraph(label, S_META)]


def _summary(summary, width):
    total = summary.get("total", 0)
    passed = summary.get("compliant_count", 0)
    failed = total - passed
    tier_color = TIER_COLOR.get(summary.get("tier"), RED)
    pct = summary.get("pct", 0)
    pct_text = f"<font size='24' color='#ffffff'><b>{pct}%</b></font>"
    label = "<font color='#ffffff'>Overall compliance</font>"
    score = [Paragraph(pct_text, S_PCT), Paragraph(label, S_META)]
    gap = 0.12 * inch
    w = (width - 2.0 * inch - 3 * gap) / 3
    fail_color = RED if failed else NAVY
    row = [
        score, "",
        _stat_box(passed, "Checks passed", GREEN), "",
        _stat_box(failed, "Checks failed", fail_color), "",
        _stat_box(total, "Total checks"),
    ]
    widths = [2.0 * inch, gap, w, gap, w, gap, w]
    summ = Table([row], colWidths=widths)
    summ.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), tier_color),
        ("BOX", (2, 0), (2, 0), 0.75, LINE),
        ("BOX", (4, 0), (4, 0), 0.75, LINE),
        ("BOX", (6, 0), (6, 0), 0.75, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("LEFTPADDING", (1, 0), (1, 0), 0),
        ("LEFTPADDING", (3, 0), (3, 0), 0),
        ("LEFTPADDING", (5, 0), (5, 0), 0),
    ]))
    return summ


def _checklist(items, width):
    rows = [[
        Paragraph("#", S_TH),
        Paragraph("CHECK", S_TH),
        Paragraph("RESULT", S_TH),
        Paragraph("FINDINGS", S_TH),
    ]]
    fail_rows = []
    for i, it in enumerate(items, start=1):
        status = it.get("compliant")
        ok = status == "Y"
        if status == "N/A":
            color, word = MUTED.hexval(), "N/A"
        else:
            if not ok:
                fail_rows.append(i)
            color = GREEN.hexval() if ok else RED.hexval()
            word = "Pass" if ok else "Fail"
        result = Paragraph(f"<font color='{color}'><b>{word}</b></font>",
                           S_NOTE)
        code = Paragraph(escape(str(it.get("id", ""))), S_CODE)
        check = [
            Paragraph(escape(str(it.get("item", ""))), S_ITEM),
            Spacer(1, 2),
            Paragraph(escape(str(it.get("criteria", ""))), S_CRIT),
        ]
        notes = Paragraph(escape(str(it.get("notes", ""))), S_NOTE)
        rows.append([code, check, result, notes])
    widths = [0.45 * inch, 2.45 * inch, 0.65 * inch,
              width - 3.55 * inch]
    table = Table(rows, colWidths=widths, repeatRows=1)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 1.2, NAVY),
        ("LINEBELOW", (0, 1), (-1, -1), 0.5, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]
    for r in fail_rows:
        style.append(("BACKGROUND", (0, r), (-1, r), FAIL_BG))
    table.setStyle(TableStyle(style))
    return table


def render_report_pdf(items, summary, out_path,
                      files=None, generated=None):
    width = letter[0] - 1.2 * inch
    story = [
        _header(width),
        Spacer(1, 18),
        Paragraph("P-Card Reconciliation Audit", S_TITLE),
        Spacer(1, 3),
    ]

    meta = f"Generated {_fmt_date(generated)}"
    if files:
        shown = ", ".join(escape(f) for f in files[:6])
        if len(files) > 6:
            shown += f" and {len(files) - 6} more"
        meta += f"  &middot;  Files reviewed: {shown}"
    story += [Paragraph(meta, S_META), Spacer(1, 14)]

    if summary.get("total", 0):
        story += [_summary(summary, width), Spacer(1, 18)]

    story += [_checklist(items, width), Spacer(1, 18)]

    year = datetime.utcnow().year
    foot = f"{DISCLAIMER} &copy; {year} {BRAND}"
    story.append(Paragraph(foot, S_FOOT))

    doc = SimpleDocTemplate(
        str(out_path), pagesize=letter,
        leftMargin=0.6 * inch, rightMargin=0.6 * inch,
        topMargin=0.55 * inch, bottomMargin=0.75 * inch,
        title="P-Card Compliance Audit Report", author=BRAND,
    )
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out_path
