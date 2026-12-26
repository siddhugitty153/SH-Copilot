# SH-Copilot — Starr Health Claims Adjudication Copilot

AI-assisted health insurance claims ingestion, fraud detection, and deterministic policy-clause adjudication copilot built for Starr Health (India AI Open, Round 2, FDE Scale).

## Live Links
- **Frontend (Vercel Officer Workbench):** https://sh-copilot-kbg9w4eqy-siddhu-686a.vercel.app
- **Backend API (Render):** https://sh-copilot-api.onrender.com
- **Health Check:** `GET https://sh-copilot-api.onrender.com/health`
- **Automated Eval Hook:** `POST https://sh-copilot-api.onrender.com/api/eval/claims`
- **Interactive Swagger Docs:** https://sh-copilot-api.onrender.com/docs

## Quick Ways to Test (Live)
1. **Officer Workbench UI:** Open https://sh-copilot-kbg9w4eqy-siddhu-686a.vercel.app in an incognito window—7 pre-processed claims (`CLM001`, `CLM002`, `CLM003`, `CLM008`, `CLM013`, `CLM016`, `CLM032`) are already loaded. Click any claim to inspect the Payout Waterfall, source-page links, document viewer, **Ask SH-Copilot**, and Approve/Override + SOAP push, or click **`+ Upload Claim`** to submit your own files.
2. **Automated Eval Hook (`curl`):**
   ```bash
   # 1. Health check
   curl https://sh-copilot-api.onrender.com/health

   # 2. Submit a claim for async evaluation
   curl -X POST https://sh-copilot-api.onrender.com/api/eval/claims \
     -H "Content-Type: application/json" \
     -d '{"claim_id":"TEST_01","policy_number":"STH2400074","files":["<file_url>"],"network":true}'

   # 3. Poll result
   curl https://sh-copilot-api.onrender.com/api/eval/claims/TEST_01
   ```

## Test Logins
- **No login or API key is required** to access the Officer Workbench UI or the `/api/eval/claims` evaluation endpoints (public evaluation access; `/api/eval/claims` is enabled via `ENABLE_EVAL_HOOK=true`).
- The Officer Workbench includes a **Pilot Profile switcher** (5 pilot officers) in the top bar that tags `actor_id` in `audit_logs` without blocking reviewers behind a login screen.
- Internal SOAP sandbox credentials (`sandbox` / `starr-sandbox`) are configured via environment variables in [backend/app/config.py](backend/app/config.py).

## Local Setup
1. Copy `.env.example` to `.env` and set `GEMINI_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. **Backend (FastAPI):**
   ```bash
   pip install -r backend/requirements.txt
   uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
   ```
3. **Frontend (Next.js):**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Open http://localhost:3000 (or run the full stack via `docker compose up --build`).

## Feature Status

| Requirement | Status | Summary |
|---|---|---|
| **M1** Discovery, architecture & rollout | **Done** | [ARCHITECTURE.md](ARCHITECTURE.md) (system diagram, data model, 5-officer pilot, KPIs, India residency, risks). |
| **M2** Ingestion pipeline | **Done** | Multi-file upload (`POST /api/claims/upload`, `POST /api/eval/claims`), page classification, batched 150 DPI JPEG VLM extraction, async retries & progress. |
| **M3** Adjudication | **Done** | Deterministic rules (`rules_engine.py`, `policy_rules.json`), PDF clause citations (`policy_rag.py`), per-line payable & reason. |
| **M4** Fraud & quality signals | **Done** | Cross-claim `duplicate_bill` (SHA-256 + bill fingerprint), `impossible_dates`, `total_mismatch`, `name_age_mismatch`. |
| **M5** Officer workbench | **Done** | Queue with search & filters, turnaround metrics, split-screen Claim Detail, header & line-item source-page links, zoomable scans, logged overrides. |
| **M6** Core SOAP integration | **Done** | Session cache, auto re-login on expiry, `0.5s` `BUSY` backoff, idempotent `SubmitClaimDecision`, `GetClaimStatus` reconcile. |
| **M7** Change request (`2027-01-01`) | **Done** | Date-versioned rules (`admission_date >= 2027-01-01`), `daycare` claim type (exempt from 4.1/4.2 room cap), `15%` non-network co-pay (30% cap), [CHANGELOG.md](CHANGELOG.md). |
| **G1** Reproducible evals | **Done** | [scripts/run_evals.py](scripts/run_evals.py) & [scripts/eval_m7.py](scripts/eval_m7.py) (`eval_report.md`, `all_60_report.md`). |
| **G2** Audit trail | **Done** | Append-only `audit_logs` table for all automated and officer decisions. |
| **Bonus** | **Done** | Grounded single-claim Officer Chat (`POST /api/claims/{id}/chat`), `docker-compose.yml` on-prem stack, Hindi (`raw_hindi_text`) extraction support. |

## Evaluation Results (Before & After M7)

| Suite | Before M7 | After M7 (`2026-12-24`) |
|---|---|---|
| **20-Claim Gold Set (`run_evals.py`)** | `20/20` decision, `20/20` payable (`MAE ₹0.10`), `98.75%` Field F1, `9.51s` avg | `20/20` decision, `20/20` payable (`MAE ₹0.10`), `98.75%` Field F1 |
| **M7 Suite (`scripts/eval_m7.py`)** | — | **`5/5` passed** (day-care, non-network, 30% cap, `2027-01-01` cut-off) |
| **60-Claim Batch (`run_all_60.py`)** | `60/60` succeeded, `0` invariant violations, `8.42s` avg | `60/60` preserved (pre-2027 rules) |
| **Unit Tests (`pytest`)** | `8/8` passed | **`12/12` passed** |

> **Latency / TAT Note:** First claim after idle includes SOAP `Login` (~20s); warm steady-state claims run in **~8–10s** (`GetPolicy` + single-call batched VLM in parallel). Occasional spikes reflect transient SOAP `Core system busy` or Gemini Free-Tier (15 RPM) `retryDelay` backoffs.

## AI Usage Log
- AI coding assistants (Gemini / Antigravity) were used to accelerate FastAPI/Next.js scaffolding, debug transient rate-limit and perceptual-hash edge cases, and generate pytest/evaluation harnesses.
- All policy rule interpretations, deterministic adjudication math, `2027-01-01` M7 date-versioning, SOAP session/retry design, and live Render + Supabase + Vercel deployment verification were designed, reviewed, and tested end-to-end by the author.
