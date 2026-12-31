"""
P-Card Solutions - Free P-Card Compliance Audit Tool

How it works:
  - Anyone can upload a reconciliation packet. No account needed.
  - Claude reads the documents and extracts facts as JSON (no compliance
    judgment - see SYSTEM_PROMPT). the rules below then score those facts with
    plain, deterministic rules.
  - The results come back with a signed token. The PDF download sends that
    token back, so the report is built from the exact results the server
    produced (no second AI call, and nobody can forge a passing report).

Data handling:
  - Uploaded documents live only in memory for one request and are never
    written to disk. Nothing about an audit is stored on the server.

Cost protection (it's free, but each audit costs us API credit):
  - FREE_REVIEWS_PER_VISITOR    default 3 (in total, not per day)
  - DAILY_AUDIT_LIMIT           default 100 (whole site, per UTC day)
  - MAX_PAGES                   default 40 per audit
  - MAX_UPLOAD_MB               default 25 per audit

Other environment variables (Render -> Environment):
  ANTHROPIC_API_KEY  required
  SECRET_KEY         required - any long random string (signs report tokens)
  ANTHROPIC_MODEL    default claude-sonnet-4-6
  STRIPE_SECRET_KEY  for the paid training library (see training.py)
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

from render_pdf import render_report_pdf, find_asset

# ==========================================================================
# Scoring rules (built in, so no separate scoring.py is needed)
# ==========================================================================

_MCC_PATH = Path(__file__).parent / "mcc_lookup.json"
with open(_MCC_PATH) as f:
    MCC_DATA = json.load(f)

# Merchant codes that state P-Card programs commonly block
# (cash, quasi-cash, gambling, alcohol, personal services, fines).
COMMON_BLOCKED = {
    "4829": "Wire transfers / money orders",
    "5813": "Bars and taverns",
    "5921": "Package stores - beer, wine, liquor",
    "5933": "Pawn shops",
    "5993": "Cigar stores",
    "6010": "Cash disbursement - financial institution",
    "6011": "ATM cash withdrawal",
    "6012": "Financial institution - merchandise",
    "6051": "Quasi-cash - foreign currency, money orders",
    "6211": "Securities brokers",
    "6540": "Stored value card load",
    "7012": "Timeshares",
    "7273": "Dating and escort services",
    "7297": "Massage parlors",
    "7800": "Government-owned lotteries",
    "7801": "Online gambling",
    "7802": "Horse / dog racing",
    "7995": "Betting and gambling",
    "9211": "Court costs",
    "9222": "Fines",
    "9223": "Bail and bond payments",
    "9311": "Tax payments",
}

# --------------------------------------------------------------------------
# State rules
#   stl            single transaction limit used for checks E1 and F
#   override       what counts as approval to go over the limit
#   lodging        True if the state bars lodging on the P-Card (E5)
#   mcc            "sc" = South Carolina's own blocked list, else common
#   liaison        name of a third required sign-off, or None
#   basis          one line on where the rules come from
#   source         link to the policy ("" for general rules)
# --------------------------------------------------------------------------

GENERAL = {
    "stl": 5000,
    "override": "written approval to exceed the limit",
    "lodging": False,
    "mcc": "common",
    "liaison": None,
    "basis": "General P-Card rules. Limits are set by each agency, "
             "so enter your card's limit if you know it.",
    "source": "",
}

_SPECIFIC = {
    "SC": {
        "stl": 2500,
        "override": "a signed STLO form",
        "lodging": True,
        "mcc": "sc",
        "liaison": "Liaison",
        "basis": "South Carolina State P-Card Policy: $2,500 STL, "
                 "higher only with approval.",
        "source": "https://procurement.sc.gov/files/"
                  "State_P-Card_Policy_10-1-25_AC_9-25-25_0.pdf",
    },
    "AK": {
        "stl": 2500,
        "basis": "Alaska 2 AAC 12.400(a): state purchasing card "
                 "procurements up to $2,500.",
        "source": "https://dot.alaska.gov/admsvc/pnp/local/"
                  "dot-jnu_123165.pdf",
    },
    "CA": {
        "stl": 2500,
        "lodging": True,
        "basis": "California CAL-Card: agencies set limits; DGS reviews "
                 "non-contract buys under $2,500; no travel on CAL-Card.",
        "source": "https://www.dgs.ca.gov/PD/Resources/SCM/TOC/19/"
                  "19-02-4",
    },
    "CO": {
        "stl": 5000,
        "basis": "Colorado OSC: procurement card for small purchases "
                 "under $5,000.",
        "source": "https://osc.colorado.gov/financial-operations/"
                  "commercial-card-program/commercial-card-matrix",
    },
    "GA": {
        "stl": 1000,
        "basis": "Georgia Statewide P-Card Policy: $1,000 STL for "
                 "unplanned point-of-sale purchases.",
        "source": "https://doas.ga.gov/assets/State%20Purchasing/"
                  "PCard%20Marketplace%20Documents/"
                  "Statewide%20Purchasing%20Card%20Policy_20230501.pdf",
    },
    "HI": {
        "stl": 2500,
        "lodging": True,
        "basis": "Hawaii SPO pCard program: required for purchases "
                 "under $2,500; hotels blocked statewide.",
        "source": "https://spo.hawaii.gov/for-state-county-personnel/"
                  "manual/pcard/",
    },
    "NC": {
        "stl": 2500,
        "basis": "North Carolina 01 NCAC 05B .0301: $2,500 per "
                 "transaction outside the state e-procurement system.",
        "source": "https://doa.nc.gov/media/15531/open",
    },
    "NY": {
        "stl": 10000,
        "override": "a purchase order",
        "basis": "New York OSC Guide XI-A.4: single purchases of "
                 "$10,000 or more need a PO with the PCard.",
        "source": "https://www.osc.ny.gov/state-agencies/gfo/"
                  "chapter-xia/xi-a4-procurement-card-use",
    },
    "OK": {
        "stl": 2500,
        "basis": "Oklahoma 74 O.S. 85.5: single purchase limit of "
                 "$2,500.",
        "source": "https://oklahoma.gov/okdhs/library/policy/current/"
                  "okdhs/chapter-2/subchapter-11/parts-5/"
                  "controls-and-limits-for-purchase-card.html",
    },
    "VA": {
        "stl": 10000,
        "basis": "Virginia CAPP Topic 20355 (SPCC): transaction limit "
                 "up to $10,000.",
        "source": "https://doa.virginia.gov/reference/chargeCardAdmin",
    },
    "WI": {
        "stl": 5000,
        "override": "prior approval from the State Bureau of Procurement",
        "basis": "Wisconsin State P-Card Manual: $5,000 STL unless DOA "
                 "approves more.",
        "source": "https://doa.wi.gov/DEO/PCMANUAL.pdf",
    },
}

STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona",
    "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "FL": "Florida",
    "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska",
    "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey",
    "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island",
    "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming",
}


def get_rules(code, custom_stl=None):
    """Rules for a state code, with an optional user-entered limit."""
    code = (code or "SC").upper()
    if code not in STATE_NAMES:
        code = "SC"
    rules = dict(GENERAL)
    rules.update(_SPECIFIC.get(code, {}))
    rules["code"] = code
    rules["name"] = STATE_NAMES[code]
    rules["specific"] = code in _SPECIFIC
    if custom_stl:
        rules["stl"] = float(custom_stl)
        rules["custom_stl"] = True
    return rules


def state_options():
    """(code, label) pairs for the dropdown, alphabetical by name."""
    out = []
    for code, name in sorted(STATE_NAMES.items(), key=lambda x: x[1]):
        tag = "" if code in _SPECIFIC else " (general rules)"
        out.append((code, name + tag))
    return out


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def mcc_lookup(mcc):
    """Look up an MCC on every list independently (a code can be on
    more than one list at once)."""
    code = re.sub(r"\D", "", str(mcc or ""))
    code = code.zfill(4)[-4:] if code else ""
    return {
        "code": code,
        "blocked": MCC_DATA.get("blocked", {}).get(code),
        "restricted_lodging":
            MCC_DATA.get("restricted_lodging", {}).get(code),
        "unblocked": MCC_DATA.get("unblocked", {}).get(code),
        "common_blocked": COMMON_BLOCKED.get(code),
    }


def normalize_vendor(name):
    name = (name or "").upper()
    name = re.sub(r"[^A-Z ]", "", name)
    return re.sub(r"\s+", " ", name).strip()


def detect_split_transactions(transactions, stl):
    groups = {}
    for t in transactions:
        key = (t.get("date"), normalize_vendor(t.get("vendor")))
        groups.setdefault(key, []).append(t)
    flagged = []
    for (date, _vendor), items in groups.items():
        if len(items) < 2:
            continue
        total = sum(i.get("amount", 0) for i in items)
        if total > stl:
            flagged.append({
                "date": date,
                "vendor": items[0].get("vendor"),
                "count": len(items),
                "total": total,
            })
    return flagged


def money(n):
    return f"${float(n):,.2f}"


def limit_text(n):
    n = float(n)
    return f"${n:,.0f}" if n == int(n) else f"${n:,.2f}"


def _txn(t):
    return f"{t.get('vendor')} {money(t.get('amount', 0))}"


# --------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------

def score_audit(extraction, rules=None):
    rules = rules or get_rules("SC")
    stl = float(rules["stl"])
    lim = limit_text(stl)
    override = rules["override"]
    state = rules["name"]

    docs = extraction.get("documents_present") or {}
    transactions = extraction.get("transactions") or []
    receipts = extraction.get("receipts") or []
    signatures = extraction.get("signatures") or {}

    if not docs.get("statement") or len(transactions) == 0:
        return [{
            "id": "ERROR", "item": "Unable to audit", "criteria": "",
            "compliant": "N",
            "notes": "No bank statement was found in the uploaded packet.",
        }]

    items = []

    # A - Documentation
    matched = {r.get("matched_transaction_id") for r in receipts}
    unmatched = [t for t in transactions if t.get("id") not in matched]
    if not unmatched:
        note = (f"All {len(transactions)} statement transaction(s) "
                "are matched to a receipt.")
    else:
        note = "Missing receipt for: " + "; ".join(
            f"{_txn(t)} ({t.get('date')})" for t in unmatched)
    items.append({
        "id": "A", "item": "Documentation",
        "criteria": "Every statement transaction has a matching, "
                    "itemized receipt in the packet.",
        "compliant": "Y" if not unmatched else "N",
        "notes": note,
    })

    # E1 - Single transaction limit
    over = [t for t in transactions if t.get("amount", 0) > stl]
    approved = bool(docs.get("stlo_form"))
    if not over:
        note = f"No transaction exceeds the {lim} limit."
    elif approved:
        note = (f"{len(over)} transaction(s) exceed {lim} "
                f"(e.g. {_txn(over[0])}), but {override} "
                "is in the packet.")
    else:
        note = (f"{len(over)} transaction(s) exceed {lim} "
                f"(e.g. {_txn(over[0])}) and {override} "
                "was not found.")
    items.append({
        "id": "E1", "item": "Exceeds Transaction Limit",
        "criteria": f"No single transaction over {lim} ({state}) "
                    f"unless {override} is in the packet.",
        "compliant": "Y" if (not over or approved) else "N",
        "notes": note,
    })

    lookups = [(t, mcc_lookup(t.get("mcc"))) for t in transactions]

    # E5 - Restricted lodging (only where the state bars it)
    if rules["lodging"]:
        hits = [(t, lk) for t, lk in lookups if lk["restricted_lodging"]]
        if not hits:
            note = "No transaction MCC matched the restricted-lodging list."
        else:
            note = "; ".join(
                f"{_txn(t)} (MCC {lk['code']} - {lk['restricted_lodging']})"
                for t, lk in hits)
        items.append({
            "id": "E5", "item": "Restricted Lodging",
            "criteria": f"No lodging charges on the P-Card ({state}).",
            "compliant": "Y" if not hits else "N",
            "notes": note,
        })
    else:
        items.append({
            "id": "E5", "item": "Restricted Lodging",
            "criteria": f"{state} does not bar lodging on the P-Card "
                        "statewide.",
            "compliant": "N/A",
            "notes": "Not scored for this state. Check your agency's "
                     "travel rules.",
        })

    # E10 - Blocked merchant codes
    key = "blocked" if rules["mcc"] == "sc" else "common_blocked"
    hits = [(t, lk) for t, lk in lookups if lk[key]]
    excused = bool(docs.get("unblock_email"))
    if rules["mcc"] == "sc":
        list_name = "South Carolina blocked MCC list"
        excuse = "an Unblock Request email"
    else:
        list_name = "commonly blocked MCC list"
        excuse = "a written exception"
    if not hits:
        note = f"No transaction MCC matched the {list_name}."
    else:
        note = "; ".join(f"{_txn(t)} (MCC {lk['code']} - {lk[key]})"
                         for t, lk in hits)
        note += (f" - {excuse} is in the packet." if excused
                 else f" and {excuse} was not found.")
    items.append({
        "id": "E10", "item": "Blocked MCC",
        "criteria": f"No transaction on the {list_name} unless "
                    f"{excuse} is in the packet.",
        "compliant": "Y" if (not hits or excused) else "N",
        "notes": note,
    })

    # F - Split transactions
    splits = detect_split_transactions(transactions, stl)
    if not splits:
        note = ("No same-day / same-vendor pattern exceeding the "
                "limit detected.")
    else:
        note = "; ".join(
            f"{g['vendor']} on {g['date']}: {g['count']} transactions "
            f"totaling {money(g['total'])}" for g in splits)
    items.append({
        "id": "F", "item": "Split Transactions",
        "criteria": f"No same-day, same-vendor transactions sum above "
                    f"{lim}.",
        "compliant": "Y" if not splits else "N",
        "notes": note,
    })

    # H / I / J - signatures
    sig_blocks = [
        ("H", "Cardholder Signature", "cardholder", "Cardholder"),
        ("I", "Supervisor/Approver Signature", "supervisor",
         "Supervisor/Approver"),
    ]
    if rules["liaison"]:
        label = rules["liaison"]
        sig_blocks.append(("J", f"{label} Signature", "liaison", label))
    for id_, item, key, who in sig_blocks:
        crit = f"{who} signature present on the monthly certification."
        if not docs.get("certification_form"):
            ok, note = False, "No certification form was found in the packet."
        else:
            ok = bool(signatures.get(key))
            note = ("Signature detected in this block." if ok
                    else "No signature detected in this block.")
        items.append({"id": id_, "item": item, "criteria": crit,
                      "compliant": "Y" if ok else "N", "notes": note})
    if not rules["liaison"]:
        items.append({
            "id": "J", "item": "Third Sign-off",
            "criteria": f"{state} does not require a third sign-off "
                        "statewide.",
            "compliant": "N/A",
            "notes": "Not scored for this state.",
        })

    # K - Business purpose on receipts
    missing = [r for r in receipts if not r.get("justification_present")]
    if not missing:
        note = "All receipts include a business-purpose description."
    else:
        note = "No description on: " + "; ".join(
            f"{r.get('vendor')} {money(r.get('amount', 0))}"
            for r in missing)
    items.append({
        "id": "K", "item": "Description on Receipts",
        "criteria": "Short business-purpose description included for "
                    "each purchase.",
        "compliant": "Y" if not missing else "N",
        "notes": note,
    })

    return items


def summarize(items):
    scorable = [i for i in items
                if i["id"] != "ERROR" and i["compliant"] != "N/A"]
    compliant_count = sum(1 for i in scorable if i["compliant"] == "Y")
    total = len(scorable)
    pct = round(compliant_count / total * 100) if total else 0
    if pct == 100:
        tier = "pass"
    elif pct >= 50:
        tier = "partial"
    else:
        tier = "fail"
    return {"compliant_count": compliant_count, "total": total,
            "pct": pct, "tier": tier}


# ==========================================================================

APP_DIR = Path(__file__).parent
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6")
ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"


def _env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


FREE_REVIEWS = _env_int("FREE_REVIEWS_PER_VISITOR", 3)
PER_VISITOR_PER_DAY = FREE_REVIEWS  # kept so older templates still fill in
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

_ip_uses = defaultdict(int)  # visitor address -> reviews used (lifetime of this server)
_site_day = {"day": None, "count": 0}
REVIEW_COOKIE = "pcs_reviews"
_review_signer = URLSafeTimedSerializer(SECRET_KEY, salt="pcard-reviews")
LIMIT_MSG = ("You've used all {n} complimentary reviews. For ongoing reviews of your "
             "program, book a consultation or explore our training library.")


def visitor_id(request):
    # Render sits behind a proxy; the last X-Forwarded-For entry is the address
    # the proxy saw, which a visitor can't fake by sending their own header.
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def reviews_used(request):
    """Reviews this visitor has used: the higher of their browser's signed
    counter (survives server restarts) and their address (survives clearing
    cookies)."""
    from_cookie = 0
    raw = request.cookies.get(REVIEW_COOKIE)
    if raw:
        try:
            from_cookie = int(_review_signer.loads(raw, max_age=400 * 86400))
        except (BadSignature, ValueError, TypeError):
            from_cookie = 0
    return max(from_cookie, _ip_uses.get(visitor_id(request), 0))


def reviews_left(request):
    return max(0, FREE_REVIEWS - reviews_used(request))


def check_limits(request):
    """Returns an error message if this review would go over a limit, else None."""
    today = datetime.now(timezone.utc).date()
    if _site_day["day"] != today:
        _site_day.update(day=today, count=0)
    if reviews_used(request) >= FREE_REVIEWS:
        return LIMIT_MSG.format(n=FREE_REVIEWS)
    if _site_day["count"] >= DAILY_AUDIT_LIMIT:
        return "The review tool has reached today's capacity. Please try again tomorrow."
    return None


def record_use(request, response):
    used = reviews_used(request) + 1
    vid = visitor_id(request)
    _ip_uses[vid] = max(_ip_uses.get(vid, 0), used)
    _site_day["count"] += 1
    response.set_cookie(REVIEW_COOKIE, _review_signer.dumps(used), max_age=400 * 86400,
                        httponly=True, samesite="lax", path="/",
                        secure=request.headers.get("x-forwarded-proto", request.url.scheme) == "https")
    return max(0, FREE_REVIEWS - used)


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
    limit_msg = check_limits(request)
    if limit_msg:
        return JSONResponse({"detail": limit_msg, "limit": reviews_left(request) == 0}, status_code=429)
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

    _site_day["count"] += 1  # site-wide AI spend cap counts every attempt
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
    resp = JSONResponse({"items": items, "summary": summary, "files": file_names, "pages": pages,
                         "generated": generated, "state": state, "report_token": token})
    _site_day["count"] -= 1  # record_use adds it back, so a review counts once
    resp.headers["x-reviews-left"] = str(record_use(request, resp))
    return resp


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
                                    files=data.get("files", []), generated=data.get("generated"),
                                    state=data.get("state"), pages=data.get("pages"))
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
            .replace("{{PER_DAY}}", str(FREE_REVIEWS))
            .replace("{{FREE_REVIEWS}}", str(FREE_REVIEWS))
            .replace("{{REVIEWS_LEFT}}", str(reviews_left(request)))
            .replace("{{STATE_OPTIONS}}", options)
            .replace("{{STATE_INFO}}", _state_info_json()))
    return HTMLResponse(html, headers={"cache-control": "no-store"})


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
        "free_reviews_per_visitor": FREE_REVIEWS,
        "training_library": bool(TRAINING_ROUTES),
        "stripe_configured": stripe_ready(),
    })


try:
    from training import TRAINING_ROUTES, stripe_ready
except ImportError:  # training.py not uploaded yet: site still runs
    TRAINING_ROUTES, stripe_ready = [], (lambda: False)

app = Starlette(routes=TRAINING_ROUTES + [
    Route("/", index),
    Route("/health", health),
    Route("/static/{filename}", static_file),
    Route("/api/audit", audit, methods=["POST"]),
    Route("/api/report.pdf", audit_pdf, methods=["POST"]),
])
