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
    doc_type = Paragraph("<b><font color='#0b2545' size='11'>Compliance Audit
