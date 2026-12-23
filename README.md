# P-Card Solutions - Free P-Card Compliance Audit

A free website where anyone can upload a South Carolina P-Card monthly
reconciliation packet and get a compliance score, a line-by-line checklist,
and a PDF report. No account needed.

## How it works

1. A visitor uploads the statement, receipts and forms (any order).
2. Claude reads the documents and pulls out the facts: transactions, MCC
   codes, receipts, and signatures. It makes no pass/fail decisions.
3. `scoring.py` scores nine checks with fixed rules (A, E1, E5, E10, F, H, I, J, K).
4. The visitor sees the results and can download a PDF report.

## Files

| File | What it does |
|---|---|
| app.py | The server: upload, AI call, limits, PDF download |
| index.html | The web page |
| style.css | The page design |
| render_pdf.py | Builds the PDF report |
| scoring.py | Pass/fail rules (no AI) |
| mcc_lookup.json | Blocked / unblocked / restricted-lodging MCC codes |
| logo.png | Logo |
| Dockerfile, requirements.txt | How Render builds the server |

## Render environment variables

| Name | Value |
|---|---|
| ANTHROPIC_API_KEY | Required. Your key from console.anthropic.com |
| SECRET_KEY | Required. Any long random string |
| AUDITS_PER_VISITOR_PER_DAY | Optional, default `5` |
| DAILY_AUDIT_LIMIT | Optional, default `100` audits for the whole site per day |
| MAX_PAGES | Optional, default `40` pages per audit |
| MAX_UPLOAD_MB | Optional, default `25` MB per audit |

No database or disk is needed. Nothing is stored.

## Cost

Each audit costs roughly 10-15 cents in API fees. The daily site limit caps
the worst case (100 audits is about $10-15 a day). Also set a monthly spend
limit in the Anthropic console under Billing -> Limits.

## Checking it

Open `/health`: `api_key_configured` and `secret_key_configured` should both
be `true`. `audits_today` shows how many audits have run since midnight UTC.

## Privacy

Uploaded files are held in memory only while the audit runs and are never
written to disk. The PDF is built from a signed copy of the results, so no
second AI call is needed and a report can't be altered.
