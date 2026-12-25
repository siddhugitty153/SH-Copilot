import asyncio
import tempfile
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import AuditLog, Claim, DocumentPage, LineItemRecord
from app.db.session import get_db, init_db
from app.models import (
    ClaimChatRequest,
    ClaimChatResponse,
    ClaimFields,
    ClaimResult,
    EvalClaimRequest,
    EvalClaimResponse,
    EvalStatusResponse,
    OfficerDecisionRequest,
)
from app.services.chat import answer_claim_question
from app.services.soap_adapter import soap_client
from app.workers.tasks import SessionLocal, process_claim_task, run_claim_from_urls_job, run_claim_pipeline


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="SH-Copilot", version="0.3.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "eval_hook_enabled": settings.enable_eval_hook,
        "task_mode": settings.task_mode,
    }


@app.get("/api/claims")
async def list_claims(db: Session = Depends(get_db)) -> list[dict]:
    claims = db.query(Claim).order_by(Claim.created_at.desc()).all()
    return [
        {
            "claim_id": c.claim_id,
            "policy_number": c.policy_number,
            "policy_type": c.policy_type,
            "claim_type": (c.extracted_fields or {}).get("_claim_type", "inpatient"),
            "patient_name": (c.extracted_fields or {}).get("patient_name", ""),
            "diagnosis": (c.extracted_fields or {}).get("diagnosis", ""),
            "network": c.network,
            "status": c.status,
            "progress_pct": c.progress_pct,
            "decision": c.decision,
            "payable_amount": c.payable_amount,
            "total_billed": c.total_billed,
            "fraud_flags": c.fraud_flags or [],
            "soap_sync_status": c.soap_sync_status,
            "turnaround_sec": (
                round((c.completed_at - c.created_at).total_seconds(), 2)
                if (c.completed_at and c.created_at)
                else None
            ),
            "created_at": c.created_at,
            "completed_at": c.completed_at,
        }
        for c in claims
    ]


@app.get("/api/claims/{claim_id}")
async def get_claim_detail(claim_id: str, db: Session = Depends(get_db)) -> dict:
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found")

    pages = db.query(DocumentPage).filter(DocumentPage.claim_id == claim_id).all()
    line_items = db.query(LineItemRecord).filter(LineItemRecord.claim_id == claim_id).all()
    audit_logs = (
        db.query(AuditLog)
        .filter(AuditLog.claim_id == claim_id)
        .order_by(AuditLog.timestamp.asc())
        .all()
    )

    return {
        "claim": {
            "claim_id": claim.claim_id,
            "policy_number": claim.policy_number,
            "policy_type": claim.policy_type,
            "claim_type": (claim.extracted_fields or {}).get("_claim_type", "inpatient"),
            "network": claim.network,
            "status": claim.status,
            "decision": claim.decision,
            "payable_amount": claim.payable_amount,
            "total_billed": claim.total_billed,
            "extracted_fields": claim.extracted_fields or {},
            "fraud_flags": claim.fraud_flags or [],
            "policy_citations": claim.policy_citations or [],
            "reason": claim.reason,
            "soap_sync_status": claim.soap_sync_status,
            "soap_idempotency_key": claim.soap_idempotency_key,
            "created_at": claim.created_at,
            "completed_at": claim.completed_at,
        },
        "pages": [
            {
                "id": p.id,
                "filename": p.filename,
                "page_number": p.page_number,
                "doc_type": p.doc_type,
                "image_url": f"/api/claims/{claim_id}/pages/{p.id}/image",
                "raw_ocr_json": p.raw_ocr_json or {},
            }
            for p in pages
        ],
        "line_items": [
            {
                "id": li.id,
                "description": li.description,
                "category": li.category,
                "billed_amount": li.billed_amount,
                "payable_amount": li.payable_amount,
                "deduction_reason": li.deduction_reason,
                "policy_clause_ref": li.policy_clause_ref,
                "source_file": li.source_file,
                "source_page": li.source_page,
            }
            for li in line_items
        ],
        "audit_logs": [
            {
                "id": log.id,
                "actor_type": log.actor_type,
                "actor_id": log.actor_id,
                "action": log.action,
                "previous_state": log.previous_state,
                "new_state": log.new_state,
                "reason": log.reason,
                "timestamp": log.timestamp,
            }
            for log in audit_logs
        ],
    }


@app.get("/api/claims/{claim_id}/pages/{page_id}/image")
async def get_claim_page_image(claim_id: str, page_id: int, db: Session = Depends(get_db)):
    page = db.query(DocumentPage).filter(DocumentPage.id == page_id, DocumentPage.claim_id == claim_id).first()
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")
    img_path = Path(settings.pages_dir) / claim_id / f"{Path(page.filename).name}_p{page.page_number}.jpg"
    if not img_path.exists():
        raise HTTPException(status_code=404, detail="Page image not stored on disk")
    return FileResponse(img_path, media_type="image/jpeg")


@app.post("/api/claims/{claim_id}/decision")
async def officer_decision(
    claim_id: str,
    req: OfficerDecisionRequest,
    db: Session = Depends(get_db),
) -> dict:
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found")

    is_override = (
        claim.decision != req.decision
        or abs((claim.payable_amount or 0.0) - req.payable_amount) > 0.5
    )
    if is_override and not (req.override_reason and req.override_reason.strip()):
        raise HTTPException(status_code=422, detail="override_reason is required when overriding AI decision or amount")

    prev_state = {"decision": claim.decision, "payable_amount": claim.payable_amount}
    new_state = {"decision": req.decision, "payable_amount": req.payable_amount}

    claim.decision = req.decision
    claim.payable_amount = req.payable_amount
    if req.network is not None:
        claim.network = req.network
    if req.override_reason:
        claim.reason = req.override_reason.strip()

    action = "officer_override" if is_override else "officer_approved"
    db.add(
        AuditLog(
            claim_id=claim_id,
            actor_type="officer",
            actor_id=req.actor_id,
            action=action,
            previous_state=prev_state,
            new_state=new_state,
            reason=req.override_reason or "Officer confirmed AI adjudication",
        )
    )

    soap_resp = None
    if req.push_to_soap:
        version = db.query(AuditLog).filter(AuditLog.claim_id == claim_id).count() + 1
        idem_key = f"{claim_id}:v{version}"
        soap_resp = await soap_client.submit_claim_decision(
            claim_id=claim_id,
            decision=req.decision,
            payable_amount=req.payable_amount,
            remarks=req.override_reason or claim.reason or "Adjudicated",
            request_id=idem_key,
        )
        claim.soap_sync_status = "synced"
        claim.soap_idempotency_key = idem_key

    db.commit()
    return {
        "claim_id": claim_id,
        "action": action,
        "decision": claim.decision,
        "payable_amount": claim.payable_amount,
        "soap_sync_status": claim.soap_sync_status,
        "soap_response": soap_resp,
    }


@app.post("/api/claims/{claim_id}/reconcile")
async def reconcile_claim_soap(claim_id: str, db: Session = Depends(get_db)) -> dict:
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    soap_status = await soap_client.get_claim_status(claim_id)
    if soap_status.get("status"):
        claim.soap_sync_status = f"reconciled:{soap_status['status']}"
    db.add(
        AuditLog(
            claim_id=claim_id,
            actor_type="system",
            actor_id="soap-reconcile",
            action="soap_reconciled",
            new_state=soap_status,
        )
    )
    db.commit()
    return {"claim_id": claim_id, "soap_status": soap_status}


async def _run_uploaded_files_job(claim_id: str, policy_number: str, saved_files: list[tuple[str, bytes]]) -> None:
    db = SessionLocal()
    try:
        with tempfile.TemporaryDirectory(prefix=f"upload_{claim_id}_") as tmp:
            paths = []
            for idx, (fname, content) in enumerate(saved_files):
                p = Path(tmp) / f"{idx:02d}_{Path(fname).name}"
                p.write_bytes(content)
                paths.append(p)
            await run_claim_pipeline(claim_id, policy_number, paths, db)
    except Exception as exc:
        claim = db.get(Claim, claim_id)
        if claim:
            claim.status = "failed"
            claim.error = str(exc)
            db.commit()
    finally:
        db.close()


@app.post("/api/claims/upload", status_code=202)
async def upload_claim(
    claim_id: str = Form(...),
    policy_number: str = Form(...),
    network: bool = Form(True),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
) -> dict:
    claim = db.get(Claim, claim_id)
    if claim is None:
        claim = Claim(claim_id=claim_id, policy_number=policy_number, network=network, status="queued", progress_pct=0)
        db.add(claim)
    else:
        claim.policy_number = policy_number
        claim.network = network
        claim.status = "queued"
        claim.progress_pct = 0
        claim.error = None
        claim.created_at = datetime.now(timezone.utc)
        claim.completed_at = None
    db.add(AuditLog(claim_id=claim_id, actor_type="officer", actor_id="workbench", action="uploaded"))
    db.commit()

    saved_files = [(f.filename or f"file_{i}", await f.read()) for i, f in enumerate(files)]
    asyncio.create_task(_run_uploaded_files_job(claim_id, policy_number, saved_files))
    return {"claim_id": claim_id, "status": "queued"}


@app.post("/api/claims/{claim_id}/chat", response_model=ClaimChatResponse)
async def claim_chat(
    claim_id: str,
    req: ClaimChatRequest,
    db: Session = Depends(get_db),
) -> ClaimChatResponse:
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    pages = db.query(DocumentPage).filter(DocumentPage.claim_id == claim_id).all()
    line_items = db.query(LineItemRecord).filter(LineItemRecord.claim_id == claim_id).all()
    answer = await answer_claim_question(claim, pages, line_items, req.question)
    return ClaimChatResponse(claim_id=claim_id, answer=answer)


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
            claim.created_at = datetime.now(timezone.utc)
            claim.completed_at = None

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

        raw_fields = dict(claim.extracted_fields or {})
        raw_fields.pop("_sources", None)
        claim_type = raw_fields.pop("_claim_type", "inpatient")
        fields = ClaimFields.model_validate(raw_fields)
        raw_citations = claim.policy_citations or []
        clause_ids = [c["clause_id"] if isinstance(c, dict) else str(c) for c in raw_citations]
        result = ClaimResult(
            decision=claim.decision,
            claim_type=claim_type,
            payable_amount=claim.payable_amount or 0.0,
            fields=fields,
            fraud_flags=claim.fraud_flags or [],
            reason=claim.reason or "",
            policy_clauses=clause_ids,
        )
        return EvalStatusResponse(status="ready", result=result)
