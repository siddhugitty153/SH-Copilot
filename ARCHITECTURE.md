# SH-Copilot — System Architecture & Data Model

## 1. System Architecture Diagram

```mermaid
flowchart LR
    UI["Next.js Officer Workbench<br/>(Vercel)"]
    GRADER["Automated Eval Grader<br/>(POST /api/eval/claims)"]
    API["FastAPI Gateway<br/>(Render Web Service)"]
    ASYNC["Async Task Runner<br/>(Inline asyncio / Celery)"]
    VLM["Batched VLM Extractor<br/>(PyMuPDF 150 DPI JPEG + Gemini)"]
    RULES["Deterministic Rules Engine<br/>(Date-Versioned + Policy RAG + Fraud)"]
    SOAP["Legacy SOAP Core Adapter<br/>(Session Cache + Retries + Idempotency)"]
    DB[("Supabase PostgreSQL<br/>(claims, document_pages, line_items, audit_logs)")]

    UI <-->|"REST / JSON"| API
    GRADER -->|"POST /api/eval/claims<br/>GET /api/eval/claims/{id}"| API
    API -->|"202 Accepted + Queue"| ASYNC
    ASYNC --> VLM
    ASYNC -->|"GetPolicy"| SOAP
    VLM -->|"ExtractedDocument + Hashes"| RULES
    RULES -->|"Adjudicated Result & Citations"| DB
    API <--> DB
    API <-->|"SubmitClaimDecision / GetClaimStatus"| SOAP
```

---

## 2. Data Model (Supabase PostgreSQL)

Defined in [backend/app/db/models.py](backend/app/db/models.py):

| Table | Key Columns | Purpose & Relationships |
|---|---|---|
| **`claims`** | `claim_id (PK)`, `policy_number`, `policy_type`, `network`, `status`, `progress_pct`, `decision`, `payable_amount`, `total_billed`, `extracted_fields (JSON)`, `fraud_flags (JSON)`, `policy_citations (JSON)`, `reason`, `soap_sync_status`, `soap_idempotency_key`, `created_at`, `completed_at` | Primary claim record. Stores `_claim_type` (`inpatient` / `daycare`) and `_sources` inside `extracted_fields` for UI source-page linking. |
| **`document_pages`** | `id (PK)`, `claim_id (FK -> claims.claim_id)`, `filename`, `page_number`, `doc_type`, `sha256_hash`, `phash`, `raw_ocr_json (JSON)` | Stores per-page classification, full extracted OCR JSON, and `SHA-256` / `dHash` fingerprints for cross-claim `duplicate_bill` detection. |
| **`line_items`** | `id (PK)`, `claim_id (FK -> claims.claim_id)`, `description`, `category`, `billed_amount`, `payable_amount`, `deduction_reason`, `policy_clause_ref`, `source_file`, `source_page` | Stores per-line financial breakdown, clause reference, and source file/page pointer. |
| **`audit_logs`** | `id (PK)`, `claim_id`, `actor_type`, `actor_id`, `action`, `previous_state (JSON)`, `new_state (JSON)`, `reason`, `timestamp` | Append-only audit trail recording every `queued`, `adjudicated`, `officer_approved`, `officer_override`, `soap_reconciled`, and `failed` event. |

---

## 3. Key Architectural Trade-offs

1. **Deterministic Date-Versioned Python Rules vs. LLM-Only Adjudication:**
   - The Vision LLM handles *only* unstructured document parsing (`ingestion.py`) and read-only claim Q&A (`chat.py`). All financial calculations—waiting periods, room-rent caps, proportionate deductions, sub-limits, co-pays, and `2027-01-01` M7 rules—execute in deterministic Python (`rules_engine.py` + `policy_rules.json`), achieving ₹0.10 MAE and guaranteeing in-queue 2026 claims are unaffected by 2027 rule updates.
2. **Inline `asyncio` Execution on Render Free Tier vs. Separate Celery Workers:**
   - The codebase supports both (`TASK_MODE=celery` via `docker-compose.yml` for multi-worker on-prem/VM deployments, and `TASK_MODE=inline` via `asyncio.create_task` on Render's free tier). Running `inline` avoids needing a separate paid Redis + Celery worker instance while preserving non-blocking `202 Accepted` responses.
3. **Handling Slow & Expiring SOAP Sessions:**
   - `soap_adapter.py` runs `GetPolicy` concurrently with VLM extraction, caches policy lookups (10-min TTL) and `SessionToken`s (refreshing before the 5-min / 25-call limit or on `SESSION_EXPIRED`), uses `0.5s * (attempt + 1)` backoff on `Core system busy`, and passes idempotent `RequestId`s on `SubmitClaimDecision`.
4. **Storing Source Metadata & Hashes for Auditability:**
   - Every rendered page stores its `sha256_hash`, `phash`, `raw_ocr_json`, and JPEG image, while `extracted_fields._sources` and `line_items` record `(source_file, source_page)`. Within-claim identical scans are deduplicated without false alarms, while cross-claim duplicates are caught via `sha256_hash`, `final_bill` `phash == 0`, and `(patient_name, bill_number, stated_total)` fingerprints.
