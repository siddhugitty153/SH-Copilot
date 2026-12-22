# SH-Copilot — Detailed Work Summary

**Repository:** https://github.com/siddhugitty153/SH-Copilot (`main` branch)  
**Local Workspace:** `e:\Acciojiobs\SH-Copilot`  
**Last Updated:** 2026-12-22  

---

## 1. Completed Phases Overview

| Phase | Scope | Status | Key Outcome |
|---|---|---|---|
| **Phase 0** | Repo setup, dataset & policy audit, SOAP discovery | Done | Audited `claims_index.json`, `gold_set_20.json`, 3 policy PDFs; verified live SOAP `GetPolicy`. |
| **Phase 1** | Project structure, DB models, Celery/inline worker, Eval Hook | Done | `backend/`, `frontend/`, `docker-compose.yml`, SQLAlchemy models, `POST /api/eval/claims` & `GET /api/eval/claims/{claim_id}`. |
| **Phase 2** | VLM OCR ingestion, retry resilience, gold-set calibration | Done (5/5 smoke) | `gemini-3.5-flash-lite` + `503`/`429` retries, SOAP `BUSY` retries, 95% `approve` threshold; `eval_gold.py 5` scored **5/5 decision, 5/5 exact payable**. |
| **Phase 3** | Hybrid adjudication (`policy_rules.json`, `policy_rag.py`) & Fraud Engine | Done | Clause-level PDF citations, `fraud.py` (all 4 fraud flags), line-item breakdown, `7/7` unit tests passing. |

---

## 2. Implemented Architecture & Modules

### 2.1 API & Automated Evaluation Hook (`backend/app/main.py`)
- **`GET /health`**: Reports service status, `eval_hook_enabled`, and `task_mode` (`inline` or `celery`).
- **`POST /api/eval/claims`** (gated by `ENABLE_EVAL_HOOK=true`, returns `202 Accepted`):
  - Accepts `{"claim_id", "policy_number", "files": [...], "network": true}`.
  - Persists `Claim` (`status="queued"`) and appends `"queued"` event to `AuditLog`.
  - Dispatches to Celery (`process_claim_task.delay`) or inline `asyncio` background task.
  - Returns `{"status_url": "/api/eval/claims/{claim_id}"}`.
- **`GET /api/eval/claims/{claim_id}`**:
  - Returns `{"status": "queued|processing|ready|failed", "result": {"decision", "payable_amount", "fields", "fraud_flags", "reason", "policy_clauses"}}`.

### 2.2 Database Layer (`backend/app/db/models.py`, `backend/app/db/session.py`)
- **`claims`**: Stores `claim_id`, `policy_number`, `policy_type`, `network`, `status`, `progress_pct`, `decision`, `payable_amount`, `total_billed`, `extracted_fields`, `fraud_flags`, `policy_citations`, `reason`, `soap_sync_status`, `soap_idempotency_key`, timestamps.
- **`document_pages`**: Stores per-page `doc_type`, `sha256_hash`, `phash` (dHash), and `raw_ocr_json` for cross-claim duplicate detection and source-page linking.
- **`line_items`**: Stores per-item `billed_amount`, `payable_amount`, `deduction_reason`, `policy_clause_ref`, `source_file`, and `source_page`.
- **`audit_logs`**: Append-only audit log for `"queued"`, `"adjudicated"`, and `"failed"` state transitions.
- Defaults to SQLite (`sh_copilot.db`) for local development and PostgreSQL 16 in `docker-compose.yml`.

### 2.3 Vision OCR & Document Ingestion (`backend/app/services/ingestion.py`)
- Downloads remote claim files (`download_claim_files`) with HTTP redirects and timeouts.
- Renders PDFs to 200 DPI PNGs via `PyMuPDF` (`fitz`) and auto-orients photos via Pillow EXIF (`ImageOps.exif_transpose`).
- Computes `SHA-256` and perceptual `dHash` on every page to detect and skip within-claim duplicate pages.
- Extracts structured JSON (`ExtractedDocument` + `LineItem`s) via `gemini-3.5-flash-lite` (or OpenAI `gpt-4o-mini`) with exponential-backoff retries (up to 4 attempts) on `503`/`429` transient errors.

### 2.4 SOAP Core Adapter (`backend/app/services/soap_adapter.py`)
- Async SOAP 1.1 client for `https://d1zpa9eaxy19y4.cloudfront.net/core` (`http://starrhealth.example/core/v1`).
- Implements `Login`, `GetPolicy`, and idempotent `SubmitClaimDecision` (using `RequestId`).
- Automatically refreshes expired sessions (5-min / 25-call limit or `SESSION_EXPIRED` fault) and retries up to 6 times with backoff on `Core system busy` / `SYSTEM_BUSY`.

### 2.5 Deterministic Policy Engine & RAG (`backend/app/services/rules_engine.py`, `backend/app/services/policy_rag.py`, `backend/app/rules_config/policy_rules.json`)
- **Versioned Policy Config (`policy_rules.json`)**: Encodes limits and co-pay rules for `SMART`, `FAMILY`, and `SENIOR`.
- **Registry Pattern (`CLAIM_TYPE_HANDLERS`)**: Extensible handler registry (currently handling `cataract` sub-limits, ready for the M7 mid-week scope change).
- **Deterministic Math**:
  1. Waiting periods: 30-day initial (3.1, except accidents) and 24-month specific (3.2).
  2. Exclusions: Treatment outside India (5.2).
  3. Non-payable items: Admission kit, toiletries, attendant/diet charges, documentation, gloves, telephone, cosmetic (5.1).
  4. Room rent cap (4.1) and proportionate deduction (4.2) on nursing, doctor, surgeon, anaesthetist, and OT charges (leaving pharmacy/implants/consumables/diagnostics unreduced).
  5. Disease sub-limits (4.3 Cataract: ₹40k / ₹35k / ₹30k).
  6. Co-pay (6.1: Smart 10% if age ≥ 61; Family 0%; Senior 20%) and Sum Insured cap (1.3).
- **Gold-Set Calibrations**:
  - `approve` applies when `payable_amount / total_billed >= 0.95` (minor Clause 5.1 consumables deducted); `< 0.95` maps to `partial`.
  - `query` still computes and returns `payable_amount` alongside `fraud_flags`.
- **Policy Clause Citations (`policy_rag.py`)**: Extracts exact `{clause_id, page, quote}` citations from the 3 policy PDFs (with fallback snippets when PDFs are not mounted).

### 2.6 Fraud & Inconsistency Engine (`backend/app/services/fraud.py`)
- **`duplicate_bill`**: Within-claim SHA-256 / dHash (Hamming distance ≤ 4), cross-claim DB SHA-256 / dHash (Hamming distance ≤ 6), duplicate bill numbers within a claim, and cross-claim `(patient_name, bill_number, stated_total)` fingerprint matching.
- **`impossible_dates`**: `discharge_date < admission_date` or conflicting admission/discharge dates across documents.
- **`total_mismatch`**: `abs(sum(line_items) - stated_total) > 5.0`.
- **`name_age_mismatch`**: Fuzzy name similarity (`SequenceMatcher < 0.80`) or age delta `> 2` years against core `GetPolicy` member details.

---

## 3. Verification & Benchmarks Run

- **Unit Tests (`python -m pytest E:\Acciojiobs\SH-Copilot\backend\tests -v`):** **7/7 passed**
  - `test_phase1.py`: `/health`, 404 eval contract, `CLM001` `approve` with Clause 5.1 non-payables, `query` with computed `payable_amount`.
  - `test_phase3.py`: Policy PDF RAG citations, proportionate deduction + line-item breakdown, 3.1/3.2 waiting-period rejections, all 4 `fraud_flags`.
- **Live Gold-Set Smoke (`python scripts/eval_gold.py 5`):** **5/5 decision accuracy, 5/5 exact payable accuracy**
  - `CLM001`: `approve`, `51,300` (PASS)
  - `CLM002`: `partial`, `29,900` (PASS)
  - `CLM003`: `partial`, `83,767` (PASS)
  - `CLM004`: `approve`, `35,700` (PASS)
  - `CLM005`: `partial`, `33,733` (PASS)

---

## 4. Remaining Work
1. **Run full 20-claim gold benchmark** (`scripts/eval_gold.py 20` / `run_evals.py` report).
2. **Phase 5 (M6)**: Redis-backed SOAP session cache for multi-worker Celery, `GetClaimStatus` reconciliation, Officer Queue/Detail/Override APIs, and grounded `POST /api/claims/{claim_id}/chat`.
3. **Phase 6 (M5)**: Next.js Officer Workbench UI in `frontend/` (queue view, split-screen PDF/image viewer with source-page linking, approve/override with mandatory reason).
4. **Phase 4 (M7)**: Implement mid-week scope change (Dec 23, 10:00 AM IST) and document before/after metrics in `CHANGELOG.md`.
5. **Phase 7 (Deployment & M1)**: Deploy `docker-compose.yml` to an India-region VM with HTTPS + `ENABLE_EVAL_HOOK=true`, finalize `ARCHITECTURE_AND_ROLLOUT.md`, and run live smoke tests.
