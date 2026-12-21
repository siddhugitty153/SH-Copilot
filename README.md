# SH-Copilot — Starr Health Claims Adjudication Copilot

Automated health insurance claims extraction, fraud/inconsistency detection, and policy-clause adjudication service built for the Starr Health claims pack (India AI Open, Round 2, FDE Scale).

## Architecture
- **`app/soap_client.py`**: Thread-safe SOAP 1.1 client for Starr Health Core (`Login`, `GetPolicy`, `SubmitClaimDecision`, `GetClaimStatus`) with automatic session refresh (`SESSION_EXPIRED`) and retry on `SYSTEM_BUSY`.
- **`app/extractor.py`**: Multimodal document extraction pipeline (PDF → PNG via PyMuPDF + Vision LLM via Gemini/OpenAI) with perceptual/byte-level duplicate detection.
- **`app/adjudicator.py`**: Deterministic policy engine implementing *Starr Smart Health*, *Starr Family Floater*, and *Starr Senior Care* (clauses 1.3, 3.1, 3.2, 4.1, 4.2, 4.3, 5.1, 5.2, 6.1, 7.4).
- **`app/main.py`**: FastAPI service exposing health check and the evaluation hook (`POST /api/eval/claims` and `GET /api/eval/claims/{job_id}`).

## Quickstart
```bash
cp .env.example .env
# Fill GEMINI_API_KEY (or OPENAI_API_KEY)
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Evaluation Hook
Set `ENABLE_EVAL_HOOK=true`:
- `POST /api/eval/claims` with `{"claim_id", "policy_number", "files": [...], "network": true}` → `{"status_url"}`
- `GET {status_url}` → `{"status": "queued|processing|ready|failed", "result": {...}}`
