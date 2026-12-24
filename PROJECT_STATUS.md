# SH-Copilot — Project Status & Context Tracker

> **Rule:** Update this file every time a task or phase is completed so full context is preserved across sessions.

## 1. Project Identity & Key Endpoints
- **Project:** Starr Health Claims Copilot (`SH-Copilot`) — India AI Open, Round 2, FDE Scale
- **GitHub Repo (Public):** https://github.com/siddhugitty153/SH-Copilot (`main` branch)
- **Local Repo Path:** `e:\Acciojiobs\SH-Copilot`
- **Raw Dataset Path:** `e:\Acciojiobs` (`claims/`, `policies/`, `claims_index.json`, `gold_set_20.json`)
- **Core SOAP Sandbox:** `https://d1zpa9eaxy19y4.cloudfront.net/core` (`sandbox` / `starr-sandbox`, namespace `http://starrhealth.example/core/v1`)
- **Automated Eval Hook (`ENABLE_EVAL_HOOK=true`):**
  - `POST /api/eval/claims` → `{"status_url": "..."}`
  - `GET /api/eval/claims/{claim_id}` → `{"status": "queued|processing|ready|failed", "result": {"decision", "payable_amount", "fields", "fraud_flags"}}`
- **Key Deadlines:**
  - **M7 Mid-Week Scope Change:** Dec 23, 2026, 10:00 AM IST
  - **Target Submission:** Dec 26, 2026, 8:00 PM IST (Hard cutoff: 11:59 PM IST)

---

## 2. Verified Facts & Calibration Rules
- **SOAP Sandbox Verified (`STH2400074`):** `GetPolicy` returns `Plan` directly (`SMART`, `FAMILY`, `SENIOR`), `MemberName`, `Age`, `Gender`, `DateOfBirth`, `SumInsured`, `FirstPolicyStartDate`. Responses take 2–6s; sessions expire after 5 min or 25 calls; `SubmitClaimDecision` is idempotent with `RequestId`.
- **Gold Set Calibration (`gold_set_20.json`):**
  - `approve` still allows Clause 5.1 non-payable item deductions (e.g., `CLM001`: `total_billed=51950`, `payable_amount=51300` → `approve`).
  - `query` still computes and returns `payable_amount` (e.g., `CLM008`: `query`, `43743`; `CLM016`: `query`, `40000`).
- **Policy Wordings (`policies/*.pdf`):**
  - **3.1 / 3.2:** 30-day initial waiting period (except accidents); 24-month specific waiting period (cataract, inguinal hernia, knee replacement, hysterectomy, kidney stones).
  - **4.1 / 4.2:** Room rent limits (Smart: 1%/2% SI; Family: ₹6k/₹12k; Senior: ₹5k/₹10k) + proportionate deduction on nursing, doctor, surgeon, anaesthetist, OT (not pharmacy/implants/consumables/diagnostics).
  - **4.3:** Cataract sub-limit after other deductions (Smart: ₹40k; Family: ₹35k; Senior: ₹30k).
  - **5.1 / 5.2:** Non-payable items & exclusions.
  - **6.1:** Co-pay after deductions/sub-limits (Smart: 10% if age ≥ 61; Family: 0%; Senior: 20%).
  - **7.4:** Duplicate, altered, or inconsistent documents (`fraud_flags`: `duplicate_bill`, `impossible_dates`, `total_mismatch`, `name_age_mismatch`).

---

## 3. Current State & Phase Progress

| Phase | Description | Status | Notes |
|---|---|---|---|
| **Phase 0** | Repo init, data audit, SOAP discovery | **Done** | Repo created & pushed (`84d5627`); SOAP `GetPolicy` verified live; 3 policy PDFs & `gold_set_20.json` audited. |
| **Phase 1** | `backend/` + `frontend/` + `docker-compose.yml` + Postgres/Redis/Celery + `/api/eval/claims` | **Done** | Restructured into `backend/` + `frontend/`; added SQLAlchemy models (`Claim`, `DocumentPage`, `LineItemRecord`, `AuditLog`), `docker-compose.yml`, Celery task wrapper (with local `inline` fallback), and `test_phase1.py` (3/3 passing). |
| **Phase 2** | M2 Async Ingestion, PyMuPDF + VLM OCR, SHA/pHash hashing | **Done (5/5 Gold Smoke)** | Configured `gemini-3.5-flash-lite` + 503/429 retries, SOAP `BUSY` retry, 95% approve threshold; `eval_gold.py 5` scored **5/5 decision** & **5/5 exact payable**. |
| **Phase 3** | M3 Hybrid Adjudication (`policy_rules.json`, `policy_rag.py`) & M4 Fraud Engine (`fraud.py`) | **Done** | Added `policy_rules.json`, PDF clause indexer `policy_rag.py`, `fraud.py` (fuzzy name/age, cross-claim bill fingerprint, dates, totals), line-item breakdown, and `test_phase3.py` (7/7 tests passing). |
| **Phase 4** | M7 Scope Change + `run_evals.py` (G1) | **Done** | Shipped M7 (`2027-01-01` date versioning, `daycare` claim type, 15% non-network co-pay capped at 30%), `test_m7.py` (12/12 pytest), `eval_m7.py` (5/5), `CHANGELOG.md`, `README.md` before/after metrics, and `run_evals.py 20` (**20/20 decision, 20/20 payable, MAE ₹0.10, F1 98.75%**). |
| **Phase 5** | M6 Resilient SOAP Adapter + G2 Append-Only Audit Trail + Claim Chat | **Done** | Added Redis-backed SOAP session cache + `GetClaimStatus`, Officer APIs (`GET /api/claims`, `GET /api/claims/{id}`, `POST /api/claims/{id}/decision`, `POST /api/claims/{id}/chat`), CORS, and `test_phase5.py` (8/8 tests passing). |
| **Phase 6** | M5 Next.js Officer Workbench UI (split-screen + source-page linking) | **Done** | Built Next.js App Router UI in `frontend/` (`/` queue + `/claims/[claimId]` split-screen with line-item source-page linking, policy citations, approve/override, audit trail, claim chat), `frontend/Dockerfile`, `docker-compose.yml` integration, and verified `npm run build`. |
| **Phase 7** | Live India Deployment (HTTPS), M1 Docs, Smoke Test | **Pending** | `ARCHITECTURE_AND_ROLLOUT.md`, live `run_evals.py` verification. |

---

## 4. Completed Tasks Log
- **[2026-12-21]** Audited `e:\Acciojiobs` dataset (`claims_index.json`, `gold_set_20.json`, all 3 policy PDFs).
- **[2026-12-21]** Probed SOAP sandbox (`/?wsdl`) and verified live `Login` + `GetPolicy('STH2400074')`.
- **[2026-12-21]** Initialized `e:\Acciojiobs\SH-Copilot` git repo, created initial FastAPI + SOAP + adjudicator + extractor scaffold, and pushed commit `84d5627` to `https://github.com/siddhugitty153/SH-Copilot`.
- **[2026-12-22]** Completed **Phase 1**: restructured repo into `backend/`, `frontend/`, `docker-compose.yml`; implemented SQLAlchemy DB models (`Claim`, `DocumentPage`, `LineItemRecord`, `AuditLog`), Celery + inline async worker pipeline, cross-claim hash duplicate check, and `backend/tests/test_phase1.py` (3/3 tests passing).
- **[2026-12-22]** Completed **Phase 3**: added `policy_rules.json`, `policy_rag.py` (exact clause + page + quote citations from policy PDFs), `fraud.py` (duplicate bill fingerprint/hash, impossible dates, total mismatch, fuzzy name/age mismatch), per-line-item breakdown in `rules_engine.py`, and `backend/tests/test_phase3.py` (7/7 total tests passing).
- **[2026-12-22]** Completed **Phase 2**: configured `.env` with `gemini-3.5-flash-lite`, added exponential-backoff retries for Gemini `503`/`429` and SOAP `BUSY`, calibrated 95% `approve` threshold from `CLM002`, and verified `scripts/eval_gold.py 5` (**5/5 decision, 5/5 exact payable**).
- **[2026-12-22]** Created `WORK_SUMMARY.md` documenting completed phases, architecture, and benchmarks.
- **[2026-12-22]** Completed **Phase 5**: added Redis SOAP session cache + `GetClaimStatus` in `soap_adapter.py`, grounded `chat.py`, Officer Queue/Detail/Override/Chat APIs in `main.py`, and `backend/tests/test_phase5.py` (8/8 total tests passing).
- **[2026-12-22]** Completed **Phase 6**: built Next.js Officer Workbench UI (`frontend/`), added `frontend/Dockerfile` + `docker-compose.yml` service, and verified `npm run build`.
- **[2026-12-22]** Ran live concurrent E2E stress test (`scripts/stress_test.py`): `CLM008` (`query`, `43743`, `total_mismatch`) & `CLM016` (`query`, `40000`, `impossible_dates` + `duplicate_bill`) matched gold exactly, planted `CLM999_DUP` caught cross-claim `duplicate_bill`, Officer Chat cited exact clauses; fixed cross-claim pHash false positive on `member_id` templates in `tasks.py`.
- **[2026-12-22]** Built `scripts/run_evals.py` (G1) and ran full 20-claim benchmark (`eval_report.json`, `eval_report.md`): **20/20 payable (±₹1, MAE ₹0.1)**, **18/20 decision** (Name 20/20, Adm 20/20, Dis 19/20). Fixed the only 2 diffs (`CLM007`, `CLM019`) where within-claim duplicate scan pages were being flagged as `duplicate_bill` instead of silently deduplicated.
- **[2026-12-23]** Switched `ingestion.py` to single-call multi-page batching (150 DPI, up to 8 pages/call) + stronger `429` backoff and re-ran `scripts/run_evals.py 20`: **20/20 decision (100%), 20/20 payable (100%, MAE ₹0.10)**, cutting total 20-claim runtime from 11m31s to 5m23s.
- **[2026-12-23]** Added `GetPolicy` memory/Redis cache + `0.5s` SOAP `BUSY` backoff in `soap_adapter.py`, JPEG (q=85) rendering + `retryDelay` parsing in `ingestion.py`.
- **[2026-12-23]** Re-ran `scripts/run_evals.py 20` after latency optimizations: **20/20 decision (100%), 20/20 payable (100%, MAE ₹0.10)**, total runtime **3m12s** (avg **9.51s/claim**, down from 34.45s/claim).
- **[2026-12-23]** Added supporting document image storage & serving (`GET /api/claims/{claim_id}/pages/{page_id}/image`), **Adjudication Conclusion & Rationale** banner, and side-by-side **Supporting Document Image Viewer** in `frontend/`; verified `pytest` (8/8) & `npm run build`.
- **[2026-12-24]** Completed **M1**: wrote `ARCHITECTURE_AND_ROLLOUT.md` covering discovery, architecture, 5-officer shadow→assisted pilot plan, KPIs, India data residency, and risk mitigations.
- **[2026-12-24]** Overhauled `frontend/` Officer Workbench (5-officer Pilot Profile switcher, Queue filters/upload modal/turnaround metrics, Claim Detail header field + line-item source links, zoomable Supporting Document viewer, SOAP Reconcile button), bundled `backend/policies/` for Docker, added `field_level_f1` & `₹ cost/claim` to `run_evals.py`, tightened cross-claim pHash check in `tasks.py`, and achieved **20/20 decision, 20/20 payable (MAE ₹0.10), 98.75% F1, ₹0.08/claim in 2m29s** (8/8 `pytest` + `npm run build` passing).
- **[2026-12-24]** Added Handwritten Hindi (`raw_hindi_text`) support in `models.py`/`ingestion.py`, Payout Waterfall + Prev/Next triage in `frontend/`, and ran **all 60 claims** (`scripts/run_all_60.py` → `all_60_report.md`): **60/60 succeeded (0 errors), Gold 20/20, Avg 8.42s/claim**, catching `duplicate_bill` (`CLM032`, `CLM056`), `name_age_mismatch` (`CLM023`, `CLM049`), `total_mismatch` (`CLM008`, `CLM041`), `impossible_dates` (`CLM016`), and waiting-period `reject`s.
- **[2026-12-24]** Shipped **M7**: date-versioned `2027-01-01` rules (`daycare` claim type + 15% non-network co-pay capped at 30%), `"claim_type"` in eval hook, UI badges & network toggle, `test_m7.py` (12/12 pytest), `eval_m7.py` (5/5), `CHANGELOG.md`, and before/after metrics in `README.md`.

## 5. Immediate Next Step
1. Run full 20-claim `scripts/eval_gold.py 20` / `run_evals.py` and implement **Phase 4 (M7)** when the mid-week scope change unlocks (Dec 23, 10:00 AM IST).
2. Finalize **Phase 7** (`ARCHITECTURE_AND_ROLLOUT.md` + live India HTTPS deployment + smoke test).
3. Update `PROJECT_STATUS.md` and commit/push.
