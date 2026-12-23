"""
Server-side PDF rendering for the audit report, using Playwright's native
page.pdf() (a real browser printing its own page).

The report has its own print styling below, so it doesn't depend on the
website's stylesheet.
"""
import base64
from datetime import datetime
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

APP_DIR = Path(__file__).parent
BRAND = "P-Card Solutions"
TAGLINE = "Auditing &amp; Consulting"


def find_asset(name):
    """Find a bundled file whether it sits in static/, templates/, or loose
    next to app.py (GitHub uploads often flatten the folders)."""
    for d in (APP_DIR / "static", APP_DIR / "templates", APP_DIR):
        p = d / name
        if p.is_file():
            return p
    return None


_logo_path = find_asset("logo.png")
_LOGO_B64 = base64.b64encode(_logo_path.read_bytes()).decode("ascii") if _logo_path else ""

REPORT_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
* { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: 'Inter', Arial, sans-serif; color: #14213d; margin: 0; font-size: 10.5pt; line-height: 1.45; }
.head { display: flex; align-items: center; justify-content: space-between; padding-bottom: 14px; border-bottom: 2px solid #0b2545; }
.brand { display: flex; align-items: center; gap: 12px; }
.brand img { width: 46px; height: auto; border-radius: 6px; }
.brand .name { font-size: 15pt; font-weight: 700; letter-spacing: -0.01em; color: #0b2545; }
.brand .tag { font-size: 8pt; letter-spacing: 0.12em; text-transform: uppercase; color: #5b6b82; margin-top: 1px; }
.doc-type { text-align: right; font-size: 8.5pt; color: #5b6b82; }
.doc-type b { display: block; font-size: 11pt; color: #0b2545; }
h1 { font-size: 17pt; margin: 22px 0 4px; color: #0b2545; letter-spacing: -0.01em; }
.meta { color: #5b6b82; font-size: 9pt; margin-bottom: 18px; }
.summary { display: flex; gap: 14px; margin-bottom: 20px; }
.score { flex: 0 0 190px; border-radius: 8px; padding: 14px 18px; color: #fff; }
.score .pct { font-size: 30pt; font-weight: 700; line-height: 1; }
.score .lbl { font-size: 9pt; opacity: 0.92; margin-top: 6px; }
.tier-pass { background: #1e7a4c; } .tier-partial { background: #a86a00; } .tier-fail { background: #b3261e; }
.stats { flex: 1; display: flex; gap: 10px; }
.stat { flex: 1; border: 1px solid #dde3ec; border-radius: 8px; padding: 12px 14px; }
.stat .n { font-size: 18pt; font-weight: 700; color: #0b2545; line-height: 1.1; }
.stat .l { font-size: 8.5pt; color: #5b6b82; }
table { width: 100%; border-collapse: collapse; }
th { text-align: left; font-size: 8pt; text-transform: uppercase; letter-spacing: 0.06em; color: #5b6b82;
     border-bottom: 1.5px solid #0b2545; padding: 7px 8px; font-weight: 600; }
td { padding: 9px 8px; border-bottom: 1px solid #e4e9f0; vertical-align: top; font-size: 9.5pt; }
tr { break-inside: avoid; }
td.id { font-weight: 700; color: #0b2545; width: 34px; }
td.item { font-weight: 600; width: 210px; }
td.res { width: 70px; }
.pill { display: inline-block; font-size: 8pt; font-weight: 700; padding: 2px 9px; border-radius: 20px; }
.pill.Y { background: #e3f3ea; color: #1e7a4c; } .pill.N { background: #fbe4e2; color: #b3261e; }
.notes { color: #36455c; }
.foot { margin-top: 22px; padding-top: 10px; border-top: 1px solid #e4e9f0; font-size: 8pt; color: #7a879a; }
"""


def _fmt_date(iso):
    try:
        return datetime.fromisoformat(iso).strftime("%B %-d, %Y")
    except Exception:
        return datetime.utcnow().strftime("%B %-d, %Y")


def _report_html(items, summary, files=None, generated=None):
    rows = "".join(f"""
      <tr>
        <td class="id">{escape(str(it['id']))}</td>
        <td class="item">{escape(str(it['item']))}<div class="notes" style="font-weight:400;font-size:8.5pt;margin-top:2px;">{escape(str(it['criteria']))}</div></td>
        <td class="res"><span class="pill {'Y' if it['compliant'] == 'Y' else 'N'}">{'Pass' if it['compliant'] == 'Y' else 'Fail'}</span></td>
        <td class="notes">{escape(str(it['notes']))}</td>
      </tr>""" for it in items)

    total = summary.get("total", 0)
    passed = summary.get("compliant_count", 0)
    tier = summary.get("tier", "fail")
    if tier not in ("pass", "partial", "fail"):
        tier = "fail"
    summary_html = ""
    if total:
        summary_html = f"""
        <div class="summary">
          <div class="score tier-{tier}"><div class="pct">{summary.get('pct', 0)}%</div><div class="lbl">Overall compliance</div></div>
          <div class="stats">
            <div class="stat"><div class="n">{passed}</div><div class="l">Checks passed</div></div>
            <div class="stat"><div class="n">{total - passed}</div><div class="l">Checks failed</div></div>
            <div class="stat"><div class="n">{total}</div><div class="l">Total checks</div></div>
          </div>
        </div>"""

    logo = f'<img src="data:image/png;base64,{_LOGO_B64}" alt="">' if _LOGO_B64 else ""
    file_line = ""
    if files:
        shown = ", ".join(escape(f) for f in files[:6]) + (f" and {len(files) - 6} more" if len(files) > 6 else "")
        file_line = f" &middot; Files reviewed: {shown}"

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>{REPORT_CSS}</style></head>
<body>
  <div class="head">
    <div class="brand">{logo}<div><div class="name">{BRAND}</div><div class="tag">{TAGLINE}</div></div></div>
    <div class="doc-type"><b>Compliance Audit Report</b>South Carolina P-Card reconciliation</div>
  </div>
  <h1>P-Card Reconciliation Audit</h1>
  <div class="meta">Generated {_fmt_date(generated)}{file_line}</div>
  {summary_html}
  <table>
    <tr><th>#</th><th>Check</th><th>Result</th><th>Findings</th></tr>
    {rows}
  </table>
  <div class="foot">
    This report was produced by an automated review to help with monthly P-Card reconciliation. It is not an official
    audit determination. Confirm every finding against the source documents and your agency's P-Card policy.
    &copy; {datetime.utcnow().year} {BRAND}
  </div>
</body></html>"""


def render_report_pdf(items, summary, out_path, files=None, generated=None):
    html = _report_html(items, summary, files, generated)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(html, wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(100)
        page.pdf(
            path=str(out_path),
            print_background=True,
            width="8.5in",
            height="11in",
            margin={"top": "0.55in", "bottom": "0.55in", "left": "0.6in", "right": "0.6in"},
        )
        browser.close()
    return out_path
