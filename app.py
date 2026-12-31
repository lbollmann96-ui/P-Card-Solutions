"""
Members-only P-Card compliance training library.

How it works (no database needed):
  - Visitors see the course list, but the video links are only ever
    sent to the browser of a signed-in member with an active plan.
  - Subscribing: the visitor enters an email + password, then pays on
    Stripe's own checkout page ($75/month or $500/year by default).
  - Member logins are stored on the Stripe customer record (the
    password is stored only as a salted hash), so nothing is lost
    when Render restarts or redeploys.
  - Access is checked against Stripe: if a member cancels or a renewal
    fails, the videos lock again automatically.
  - Members manage billing (change card, cancel, switch plan) in
    Stripe's customer portal via the "Manage subscription" button.

Environment variables (Render -> Environment):
  STRIPE_SECRET_KEY       required to take payments (sk_test_... or sk_live_...)
  SECRET_KEY              already set for the audit tool; also signs logins
  TRAINING_MONTHLY_PRICE  optional, whole dollars, default 75
  TRAINING_YEARLY_PRICE   optional, whole dollars, default 500

To add real videos: put each lesson's embed link in "embed" below
(for example a Vimeo link like https://player.vimeo.com/video/123456789),
or upload a videos.json file with the same structure as COURSES.
"""
import hashlib
import hmac
import html
import json
import os
import secrets
import time
from collections import defaultdict, deque
from pathlib import Path

import httpx
from itsdangerous import BadSignature, URLSafeTimedSerializer
from starlette.responses import (HTMLResponse, JSONResponse,
                                 PlainTextResponse, RedirectResponse)
from starlette.routing import Route

APP_DIR = Path(__file__).parent
STRIPE_API = "https://api.stripe.com/v1"
CONTACT_EMAIL = "pcardsolutions@outlook.com"
COOKIE = "pcs_member"
COOKIE_DAYS = 30
CHECK_CACHE_SECONDS = 600


def _price(name, default):
    try:
        return max(1, int(float(os.environ.get(name, default))))
    except ValueError:
        return default


PLANS = {
    "monthly": {"amount": _price("TRAINING_MONTHLY_PRICE", 75),
                "interval": "month", "label": "Monthly"},
    "yearly": {"amount": _price("TRAINING_YEARLY_PRICE", 500),
               "interval": "year", "label": "Yearly"},
}

_member_signer = URLSafeTimedSerializer(
    os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    salt="pcard-member")


# --------------------------------------------------------------------------
# Course list. "embed" is empty until a real video is uploaded; members
# then see "Video coming soon" for that lesson.
# --------------------------------------------------------------------------

COURSES = [
    {"module": "P-Card fundamentals", "lessons": [
        {"id": "f1", "title": "Roles and responsibilities",
         "minutes": 8, "embed": "",
         "summary": "What cardholders, approvers and program "
                    "administrators are each accountable for."},
        {"id": "f2", "title": "Transaction limits and override approvals",
         "minutes": 7, "embed": "",
         "summary": "Single transaction limits, monthly limits and how "
                    "to get approval before you exceed one."},
        {"id": "f3", "title": "Split purchases: spot them and avoid them",
         "minutes": 6, "embed": "",
         "summary": "The patterns auditors look for and how to buy "
                    "large orders the right way."},
    ]},
    {"module": "Documentation that passes audit", "lessons": [
        {"id": "d1", "title": "Itemized receipts, done right",
         "minutes": 6, "embed": "",
         "summary": "What a compliant receipt shows and what to do "
                    "when one is missing."},
        {"id": "d2", "title": "Writing a clear business purpose",
         "minutes": 5, "embed": "",
         "summary": "Short, specific justifications that answer the "
                    "auditor's question before it is asked."},
        {"id": "d3", "title": "The monthly reconciliation, step by step",
         "minutes": 10, "embed": "",
         "summary": "Matching the statement, assembling the packet and "
                    "getting it signed on time."},
    ]},
    {"module": "Restricted purchases", "lessons": [
        {"id": "r1", "title": "Blocked merchant codes and exceptions",
         "minutes": 7, "embed": "",
         "summary": "Why some merchants are blocked and how to request "
                    "a documented exception."},
        {"id": "r2", "title": "Travel, lodging and food",
         "minutes": 8, "embed": "",
         "summary": "Where the P-Card can and cannot be used for travel "
                    "and meals under typical state rules."},
        {"id": "r3", "title": "Prohibited and personal purchases",
         "minutes": 6, "embed": "",
         "summary": "Personal use, gift cards, cash advances and what "
                    "happens when a mistake is made."},
    ]},
    {"module": "For approvers and administrators", "lessons": [
        {"id": "a1", "title": "The approver's review checklist",
         "minutes": 9, "embed": "",
         "summary": "A repeatable review that catches problems before "
                    "you sign the certification."},
        {"id": "a2", "title": "Red flags of misuse",
         "minutes": 7, "embed": "",
         "summary": "Warning signs in statements and receipts, and how "
                    "to escalate them."},
        {"id": "a3", "title": "Preparing your program for an audit",
         "minutes": 11, "embed": "",
         "summary": "Records, controls and corrective actions that "
                    "hold up under review."},
    ]},
]


def courses():
    """Use videos.json if one was uploaded, otherwise COURSES."""
    for d in (APP_DIR / "static", APP_DIR / "templates", APP_DIR):
        p = d / "videos.json"
        if p.is_file():
            try:
                data = json.loads(p.read_text())
                if isinstance(data, list) and data:
                    return data
            except (ValueError, OSError):
                pass
    return COURSES


# --------------------------------------------------------------------------
# Stripe (plain HTTPS calls, no extra library needed)
# --------------------------------------------------------------------------

class StripeError(Exception):
    pass


def stripe_ready():
    return bool(os.environ.get("STRIPE_SECRET_KEY"))


async def stripe(method, path, data=None, params=None):
    key = os.environ.get("STRIPE_SECRET_KEY", "")
    if not key:
        raise StripeError("not configured")
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.request(
            method, STRIPE_API + path, data=data, params=params,
            headers={"Authorization": f"Bearer {key}"})
    if r.status_code >= 400:
        try:
            msg = r.json().get("error", {}).get("message", r.text)
        except ValueError:
            msg = r.text
        print(f"Stripe API error {r.status_code}: {msg}")
        raise StripeError(msg)
    return r.json()


async def find_customer(email):
    res = await stripe("GET", "/customers",
                       params={"email": email, "limit": 10})
    found = res.get("data", [])
    for c in found:
        if (c.get("metadata") or {}).get("pcs_pw"):
            return c
    return found[0] if found else None


async def has_active_plan(customer_id):
    res = await stripe("GET", "/subscriptions",
                       params={"customer": customer_id,
                               "status": "all", "limit": 20})
    return any(s.get("status") in ("active", "trialing")
               for s in res.get("data", []))


_active_cache = {}


async def is_member(customer_id):
    hit = _active_cache.get(customer_id)
    if hit and hit[0] > time.time():
        return hit[1]
    try:
        ok = await has_active_plan(customer_id)
    except (StripeError, httpx.HTTPError):
        # Stripe unreachable: keep the last known answer if we have one
        return hit[1] if hit else False
    _active_cache[customer_id] = (time.time() + CHECK_CACHE_SECONDS, ok)
    return ok


# --------------------------------------------------------------------------
# Passwords and the login cookie
# --------------------------------------------------------------------------

def hash_password(pw):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt),
                             200_000)
    return f"pbkdf2${salt}${dk.hex()}"


def check_password(pw, stored):
    try:
        _algo, salt, digest = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", pw.encode(),
                                 bytes.fromhex(salt), 200_000)
        return hmac.compare_digest(dk.hex(), digest)
    except (ValueError, AttributeError):
        return False


def current_login(request):
    raw = request.cookies.get(COOKIE)
    if not raw:
        return None
    try:
        return _member_signer.loads(raw, max_age=COOKIE_DAYS * 86400)
    except BadSignature:
        return None


def _https(request):
    proto = request.headers.get("x-forwarded-proto",
                                request.url.scheme)
    return proto.split(",")[0].strip() == "https"


def base_url(request):
    env = os.environ.get("PUBLIC_URL", "").rstrip("/")
    if env:
        return env
    proto = "https" if _https(request) else "http"
    return f"{proto}://{request.headers.get('host', request.url.netloc)}"


def set_login(response, request, customer_id, email):
    token = _member_signer.dumps({"c": customer_id, "e": email})
    response.set_cookie(COOKIE, token, max_age=COOKIE_DAYS * 86400,
                        httponly=True, samesite="lax",
                        secure=_https(request), path="/")
    return response


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

_login_tries = defaultdict(deque)


def _ip(request):
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def _too_many(request, limit=10, window=900):
    now = time.time()
    q = _login_tries[_ip(request)]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        return True
    q.append(now)
    return False


def _err(status, msg):
    return JSONResponse({"detail": msg}, status_code=status)


def _clean_email(value):
    email = str(value or "").strip().lower()
    if (len(email) > 254 or "@" not in email
            or "." not in email.split("@")[-1] or " " in email):
        return None
    return email


async def _json(request):
    try:
        body = await request.json()
        return body if isinstance(body, dict) else {}
    except ValueError:
        return {}


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------

async def training_page(request):
    p = None
    for d in (APP_DIR / "static", APP_DIR / "templates", APP_DIR):
        if (d / "training.html").is_file():
            p = d / "training.html"
            break
    if not p:
        return PlainTextResponse(
            "training.html is missing from the deployment.",
            status_code=500)

    login = current_login(request)
    member = bool(login) and await is_member(login["c"])
    lib = []
    for mod in courses():
        lessons = []
        for l in mod.get("lessons", []):
            item = {k: l.get(k) for k in
                    ("id", "title", "minutes", "summary")}
            item["ready"] = bool(l.get("embed"))
            if member:
                item["embed"] = l.get("embed") or ""
            lessons.append(item)
        lib.append({"module": mod.get("module", ""),
                    "lessons": lessons})

    m, y = PLANS["monthly"]["amount"], PLANS["yearly"]["amount"]
    state = {
        "member": member,
        "email": login["e"] if login else "",
        "signedInNoPlan": bool(login) and not member,
        "library": lib,
        "plans": {"monthly": m, "yearly": y},
        "ready": stripe_ready(),
    }
    page = (p.read_text()
            .replace("{{STATE}}",
                     json.dumps(state).replace("</", "<\\/"))
            .replace("{{PRICE_MONTH}}", f"{m:,}")
            .replace("{{PRICE_YEAR}}", f"{y:,}")
            .replace("{{YEAR_PER_MONTH}}", f"{y / 12:,.2f}")
            .replace("{{YEAR_SAVES}}", f"{max(0, m * 12 - y):,}")
            .replace("{{LESSON_COUNT}}",
                     str(sum(len(x["lessons"]) for x in lib)))
            .replace("{{MODULE_COUNT}}", str(len(lib))))
    return HTMLResponse(page, headers={"cache-control": "no-store"})


async def checkout(request):
    if not stripe_ready():
        return _err(503, "Subscriptions aren't open yet. Please email "
                         f"{CONTACT_EMAIL} to get access.")
    body = await _json(request)
    plan = PLANS.get(str(body.get("plan", "")))
    email = _clean_email(body.get("email"))
    pw = str(body.get("password", ""))
    if not plan:
        return _err(400, "Please choose the monthly or yearly plan.")
    if not email:
        return _err(400, "Please enter a valid email address.")
    if len(pw) < 8:
        return _err(400, "Please choose a password of at least "
                         "8 characters.")
    if _too_many(request, limit=20):
        return _err(429, "Too many attempts. Please wait a few "
                         "minutes and try again.")
    try:
        cust = await find_customer(email)
        if cust and await has_active_plan(cust["id"]):
            return _err(409, "This email already has an active "
                             "subscription. Please sign in instead.")
        meta = {"metadata[pcs_pw]": hash_password(pw),
                "metadata[source]": "training-library"}
        if cust:
            await stripe("POST", f"/customers/{cust['id']}", data=meta)
            cid = cust["id"]
        else:
            cust = await stripe("POST", "/customers",
                                data={"email": email, **meta})
            cid = cust["id"]
        base = base_url(request)
        session = await stripe("POST", "/checkout/sessions", data={
            "mode": "subscription",
            "customer": cid,
            "line_items[0][quantity]": 1,
            "line_items[0][price_data][currency]": "usd",
            "line_items[0][price_data][unit_amount]":
                plan["amount"] * 100,
            "line_items[0][price_data][recurring][interval]":
                plan["interval"],
            "line_items[0][price_data][product_data][name]":
                f"P-Card Compliance Training Library ({plan['label']})",
            "allow_promotion_codes": "true",
            "success_url": base + "/training/welcome"
                                  "?session_id={CHECKOUT_SESSION_ID}",
            "cancel_url": base + "/training?canceled=1",
        })
    except (StripeError, httpx.HTTPError):
        return _err(502, "We couldn't start checkout. Please try "
                         "again in a minute.")
    return JSONResponse({"url": session["url"]})


async def welcome(request):
    sid = request.query_params.get("session_id", "")
    if not sid.startswith("cs_"):
        return RedirectResponse("/training", status_code=303)
    try:
        s = await stripe("GET", f"/checkout/sessions/{sid}")
        if s.get("status") != "complete" or not s.get("customer"):
            return RedirectResponse("/training?canceled=1",
                                    status_code=303)
        cust = await stripe("GET", f"/customers/{s['customer']}")
    except (StripeError, httpx.HTTPError):
        return RedirectResponse("/training?error=1", status_code=303)
    _active_cache[cust["id"]] = (time.time() + CHECK_CACHE_SECONDS, True)
    resp = RedirectResponse("/training?welcome=1", status_code=303)
    return set_login(resp, request, cust["id"], cust.get("email", ""))


async def login(request):
    if _too_many(request):
        return _err(429, "Too many sign-in attempts. Please wait "
                         "15 minutes and try again.")
    if not stripe_ready():
        return _err(503, "Sign-in isn't available yet.")
    body = await _json(request)
    email = _clean_email(body.get("email"))
    pw = str(body.get("password", ""))
    if not email or not pw:
        return _err(400, "Please enter your email and password.")
    try:
        cust = await find_customer(email)
    except (StripeError, httpx.HTTPError):
        return _err(502, "Sign-in is temporarily unavailable. "
                         "Please try again.")
    stored = ((cust or {}).get("metadata") or {}).get("pcs_pw", "")
    if not cust or not check_password(pw, stored):
        return _err(401, "That email and password don't match.")
    active = await is_member(cust["id"])
    resp = JSONResponse({"ok": True, "member": active})
    return set_login(resp, request, cust["id"], email)


async def logout(request):
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE, path="/")
    return resp


async def portal(request):
    who = current_login(request)
    if not who:
        return _err(401, "Please sign in first.")
    try:
        s = await stripe("POST", "/billing_portal/sessions", data={
            "customer": who["c"],
            "return_url": base_url(request) + "/training",
        })
    except (StripeError, httpx.HTTPError):
        return _err(502, "The billing page isn't available right "
                         f"now. Please email {CONTACT_EMAIL}.")
    _active_cache.pop(who["c"], None)
    return JSONResponse({"url": s["url"]})


async def set_password(request):
    """Signed-in members can change their password."""
    who = current_login(request)
    if not who:
        return _err(401, "Please sign in first.")
    body = await _json(request)
    pw = str(body.get("password", ""))
    if len(pw) < 8:
        return _err(400, "Please choose a password of at least "
                         "8 characters.")
    try:
        await stripe("POST", f"/customers/{who['c']}",
                     data={"metadata[pcs_pw]": hash_password(pw)})
    except (StripeError, httpx.HTTPError):
        return _err(502, "Couldn't update your password. "
                         "Please try again.")
    return JSONResponse({"ok": True})


TRAINING_ROUTES = [
    Route("/training", training_page),
    Route("/training/welcome", welcome),
    Route("/api/training/checkout", checkout, methods=["POST"]),
    Route("/api/training/login", login, methods=["POST"]),
    Route("/api/training/logout", logout, methods=["POST"]),
    Route("/api/training/portal", portal, methods=["POST"]),
    Route("/api/training/password", set_password, methods=["POST"]),
]
