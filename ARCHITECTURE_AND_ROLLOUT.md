# SH-Copilot — Discovery, Architecture & Rollout Plan (M1)

**System:** Starr Health Claims Copilot (`SH-Copilot`)  
**Target Scale:** 40,000 claims/month (~1,330/day) | 10–40 pages/claim  
**Target Turnaround Time (TAT):** < 4 hours end-to-end (down from 4 days)  

---

## 1. Discovery & Operational Bottlenecks
Manual adjudication of health insurance claims suffers from four primary bottlenecks:
1. **Unstructured, noisy packets:** Mixed scanned PDFs, skewed phone photos, handwritten prescriptions, and duplicate scan pages with uninformative filenames (`scan_01.pdf`, `IMG_4265.jpg`).
2. **Error-prone manual math:** Calculating Clause 4.1 room-rent caps, Clause 4.2 proportionate deductions across associate charges (while sparing pharmacy/implants/diagnostics), Clause 4.3 disease sub-limits, Clause 5.1 non-payables, and Clause 6.1 co-pays under time pressure.
3. **Cross-claim fraud blindness:** Officers reviewing one packet at a time cannot easily detect a bill reused across different claims (`duplicate_bill`) or subtle line-item arithmetic tampering (`total_mismatch`).
4. **Legacy SOAP Core latency:** Synchronous lookups and decision submissions against the SOAP/XML core take 2–6s per call and fail on 5-min / 25-call session expiry or `Core system busy` faults.

**Core Design Principle:** Separate **unstructured perception** (Vision LLM) from **financial arithmetic** (100% deterministic Python rules engine). The LLM never computes payable amounts.

---

## 2. System Architecture

```text
[Next.js Officer Workbench]         [Automated Eval Hook: POST /api/eval/claims]
            │                                             │
            └──────────────────────┬──────────────────────┘
                                   ▼
                     [FastAPI Gateway + Pydantic v2]
                                   │
                    (Enqueue Job)  ▼  (Poll Status)
                         [Redis + Celery Workers]
                                   │
     ┌─────────────────────────────┼─────────────────────────────┐
     ▼                             ▼                             ▼
[M2: Ingestion & VLM]      [M3/M4: Rules, RAG & Fraud]   [M6: SOAP Core Adapter]
- PyMuPDF (150 DPI JPEG)   - Deterministic Python Math   - Redis Session Cache
- SHA-256 & dHash Dedup    - policy_rules.json + Registry- Auto Re-Auth on Expiry
- Single-Call Batched VLM  - Policy PDF Clause Indexer   - Idempotent RequestId
- Stored Page JPEGs        - Cross-Claim Fraud Signals   - 0.5s BUSY Backoff
     │                             │                             │
     └─────────────────────────────┴─────────────────────────────┘
                                   ▼
        [PostgreSQL: claims, document_pages, line_items, audit_logs]
```

### Key Architectural Choices
- **Single-Call Batched VLM Extraction:** Renders unique pages to 150 DPI JPEG (q=85) and extracts all pages of a claim in a single `gemini-3.5-flash-lite` call (~9.5s avg/claim, zero per-page API fan-out).
- **Deterministic Rules Engine + Registry Pattern (`CLAIM_TYPE_HANDLERS`):** Versioned `policy_rules.json` + decorator-registered handlers allow new claim types and co-pay rules (M7) to be added without modifying core arithmetic.
- **Append-Only Audit Trail (G2):** Every automated adjudication, officer confirmation, override (with mandatory `override_reason`), and SOAP push is recorded in `audit_logs`.

---

## 3. 5-Officer Pilot Rollout Plan (4 Weeks)

### Phase A: Shadow Mode (Weeks 1–2)
- **Participants:** 5 claims officers (2 handling *Smart Health*, 2 *Family Floater*, 1 *Senior Care*) + 1 QA lead.
- **Workflow:** Officers adjudicate claims in the existing workflow as normal. Every incoming claim is mirrored asynchronously to `SH-Copilot`, which runs extraction, fraud checks, and adjudication in the background without pushing to the SOAP Core (`SUBMIT_TO_CORE=false`).
- **Daily Review:** Compare `SH-Copilot` predictions against officer final decisions and payable amounts; tune non-payable keyword mappings and VLM prompts.
- **Exit Criteria:** ≥ 92% decision agreement, ≤ ₹500 payable MAE, zero unhandled SOAP or worker crashes.

### Phase B: Assisted Mode (Weeks 3–4)
- **Participants:** Same 5 officers using the `SH-Copilot` Split-Screen Officer Workbench.
- **Workflow:**
  - `approve` claims with zero `fraud_flags` are pre-staged for 1-click officer confirmation and idempotent SOAP submission.
  - `partial` and `query` claims open with pre-highlighted deduction reasons, policy clause quotes, clickable source-page links, and grounded Officer Chat.
  - Any change to AI decision or payable amount requires a mandatory `override_reason` logged to `audit_logs`.
- **Exit Criteria:** < 4 hours end-to-end TAT, < 10% officer override rate, 100% audit completeness.

### Phase C: Team-Wide Scale-Up (Week 5+)
- Roll out across all shifts (~1,330 claims/day) behind autoscaled Celery workers and PostgreSQL read replicas.

---

## 4. Success Metrics & Current Baseline

| Metric | Pilot Target | Current 20-Claim Gold Baseline |
|---|---|---|
| **Decision Accuracy** | ≥ 95% | **100% (20/20)** |
| **Payable Amount Accuracy (±₹1)** | ≥ 95% | **100% (20/20)** |
| **Payable MAE** | ≤ ₹100 | **₹0.10** |
| **AI Pre-Adjudication Latency** | < 30s / claim | **9.51s / claim** |
| **End-to-End Officer TAT** | < 4 hours | Pilot measurement |
| **Fraud Recall (Planted Cases)** | 100% | **100%** (`total_mismatch`, `impossible_dates`, `duplicate_bill`, `name_age_mismatch`) |

---

## 5. India Data Residency & Security
- **Compute & Storage Residency:** Deploy `docker-compose.yml` (FastAPI, Celery, PostgreSQL, Redis, Next.js) strictly within Indian cloud regions (**GCP `asia-south1` Mumbai** or **AWS `ap-south-1` Mumbai**).
- **LLM Inference Residency:** Use **Vertex AI `asia-south1` (Mumbai)** with zero data retention (ZDR) for Gemini inference, or a self-hosted VLM inside the same Indian VPC for strict on-prem deployments—ensuring patient PHI/PII never leaves India.
- **Encryption & Access Control:** TLS 1.3 via Caddy/Nginx in transit, AES-256 disk/volume encryption at rest, append-only `audit_logs`, and idempotent SOAP `RequestId` keys preventing duplicate payouts.

---

## 6. Risks & Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| **VLM arithmetic or hallucination errors** | Incorrect payouts | VLM extracts line items only; all deductions, caps, and co-pays run in deterministic Python (`rules_engine.py`). |
| **Legacy SOAP `BUSY` / session expiry** | Failed submissions | Redis-shared `SessionToken` cache, automatic re-login on `SESSION_EXPIRED`, `0.5s` step backoff, and idempotent `RequestId`. |
| **VLM API rate limits (`429` / `503`)** | Delayed queue | Single-call multi-page batching (5× fewer calls), `retryDelay`-aware backoff, and Celery `autoretry_for`. |
| **False-positive `duplicate_bill` on templates** | Unnecessary `query` routing | Within-claim identical scans are silently deduplicated; cross-claim `phash` checks are scoped strictly to `final_bill` pages + bill fingerprints. |
| **Regulatory / policy wording updates (M7)** | Stale rules | Versioned `policy_rules.json` + `CLAIM_TYPE_HANDLERS` registry + reproducible `run_evals.py` regression gate. |
