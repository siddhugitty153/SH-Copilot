import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import AuditLog, Claim
from app.db.session import get_db, init_db
from app.models import ClaimFields, ClaimResult, EvalClaimRequest, EvalClaimResponse, EvalStatusResponse
from app.workers.tasks import process_claim_task, run_claim_from_urls_job


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="SH-Copilot", version="0.2.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "eval_hook_enabled": settings.enable_eval_hook,
        "task_mode": settings.task_mode,
    }


if settings.enable_eval_hook:

    @app.post("/api/eval/claims", response_model=EvalClaimResponse, status_code=202)
    async def submit_eval_claim(req: EvalClaimRequest, db: Session = Depends(get_db)) -> EvalClaimResponse:
        claim = db.get(Claim, req.claim_id)
        if claim is None:
            claim = Claim(
                claim_id=req.claim_id,
                policy_number=req.policy_number,
                network=req.network,
                status="queued",
                progress_pct=0,
            )
            db.add(claim)
        else:
            claim.policy_number = req.policy_number
            claim.network = req.network
            claim.status = "queued"
            claim.progress_pct = 0
            claim.error = None

        db.add(
            AuditLog(
                claim_id=req.claim_id,
                actor_type="system",
                actor_id="eval-hook",
                action="queued",
                new_state={"policy_number": req.policy_number, "files": req.files, "network": req.network},
            )
        )
        db.commit()

        if settings.task_mode == "celery" and process_claim_task is not None:
            process_claim_task.delay(req.claim_id, req.policy_number, req.files)
        else:
            asyncio.create_task(run_claim_from_urls_job(req.claim_id, req.policy_number, req.files))

        return EvalClaimResponse(status_url=f"/api/eval/claims/{req.claim_id}")

    @app.get("/api/eval/claims/{claim_id}", response_model=EvalStatusResponse)
    async def get_eval_claim_status(claim_id: str, db: Session = Depends(get_db)) -> EvalStatusResponse:
        claim = db.get(Claim, claim_id)
        if claim is None:
            raise HTTPException(status_code=404, detail="Claim not found")

        if claim.status != "ready":
            return EvalStatusResponse(status=claim.status, error=claim.error)

        fields = ClaimFields.model_validate(claim.extracted_fields or {})
        raw_citations = claim.policy_citations or []
        clause_ids = [c["clause_id"] if isinstance(c, dict) else str(c) for c in raw_citations]
        result = ClaimResult(
            decision=claim.decision,
            payable_amount=claim.payable_amount or 0.0,
            fields=fields,
            fraud_flags=claim.fraud_flags or [],
            reason=claim.reason or "",
            policy_clauses=clause_ids,
        )
        return EvalStatusResponse(status="ready", result=result)
