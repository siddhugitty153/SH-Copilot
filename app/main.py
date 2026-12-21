import asyncio
import uuid
from fastapi import FastAPI, HTTPException

from app.config import settings
from app.models import EvalClaimRequest, EvalClaimResponse, EvalStatusResponse
from app.pipeline import process_claim_from_urls

app = FastAPI(title="SH-Copilot", version="0.1.0")

_JOBS: dict[str, EvalStatusResponse] = {}


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "eval_hook_enabled": settings.enable_eval_hook}


async def _run_eval_job(job_id: str, req: EvalClaimRequest) -> None:
    _JOBS[job_id] = EvalStatusResponse(status="processing")
    try:
        result = await process_claim_from_urls(req.claim_id, req.policy_number, req.files)
        _JOBS[job_id] = EvalStatusResponse(status="ready", result=result)
    except Exception as exc:
        _JOBS[job_id] = EvalStatusResponse(status="failed", error=str(exc))


if settings.enable_eval_hook:

    @app.post("/api/eval/claims", response_model=EvalClaimResponse)
    async def submit_eval_claim(req: EvalClaimRequest) -> EvalClaimResponse:
        job_id = str(uuid.uuid4())
        _JOBS[job_id] = EvalStatusResponse(status="queued")
        asyncio.create_task(_run_eval_job(job_id, req))
        return EvalClaimResponse(status_url=f"/api/eval/claims/{job_id}")

    @app.get("/api/eval/claims/{job_id}", response_model=EvalStatusResponse)
    async def get_eval_claim_status(job_id: str) -> EvalStatusResponse:
        job = _JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return job
