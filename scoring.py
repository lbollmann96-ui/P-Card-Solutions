"""
Deterministic P-Card compliance scoring.

This is a line-for-line port of the scoreAudit()/mccLookup()/normalizeVendor()/
detectSplitTransactions() logic from agent_demo.html (the version already
verified against a real Citadel packet). Claude's job is ONLY to extract facts
into the `extraction` dict shape below - all compliance judgment happens here,
in plain deterministic Python, so results never depend on model discretion.
"""
import json
import re
from pathlib import Path

STL = 2500.00

_MCC_PATH = Path(__file__).parent / "mcc_lookup.json"
with open(_MCC_PATH) as f:
    MCC_DATA = json.load(f)


def mcc_lookup(mcc):
    """Look up an MCC against all three reference lists independently.
    A code can appear on more than one list at once (e.g. a hotel MCC that is
    both blocked AND restricted-lodging) - never treat these as mutually
    exclusive."""
    code = re.sub(r"\D", "", str(mcc or ""))
    code = code.zfill(4)[-4:] if code else ""
    return {
        "code": code,
        "blocked": MCC_DATA.get("blocked", {}).get(code),
        "restricted_lodging": MCC_DATA.get("restricted_lodging", {}).get(code),
        "unblocked": MCC_DATA.get("unblocked", {}).get(code),
    }


def normalize_vendor(name):
    name = (name or "").upper()
    name = re.sub(r"[^A-Z ]", "", name)
    name = re.sub(r"\s+", " ", name).strip()
    # strip trailing store-number-ish single tokens made purely of what's left
    return name


def detect_split_transactions(transactions, stl):
    groups = {}
    for t in transactions:
        key = (t.get("date"), normalize_vendor(t.get("vendor")))
        groups.setdefault(key, []).append(t)

    flagged = []
    for (date, vendor), items in groups.items():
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
    return f"${float(n):.2f}"


def score_audit(extraction):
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
    matched_ids = {r.get("matched_transaction_id") for r in receipts}
    unmatched = [t for t in transactions if t.get("id") not in matched_ids]
    items.append({
        "id": "A", "item": "Documentation",
        "criteria": "Every statement transaction has a matching, itemized receipt in the packet.",
        "compliant": "Y" if not unmatched else "N",
        "notes": (f"All {len(transactions)} statement transaction(s) are matched to a receipt."
                  if not unmatched else
                  "Missing receipt for: " + "; ".join(
                      f"{t.get('vendor')} {money(t.get('amount', 0))} ({t.get('date')})" for t in unmatched)),
    })

    # E1 - Exceeds STL
    over_limit = [t for t in transactions if t.get("amount", 0) > STL]
    stl_ok = len(over_limit) == 0 or bool(docs.get("stlo_form"))
    items.append({
        "id": "E1", "item": "Exceeds STL",
        "criteria": "No single transaction exceeds $2,500 unless a signed STLO form is present in the packet.",
        "compliant": "Y" if stl_ok else "N",
        "notes": ("No transaction exceeds the $2,500 single transaction limit." if not over_limit else (
            f"{len(over_limit)} transaction(s) exceed $2,500 (e.g. {over_limit[0].get('vendor')} {money(over_limit[0].get('amount', 0))}), but a signed STLO form is present in the packet."
            if docs.get("stlo_form") else
            f"{len(over_limit)} transaction(s) exceed $2,500 (e.g. {over_limit[0].get('vendor')} {money(over_limit[0].get('amount', 0))}) and no STLO form is present."
        )),
    })

    # E5 / E10 - MCC-based checks, checked independently (not mutually exclusive)
    lookups = [(t, mcc_lookup(t.get("mcc"))) for t in transactions]

    restricted_hits = [(t, lk) for t, lk in lookups if lk["restricted_lodging"]]
    items.append({
        "id": "E5", "item": "Restricted Lodging",
        "criteria": "No transaction has an MCC on the restricted-lodging list.",
        "compliant": "Y" if not restricted_hits else "N",
        "notes": ("No transaction MCC matched the restricted-lodging list." if not restricted_hits else
                  "; ".join(f"{t.get('vendor')} {money(t.get('amount', 0))} (MCC {lk['code']} - {lk['restricted_lodging']})"
                            for t, lk in restricted_hits)),
    })

    blocked_hits = [(t, lk) for t, lk in lookups if lk["blocked"]]
    blocked_ok = not blocked_hits or bool(docs.get("unblock_email"))
    items.append({
        "id": "E10", "item": "Blocked MCC",
        "criteria": "No transaction has an MCC on the blocked list unless an Unblock Request email is present in the packet.",
        "compliant": "Y" if blocked_ok else "N",
        "notes": ("No transaction MCC matched the blocked list." if not blocked_hits else (
            "; ".join(f"{t.get('vendor')} {money(t.get('amount', 0))} (MCC {lk['code']} - {lk['blocked']})" for t, lk in blocked_hits)
            + (" - Unblock Request email is present in the packet." if docs.get("unblock_email")
               else " and no Unblock Request email is present in the packet.")
        )),
    })

    # F - Split transactions
    split_groups = detect_split_transactions(transactions, STL)
    items.append({
        "id": "F", "item": "Split Transactions",
        "criteria": "No same-day, same-vendor transactions sum above $2,500.",
        "compliant": "Y" if not split_groups else "N",
        "notes": ("No same-day / same-vendor pattern exceeding the STL detected." if not split_groups else
                  "; ".join(f"{g['vendor']} on {g['date']}: {g['count']} transactions totaling {money(g['total'])}" for g in split_groups)),
    })

    # H / I / J - signatures (Claude's visual read, passed through as-is)
    sig_blocks = [
        ("H", "Cardholder Signature", "cardholder"),
        ("I", "Supervisor/Approver Signature", "supervisor"),
        ("J", "Liaison Signature", "liaison"),
    ]
    for id_, label, key in sig_blocks:
        if not docs.get("certification_form"):
            items.append({"id": id_, "item": label,
                          "criteria": f"{label.split(' ')[0]} signature present on the Monthly Certification Form.",
                          "compliant": "N", "notes": "No certification form was found in the packet."})
        else:
            signed = bool(signatures.get(key))
            items.append({"id": id_, "item": label,
                          "criteria": f"{label.split(' ')[0]} signature present on the Monthly Certification Form.",
                          "compliant": "Y" if signed else "N",
                          "notes": "Signature detected in this block." if signed else "No signature detected in this block."})

    # K - Description on receipts
    missing_desc = [r for r in receipts if not r.get("justification_present")]
    items.append({
        "id": "K", "item": "Description on Receipts",
        "criteria": "Short business-purpose description included for each purchase.",
        "compliant": "Y" if not missing_desc else "N",
        "notes": ("All receipts include a business-purpose description." if not missing_desc else
                  "No description on: " + "; ".join(f"{r.get('vendor')} {money(r.get('amount', 0))}" for r in missing_desc)),
    })

    return items


def summarize(items):
    scorable = [i for i in items if i["id"] != "ERROR"]
    compliant_count = sum(1 for i in scorable if i["compliant"] == "Y")
    total = len(scorable)
    pct = round(compliant_count / total * 100) if total else 0
    tier = "pass" if pct == 100 else ("partial" if pct >= 50 else "fail")
    return {"compliant_count": compliant_count, "total": total, "pct": pct, "tier": tier}
