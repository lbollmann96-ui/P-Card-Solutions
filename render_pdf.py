"""
Builds the PDF review report with ReportLab.
Pure Python - no browser needed, so the site runs on any host.
"""
from datetime import datetime
from html import escape
from pathlib import Path

from reportlab.graphics.shapes import Circle, Drawing, String, Wedge
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import KeepTogether, Paragraph
from reportlab.platypus import SimpleDocTemplate, Spacer
from reportlab.platypus import Table, TableStyle

APP_DIR = Path(__file__).parent
BRAND = "P-CARD SOLUTIONS"
TAGLINE = "AUDITING & CONSULTING"
CONTACT = "pcardsolutions@outlook.com"
SITE = "p-card-solutions.onrender.com"

NAVY = colors.HexColor("#0b2545")
NAVY2 = colors.HexColor("#154a8a")
INK = colors.HexColor("#14213d")
MUTED = colors.HexColor("#5b6b82")
FAINT = colors.HexColor("#8a96a8")
LINE = colors.HexColor("#e2e8f0")
SOFT = colors.HexColor("#f5f7fa")
BLUE = colors.HexColor("#1a6fd1")
SKY = colors.HexColor("#9cc3f0")
GREEN = colors.HexColor("#1e7a4c")
GREEN_BG = colors.HexColor("#e3f3ea")
RED = colors.HexColor("#b3261e")
RED_BG = colors.HexColor("#fbe6e4")
RED_ROW = colors.HexColor("#fff7f6")
AMBER = colors.HexColor("#a86a00")
GREY_BG = colors.HexColor("#eef1f5")
GOLD = colors.HexColor("#e5b746")
TIER_COLOR = {"pass": GREEN, "partial": AMBER, "fail": RED}
VERDICT = {"pass": "Fully compliant",
           "partial": "Exceptions noted",
           "fail": "Material exceptions"}

DISCLAIMER = (
    "This report was produced by an automated review to support "
    "monthly P-Card reconciliation. It supports, but does not "
    "replace, professional judgment and is not an official audit "
    "determination. Verify each finding against the source "
    "documents and your agency's purchasing card policy."
)

PAGE_W, PAGE_H = letter
MARGIN = 0.6 * inch
HEADER_H = 0.95 * inch


def find_asset(name):
    """Find a bundled file in static/, templates/, or next to app.py."""
    for d in (APP_DIR / "static", APP_DIR / "templates", APP_DIR):
        p = d / name
        if p.is_file():
            return p
    return None


def _style(name, **kw):
    if "parent" in kw:
        return ParagraphStyle(name, **kw)
    base = dict(fontName="Helvetica", fontSize=9.5,
                leading=12.5, textColor=INK)
    base.update(kw)
    return ParagraphStyle(name, **base)


S_TITLE = _style("title", fontName="Helvetica-Bold",
                 fontSize=20, leading=24, textColor=NAVY)
S_META = _style("meta", fontSize=8.8, leading=12, textColor=MUTED)
S_H2 = _style("h2", fontName="Helvetica-Bold", fontSize=12,
              leading=15, textColor=NAVY)
S_TH = _style("th", fontName="Helvetica-Bold", fontSize=7.3,
              leading=9, textColor=MUTED)
S_CODE = _style("code", fontName="Helvetica-Bold", textColor=NAVY)
S_ITEM = _style("item", fontName="Helvetica-Bold", textColor=NAVY)
S_CRIT = _style("crit", fontSize=7.9, leading=10.3, textColor=MUTED)
S_NOTE = _style("note", fontSize=8.8, leading=11.8)
S_PILL = _style("pill", fontName="Helvetica-Bold", fontSize=7.2,
                leading=9.5, alignment=1)
S_STAT_N = _style("statn", fontName="Helvetica-Bold", fontSize=20,
                  leading=23)
S_STAT_L = _style("statl", fontSize=8, leading=10, textColor=MUTED)
S_VERDICT = _style("verdict", fontName="Helvetica-Bold",
                   fontSize=14, leading=17)
S_SMALL = _style("small", fontSize=8.3, leading=11, textColor=MUTED)
S_EXC = _style("exc", fontSize=8.8, leading=12, textColor=INK)
S_CTA_H = _style("ctah", fontName="Helvetica-Bold", fontSize=13,
                 leading=16, textColor=colors.white)
S_CTA = _style("cta", fontSize=9, leading=12.5,
               textColor=colors.HexColor("#d4e1f2"))
S_CTA_B = _style("ctab", fontName="Helvetica-Bold", fontSize=9.5,
                 leading=13, textColor=colors.white)
S_DISC = _style("disc", fontSize=7.4, leading=10, textColor=FAINT)


def _fmt_date(iso):
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        dt = datetime.now()
    return dt.strftime("%B %d, %Y").replace(" 0", " ")


def _limit(n):
    n = float(n)
    return f"${n:,.0f}" if n == int(n) else f"${n:,.2f}"


# --------------------------------------------------------------------------
# Page furniture: header band (page 1), slim header (later pages),
# footer with "Page X of Y" on every page.
# --------------------------------------------------------------------------

def _logo(c, x, y, s=1.0):
    """Draw the credit-card-with-check mark. (x, y) = bottom left."""
    w, h = 40 * s, 26 * s
    c.setFillColor(BLUE)
    c.roundRect(x, y, w, h, 4 * s, stroke=0, fill=1)
    c.setFillColor(NAVY2)
    c.roundRect(x, y, w, h * 0.45, 4 * s, stroke=0, fill=1)
    c.rect(x, y + h * 0.3, w, h * 0.15, stroke=0, fill=1)
    c.setFillColor(GOLD)
    c.roundRect(x + 5 * s, y + 13 * s, 7 * s, 6 * s, 1.2 * s,
                stroke=0, fill=1)
    c.setFillColor(colors.white)
    for i in range(4):
        c.roundRect(x + (5 + i * 7.5) * s, y + 6.5 * s, 5.5 * s,
                    1.6 * s, 0.8 * s, stroke=0, fill=1)
    cx, cy, r = x + w - 1 * s, y + 1 * s, 7.5 * s
    c.setFillColor(colors.white)
    c.circle(cx, cy, r + 1.8 * s, stroke=0, fill=1)
    c.setFillColor(colors.HexColor("#1e8a56"))
    c.circle(cx, cy, r, stroke=0, fill=1)
    c.setStrokeColor(colors.white)
    c.setLineWidth(2 * s)
    c.setLineCap(1)
    c.setLineJoin(1)
    p = c.beginPath()
    p.moveTo(cx - 3.6 * s, cy + 0.1 * s)
    p.lineTo(cx - 1 * s, cy - 2.5 * s)
    p.lineTo(cx + 3.8 * s, cy + 2.6 * s)
    c.drawPath(p, stroke=1, fill=0)


def _first_page(c, doc):
    c.saveState()
    top = PAGE_H
    c.setFillColor(NAVY)
    c.rect(0, top - HEADER_H, PAGE_W, HEADER_H, stroke=0, fill=1)
    c.setFillColor(NAVY2)
    c.rect(0, top - HEADER_H, PAGE_W, 3, stroke=0, fill=1)
    _logo(c, MARGIN, top - 0.66 * inch, 1.05)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 17)
    c.drawString(MARGIN + 54, top - 0.43 * inch, BRAND)
    c.setFillColor(SKY)
    c.setFont("Helvetica-Bold", 7)
    c.drawString(MARGIN + 55, top - 0.58 * inch,
                 " ".join(TAGLINE))
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(PAGE_W - MARGIN, top - 0.43 * inch,
                      "Compliance Review Report")
    c.setFillColor(SKY)
    c.setFont("Helvetica", 8.5)
    c.drawRightString(PAGE_W - MARGIN, top - 0.59 * inch,
                      doc.report_date)
    c.restoreState()


def _later_page(c, doc):
    c.saveState()
    y = PAGE_H - 0.45 * inch
    _logo(c, MARGIN, y - 9, 0.6)
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(MARGIN + 32, y - 2, BRAND)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8)
    c.drawRightString(PAGE_W - MARGIN, y - 2,
                      "Compliance Review Report (continued)")
    c.setStrokeColor(LINE)
    c.setLineWidth(0.8)
    c.line(MARGIN, y - 14, PAGE_W - MARGIN, y - 14)
    c.restoreState()


class _NumberedCanvas(rl_canvas.Canvas):
    """Adds 'Page X of Y' and the footer once all pages are known."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._saved = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self._footer(total)
            super().showPage()
        super().save()

    def _footer(self, total):
        y = 0.42 * inch
        self.setStrokeColor(LINE)
        self.setLineWidth(0.8)
        self.line(MARGIN, y + 12, PAGE_W - MARGIN, y + 12)
        self.setFont("Helvetica", 7.5)
        self.setFillColor(MUTED)
        self.drawString(MARGIN, y,
                        f"P-Card Solutions  |  {CONTACT}  |  "
                        f"Free reviews at {SITE}")
        self.drawRightString(PAGE_W - MARGIN, y,
                             f"Page {self._pageNumber} of {total}")


# --------------------------------------------------------------------------
# Body blocks
# --------------------------------------------------------------------------

def _gauge(pct, color):
    size = 92
    d = Drawing(size, size)
    cx = cy = size / 2
    d.add(Circle(cx, cy, 44, fillColor=GREY_BG, strokeColor=None))
    if pct > 0:
        ang = 360 * min(pct, 100) / 100
        d.add(Wedge(cx, cy, 44, 90 - ang, 90, fillColor=color,
                    strokeColor=None))
    d.add(Circle(cx, cy, 34, fillColor=colors.white,
                 strokeColor=None))
    d.add(String(cx, cy - 3, f"{pct}%", textAnchor="middle",
                 fontName="Helvetica-Bold", fontSize=20,
                 fillColor=NAVY))
    d.add(String(cx, cy - 16, "compliance", textAnchor="middle",
                 fontName="Helvetica", fontSize=7, fillColor=MUTED))
    return d


def _stat(n, label, color):
    st = _style("sn" + label, parent=S_STAT_N, textColor=color)
    return [Paragraph(str(n), st), Paragraph(label, S_STAT_L)]


def _summary(items, summary, width):
    tier = summary.get("tier", "partial")
    color = TIER_COLOR.get(tier, AMBER)
    pct = int(summary.get("pct", 0) or 0)
    passed = summary.get("compliant_count", 0)
    total = summary.get("total", 0)
    failed = total - passed
    na = sum(1 for i in items if i.get("compliant") == "N/A")

    vstyle = _style("v", parent=S_VERDICT, textColor=color)
    left = Table(
        [[_gauge(pct, color),
          [Paragraph(VERDICT.get(tier, "Exceptions noted"), vstyle),
           Spacer(1, 3),
           Paragraph(f"{passed} of {total} control tests passed",
                     S_SMALL)]]],
        colWidths=[100, None])
    left.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))

    stats = Table(
        [[_stat(passed, "Tests passed", GREEN),
          _stat(failed, "Exceptions", RED if failed else NAVY),
          _stat(na, "Not applicable", MUTED)]],
        colWidths=[None] * 3)
    stats.setStyle(TableStyle([
        ("BOX", (0, 0), (0, 0), 0.8, LINE),
        ("BOX", (1, 0), (1, 0), 0.8, LINE),
        ("BOX", (2, 0), (2, 0), 0.8, LINE),
        ("BACKGROUND", (1, 0), (1, 0), RED_BG if failed else SOFT),
        ("BACKGROUND", (0, 0), (0, 0), GREEN_BG),
        ("BACKGROUND", (2, 0), (2, 0), SOFT),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ]))

    outer = Table([[left, "", stats]],
                  colWidths=[width * 0.46, width * 0.03,
                             width * 0.51])
    outer.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    return outer


def _exceptions(items, width):
    fails = [i for i in items if i.get("compliant") == "N"]
    if not fails:
        box = Table([[Paragraph(
            "<b>No exceptions found.</b> Every applicable control "
            "test passed for this packet.",
            _style("ok", parent=S_EXC, textColor=GREEN))]],
            colWidths=[width])
        box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), GREEN_BG),
            ("LEFTPADDING", (0, 0), (-1, -1), 14),
            ("TOPPADDING", (0, 0), (-1, -1), 10),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ]))
        return [box]
    rows = [[Paragraph(
        f"Exceptions requiring attention ({len(fails)})",
        _style("eh", parent=S_H2, textColor=RED))]]
    for i in fails:
        rows.append([Paragraph(
            f"<b>{escape(str(i.get('id', '')))} - "
            f"{escape(str(i.get('item', '')))}:</b> "
            f"{escape(str(i.get('notes', '')))}", S_EXC)])
    box = Table(rows, colWidths=[width])
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), RED_ROW),
        ("LINEBEFORE", (0, 0), (0, -1), 3, RED),
        ("LEFTPADDING", (0, 0), (-1, -1), 14),
        ("RIGHTPADDING", (0, 0), (-1, -1), 14),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, 0), 11),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 11),
    ]))
    return [box]


def _pill(status):
    if status == "Y":
        return "PASS", GREEN, GREEN_BG
    if status == "N/A":
        return "N/A", MUTED, GREY_BG
    return "EXCEPTION", RED, RED_BG


def _checklist(items, width):
    widths = [0.45 * inch, 2.3 * inch, 1.0 * inch]
    widths.append(width - sum(widths))
    rows = [[Paragraph("REF.", S_TH),
             Paragraph("CONTROL TEST", S_TH),
             Paragraph("RESULT", _style("thc", parent=S_TH,
                                        alignment=1)),
             Paragraph("FINDING", S_TH)]]
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, 0), SOFT),
        ("LINEBELOW", (0, 0), (-1, 0), 1.2, NAVY),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ]
    for n, it in enumerate(items, start=1):
        word, fg, bg = _pill(it.get("compliant"))
        pill = Table([[Paragraph(word, _style(
            "p" + word, parent=S_PILL, textColor=fg))]],
            colWidths=[widths[2] - 14])
        pill.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), bg),
            ("ROUNDEDCORNERS", [6, 6, 6, 6]),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 2),
            ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ]))
        rows.append([
            Paragraph(escape(str(it.get("id", ""))), S_CODE),
            [Paragraph(escape(str(it.get("item", ""))), S_ITEM),
             Spacer(1, 2),
             Paragraph(escape(str(it.get("criteria", ""))), S_CRIT)],
            pill,
            Paragraph(escape(str(it.get("notes", ""))), S_NOTE),
        ])
        style.append(("LINEBELOW", (0, n), (-1, n), 0.6, LINE))
        if it.get("compliant") == "N":
            style.append(("BACKGROUND", (0, n), (-1, n), RED_ROW))
            style.append(("LINEBEFORE", (0, n), (0, n), 2.5, RED))
    t = Table(rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle(style))
    return t


def _cta(failed, width):
    if failed:
        head = "Need help resolving these exceptions?"
        body = ("P-Card Solutions works through each finding with "
                "you, corrects the packet and strengthens the "
                "controls behind it.")
    else:
        head = "Keep every reconciliation this clean."
        body = ("A program audit or cardholder training session "
                "helps every cardholder reconcile cleanly, month "
                "after month.")
    services = ("Program audits  |  Policy &amp; procedure writing  |"
                "  Cardholder &amp; approver training  |  "
                "Reconciliation cleanup")
    box = Table([
        [Paragraph(head, S_CTA_H)],
        [Paragraph(body, S_CTA)],
        [Paragraph(services, _style("svc", parent=S_CTA,
                                    textColor=SKY, fontSize=8.3))],
        [Paragraph(f"Free initial consultation: {CONTACT}",
                   S_CTA_B)],
    ], colWidths=[width])
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("LINEBEFORE", (0, 0), (0, -1), 4, BLUE),
        ("LEFTPADDING", (0, 0), (-1, -1), 18),
        ("RIGHTPADDING", (0, 0), (-1, -1), 18),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, 0), 14),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 14),
        ("TOPPADDING", (0, -1), (-1, -1), 8),
    ]))
    return KeepTogether([box])


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

def render_report_pdf(items, summary, out_path, files=None,
                      generated=None, state=None, pages=None):
    files = files or []
    state = state or {}
    width = PAGE_W - 2 * MARGIN

    doc = SimpleDocTemplate(
        str(out_path), pagesize=letter,
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=0.85 * inch,
        bottomMargin=0.8 * inch,
        title="P-Card Compliance Review Report",
        author="P-Card Solutions")
    doc.report_date = _fmt_date(generated)

    meta = []
    if state.get("name"):
        rule = ("" if state.get("specific", True)
                else " (general rules)")
        lim = ""
        if state.get("stl"):
            lim = f" | Transaction limit {_limit(state['stl'])}"
            if state.get("custom_stl"):
                lim += " (entered by user)"
        meta.append(f"{escape(state['name'])} policy{rule}{lim}")
    if files:
        names = ", ".join(escape(str(f)) for f in files)
        meta.append(f"Files reviewed: {names}")
    if pages:
        meta.append(f"{pages} page{'s' if pages != 1 else ''}")

    failed = sum(1 for i in items if i.get("compliant") == "N")
    story = [
        Spacer(1, HEADER_H - 0.85 * inch + 0.3 * inch),
        Paragraph("P-Card Reconciliation Review", S_TITLE),
        Spacer(1, 4),
        Paragraph(" | ".join(meta) or "Monthly reconciliation packet",
                  S_META),
        Spacer(1, 16),
        _summary(items, summary, width),
        Spacer(1, 16),
    ]
    story += _exceptions(items, width)
    story += [
        Spacer(1, 18),
        Paragraph("Control test results", S_H2),
        Spacer(1, 8),
        _checklist(items, width),
        Spacer(1, 18),
        _cta(failed, width),
        Spacer(1, 12),
    ]
    if state.get("basis"):
        story.append(Paragraph(
            "Policy basis: " + escape(state["basis"]), S_DISC))
        story.append(Spacer(1, 4))
    story.append(Paragraph(DISCLAIMER, S_DISC))

    def later(c, d):
        _later_page(c, d)

    doc.build(story, onFirstPage=_first_page, onLaterPages=later,
              canvasmaker=_NumberedCanvas)
    return out_path
