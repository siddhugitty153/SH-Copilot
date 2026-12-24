# SH-Copilot — Starr Health Claims Adjudication Copilot

Automated health insurance claims extraction, fraud/inconsistency detection, and policy-clause adjudication service built for the Starr Health claims pack (India AI Open, Round 2, FDE Scale).

## Architecture
- **`backend/app/services/soap_adapter.py`**: SOAP 1.1 client for Starr Health Core (`Login`, `GetPolicy`, `SubmitClaimDecision`, `GetClaimStatus`) with Redis/memory session cache, auto re-auth, `0.5s` `BUSY` backoff, and idempotent `RequestId`.
- **`backend/app/services/ingestion.py`**: Single-call batched VLM extraction (`PyMuPDF` 150 DPI JPEG + `gemini-3.5-flash-lite` / OpenAI) with `SHA-256`/`dHash` deduplication, `retryDelay` backoff, and handwritten Hindi (`raw_hindi_text`) support.
- **`backend/app/services/rules_engine.py` + `policy_rules.json`**: Date-versioned deterministic policy engine (`SMART`, `FAMILY`, `SENIOR`, plus `2027-01-01` M7 day-care & non-network co-pay rules).
- **`backend/app/services/fraud.py`**: Cross-claim `duplicate_bill`, `impossible_dates`, `total_mismatch`, and `name_age_mismatch`.
- **`backend/app/main.py` & `frontend/`**: FastAPI gateway (`/api/eval/claims`, `/api/claims/*`) + Next.js Split-Screen Officer Workbench with clickable source-page links, document image viewer, 5-officer profile switcher, audit trail, and grounded claim chat.

## Evaluation Results (Before & After M7)

| Suite | Before M7 | After M7 (`2026-12-24`) |
|---|---|---|
| **20-Claim Gold Set (`run_evals.py`)** | `20/20` decision, `20/20` payable (`MAE ₹0.10`), `98.75%` Field F1, `9.51s` avg | `20/20` decision, `20/20` payable (`MAE ₹0.10`), `98.75%` Field F1 |
| **M7 Suite (`scripts/eval_m7.py`)** | — | **`5/5` passed** (day-care, non-network, combined 30% cap, `2027-01-01` cut-off) |
| **60-Claim Batch (`run_all_60.py`)** | `60/60` succeeded, `0` invariant violations, `8.42s` avg | `60/60` preserved (pre-2027 rules) |
| **Unit Tests (`pytest`)** | `8/8` passed | **`12/12` passed** |

## Quickstart
```bash
cp .env.example .env
# Add GEMINI_API_KEY (or OPENAI_API_KEY)
docker compose up --build
```
Or locally:
```bash
uvicorn app.main:app --app-dir backend --port 8000
cd frontend && npm run dev
```

## Evaluation Hook (`ENABLE_EVAL_HOOK=true`)
- `POST /api/eval/claims` with `{"claim_id", "policy_number", "files": [...], "network": true}` → `{"status_url"}`
- `GET {status_url}` → `{"status": "queued|processing|ready|failed", "result": {"decision", "claim_type", "payable_amount", "fields", "fraud_flags"}}`
