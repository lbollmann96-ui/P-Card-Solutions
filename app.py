"""
P-Card Solutions - Free P-Card Compliance Audit Tool

How it works:
  - Anyone can upload a reconciliation packet. No account needed.
  - Claude reads the documents and extracts facts as JSON (no compliance
    judgment - see SYSTEM_PROMPT). scoring.py then scores those facts with
    plain, deterministic rules.
  - The results come back with a signed token. The PDF download sends that
    token back, so the report is built from the exact results the server
    produced (no second AI call, and nobody can forge a passing report).

Data handling:
  - Uploaded documents live only in memory for one request and are never
    written to disk. Nothing about an audit is stored on the server.

Cost protection (it's free, but each audit costs us API credit):
  - AUDITS_PER_VISITOR_PER_DAY  default 5
  - DAILY_AUDIT_LIMIT           default 100 (whole site, per UTC day)
  - MAX_PAGES                   default 40 per audit
  - MAX_UPLOAD_MB               default 25 per audit

Other environment variables (Render -> Environment):
  ANTHROPIC_API_KEY  required
  SECRET_KEY         required - any long random string (signs report tokens)
  ANTHROPIC_MODEL    default claude-sonnet-4-6
"""
import asyncio
import base64
import io
import json
import os
import re
import secrets
import tempfile
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

import httpx
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pypdf import PdfReader
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from starlette.routing import Route

from scoring import score_audit, summarize, get_rules, state_options
from render_pdf import render_report_pdf, find_asset

APP_DIR = Path(__file__).parent
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6")
ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"


def _env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


PER_VISITOR_PER_DAY = _env_int("AUDITS_PER_VISITOR_PER_DAY", 5)
DAILY_AUDIT_LIMIT = _env_int("DAILY_AUDIT_LIMIT", 100)
MAX_PAGES = _env_int("MAX_PAGES", 40)
MAX_UPLOAD_BYTES = _env_int("MAX_UPLOAD_MB", 25) * 1024 * 1024
SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
TOKEN_MAX_AGE = 24 * 3600  # a report can be downloaded for 24 hours

signer = URLSafeTimedSerializer(SECRET_KEY, salt="pcard-report")
audit_slots = asyncio.Semaphore(2)  # keeps memory in check on a small server
pdf_slots = asyncio.Semaphore(1)

SYSTEM_PROMPT = """You are a document-extraction engine for a South Carolina P-Card monthly reconciliation audit. You will be given a mixed, unlabeled packet of documents: a bank statement, receipts, and possibly a form approving a purchase above the card's transaction limit, a written exception for a blocked merchant, and a signed monthly statement certification.

Your ONLY job is to read the documents and extract facts as JSON. Do NOT evaluate compliance yourself and do NOT decide Y/N on anything - a separate deterministic system handles all scoring.

Figure out what each document is from its content (they are not labeled or pre-sorted, and may be in any order).

Output exactly this JSON shape:
{
  "documents_present": {
    "statement": boolean,
    "stlo_form": boolean,
    "unblock_email": boolean,
    "certification_form": boolean
  },
  "transactions": [
    { "id": "t1", "date": "YYYY-MM-DD", "vendor": "exact vendor string from statement", "mcc": "4-digit MCC code", "amount": number }
  ],
  "receipts": [
    { "vendor": "string", "amount": number, "date": "YYYY-MM-DD", "matched_transaction_id": "t1 or null", "itemized": boolean, "justification_present": boolean }
  ],
  "signatures": {
    "cardholder": boolean,
    "supervisor": boolean,
    "liaison": boolean
  }
}

Rules:
- List every transaction from the bank statement exactly as it appears, including its MCC code. Do not omit any transaction.
- For each receipt, match it to the single most likely statement transaction by comparing amount, date, and vendor name - set matched_transaction_id to that transaction's id, or null if nothing plausibly matches.
- "justification_present" is true only if the receipt includes a short business-purpose explanation for the purchase, not just an itemized list of goods.
- "stlo_form" is true if any document approves a purchase above the cardholder's transaction limit (for example a South Carolina STLO form, a limit-increase approval, or a purchase order for that purchase).
- "unblock_email" is true if any document gives written approval or an exception to buy from a blocked or restricted merchant (for example a South Carolina Unblock Request email).
- "certification_form" is true if any document is a monthly statement certification or reconciliation sign-off. For "signatures": "cardholder" is the cardholder's signature, "supervisor" is the supervisor's or approving official's signature, and "liaison" is a third sign-off such as a P-Card liaison or program coordinator.
- If no certification form was uploaded, omit the "signatures" field (or set it to null).
- If no bank statement was uploaded at all, respond with exactly {"error": "no statement found"} instead of the schema above.
- Respond with ONLY the JSON object, nothing else."""


# --------------------------------------------------------------------------
# Usage limits (in memory; they reset if the server restarts)
# --------------------------------------------------------------------------

_visitor_hits = defaultdict(deque)  # visitor -> timestamps of audits in the last 24h
_site_day = {"day": None, "count": 0}


def visitor_id(request):
    # Render sits behind a proxy; the last X-Forwarded-For entry is the address
    # the proxy saw, which a visitor can't fake by sending their own header.
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def check_limits(vid):
    """Returns an error message if this audit would go over a limit, else None."""
    now = time.time()
    hits = _visitor_hits[vid]
    while hits and now - hits[0] > 86400:
        hits.popleft()
    today = datetime.now(timezone.utc).date()
    if _site_day["day"] != today:
        _site_day.update(day=today, count=0)
    if len(hits) >= PER_VISITOR_PER_DAY:
        return f"You've reached the free limit of {PER_VISITOR_PER_DAY} audits per day. Please try again tomorrow."
    if _site_day["count"] >= DAILY_AUDIT_LIMIT:
        return "The free audit tool has reached today's limit. Please try again tomorrow."
    return None


def record_use(vid):
    _visitor_hits[vid].append(time.time())
    _site_day["count"] += 1


# --------------------------------------------------------------------------
# Audit
# --------------------------------------------------------------------------

def err(status, msg):
    return JSONResponse({"detail": msg}, status_code=status)


def count_pages(raw, mime, filename):
    if mime == "application/pdf":
        try:
            reader = PdfReader(io.BytesIO(raw))
        except Exception:
            raise ValueError((400, f"{filename} could not be opened as a PDF."))
        if reader.is_encrypted:
            raise ValueError((400, f"{filename} is password-protected. Remove the password and try again."))
        return len(reader.pages)
    if mime in ("image/png", "image/jpeg"):
        return 1
    raise ValueError((400, f"{filename} isn't a supported file. Upload PDF, PNG or JPG files."))


async def read_uploads(request):
    form = await request.form(max_part_size=MAX_UPLOAD_BYTES)
    uploads = form.getlist("files")
    if not uploads:
        raise ValueError((400, "Add at least one file to audit."))
    files, total_bytes = [], 0
    rules = get_rules(form.get("state"), _custom_stl(form.get("stl")))
    for f in uploads:
        raw = await f.read()  # in memory only, never written to disk
        total_bytes += len(raw)
        if total_bytes > MAX_UPLOAD_BYTES:
            raise ValueError((413, f"The packet is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB. Remove some files or compress the scans."))
        mime = f.content_type or "application/octet-stream"
        if mime == "image/jpg":
            mime = "image/jpeg"
        files.append((f.filename, mime, raw, count_pages(raw, mime, f.filename)))
    pages = sum(p for *_, p in files)
    if pages > MAX_PAGES:
        raise ValueError((400, f"This packet has {pages} pages. The free tool handles up to {MAX_PAGES} pages per audit."))
    return files, pages, rules


def _custom_stl(value):
    """The visitor's own transaction limit, if they typed a sensible one."""
    try:
        n = float(str(value or "").replace(",", "").replace("$", ""))
    except ValueError:
        return None
    return n if 1 <= n <= 1000000 else None


async def call_claude(content):
    """Sends the packet to Claude and returns the parsed extraction dict."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError((503, "The audit service isn't configured yet. Please try again later."))
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            resp = await client.post(
                ANTHROPIC_API_URL,
                headers={"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={
                    "model": ANTHROPIC_MODEL,
                    "max_tokens": 4000,
                    "system": SYSTEM_PROMPT,
                    "messages": [{"role": "user", "content": content}],
                },
            )
    except httpx.HTTPError:
        raise ValueError((502, "We couldn't reach the AI service. Please try again in a minute."))
    data = resp.json()
    if resp.status_code != 200 or "error" in data:
        print("Anthropic API error:", resp.status_code, str(data)[:500])
        raise ValueError((502, "The AI service returned an error. Please try again in a minute."))
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    match = re.search(r"\{[\s\S]*\}", text)
    try:
        return json.loads(match.group(0) if match else text)
    except json.JSONDecodeError:
        raise ValueError((502, "The documents couldn't be read cleanly. Please try again."))


async def audit(request):
    vid = visitor_id(request)
    limit_msg = check_limits(vid)
    if limit_msg:
        return err(429, limit_msg)
    try:
        files, pages, rules = await read_uploads(request)
    except ValueError as e:
        return err(*e.args[0])

    file_names = [n for n, *_ in files]
    content = [{"type": "text", "text": "Here is this month's reconciliation packet. The documents are unlabeled and in no particular order - figure out what each one is, then extract the JSON described in your instructions."}]
    for name, mime, raw, _ in files:
        b64 = base64.b64encode(raw).decode("ascii")
        content.append({"type": "text", "text": f"File: {name}"})
        kind = "document" if mime == "application/pdf" else "image"
        content.append({"type": kind, "source": {"type": "base64", "media_type": mime, "data": b64}})
    del files  # drop document bytes as soon as possible

    record_use(vid)  # counts once the request is valid, even if the AI call fails
    try:
        async with audit_slots:
            extraction = await call_claude(content)
    except ValueError as e:
        return err(*e.args[0])
    finally:
        del content

    if extraction.get("error"):
        return err(422, "We couldn't find a P-Card statement in these files. Include the monthly statement along with the receipts and forms.")

    items = score_audit(extraction, rules)
    summary = summarize(items)
    generated = datetime.now(timezone.utc).isoformat()
    state = {"code": rules["code"], "name": rules["name"], "stl": rules["stl"],
             "specific": rules["specific"], "custom_stl": rules.get("custom_stl", False),
             "basis": rules["basis"], "source": rules["source"]}
    token = signer.dumps({"items": items, "summary": summary, "files": file_names, "pages": pages,
                          "generated": generated, "state": state})
    return JSONResponse({"items": items, "summary": summary, "files": file_names, "pages": pages,
                         "generated": generated, "state": state, "report_token": token})


async def audit_pdf(request):
    try:
        body = await request.json()
        data = signer.loads(str(body.get("report_token", "")), max_age=TOKEN_MAX_AGE)
    except BadSignature:
        return err(400, "This report has expired. Run the audit again to download a new PDF.")
    except Exception:
        return err(400, "Bad request.")
    out_path = Path(tempfile.gettempdir()) / f"pcard_audit_{uuid.uuid4().hex}.pdf"
    try:
        async with pdf_slots:
            # Building the PDF is slow-ish CPU work; keep it off the event loop.
            await asyncio.to_thread(render_report_pdf, data["items"], data["summary"], out_path,
                                    files=data.get("files", []), generated=data.get("generated"))
    except Exception as e:
        out_path.unlink(missing_ok=True)
        print("PDF generation failed:", e)
        return err(500, "The PDF couldn't be created. Please try again.")
    return FileResponse(out_path, media_type="application/pdf", filename="PCard_Audit_Report.pdf",
                        background=BackgroundTask(lambda: out_path.unlink(missing_ok=True)))


# --------------------------------------------------------------------------
# Pages and static files
# --------------------------------------------------------------------------

async def index(request):
    p = find_asset("index.html")
    if not p:
        return PlainTextResponse("index.html is missing from the deployment.", status_code=500)
    options = "".join(
        f'<option value="{code}"{" selected" if code == "SC" else ""}>{label}</option>'
        for code, label in state_options())
    html = (p.read_text()
            .replace("{{MAX_PAGES}}", str(MAX_PAGES))
            .replace("{{PER_DAY}}", str(PER_VISITOR_PER_DAY))
            .replace("{{STATE_OPTIONS}}", options)
            .replace("{{STATE_INFO}}", _state_info_json()))
    return HTMLResponse(html)


def _state_info_json():
    info = {}
    for code, _label in state_options():
        r = get_rules(code)
        info[code] = {"stl": r["stl"], "basis": r["basis"], "source": r["source"],
                      "specific": r["specific"]}
    # "</" can't appear inside a <script> block
    return json.dumps(info).replace("</", "<\\/")


STATIC_FILES = {"style.css": "text/css", "logo.png": "image/png"}


async def static_file(request):
    name = request.path_params["filename"]
    p = find_asset(name) if name in STATIC_FILES else None
    if not p:
        return PlainTextResponse("Not found", status_code=404)
    return FileResponse(p, media_type=STATIC_FILES[name], headers={"cache-control": "public, max-age=3600"})


async def health(request):
    return JSONResponse({
        "status": "ok",
        "api_key_configured": bool(os.environ.get("ANTHROPIC_API_KEY")),
        "secret_key_configured": bool(os.environ.get("SECRET_KEY")),
        "audits_today": _site_day["count"] if _site_day["day"] == datetime.now(timezone.utc).date() else 0,
        "daily_audit_limit": DAILY_AUDIT_LIMIT,
        "per_visitor_per_day": PER_VISITOR_PER_DAY,
    })


app = Starlette(routes=[
    Route("/", index),
    Route("/health", health),
    Route("/static/{filename}", static_file),
    Route("/api/audit", audit, methods=["POST"]),
    Route("/api/report.pdf", audit_pdf, methods=["POST"]),
])
