import asyncio
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import AuditLog, Claim, DocumentPage, LineItemRecord
from app.db.session import SessionLocal
from app.models import ClaimResult
from app.services.ingestion import download_claim_files, extract_documents, hamming_distance, render_file_to_image_bytes
from app.services.rules_engine import adjudicate_claim_detailed
from app.services.soap_adapter import soap_client


def _check_cross_claim_duplicates(db: Session, claim_id: str, docs) -> bool:
    prior_pages = db.query(DocumentPage).filter(DocumentPage.claim_id != claim_id).all()
    prior_shas = {p.sha256_hash for p in prior_pages if p.sha256_hash}
    prior_bill_phashes = [p.phash for p in prior_pages if p.phash and p.doc_type == "final_bill"]

    for d in docs:
        if d.sha256_hash and d.sha256_hash in prior_shas:
            return True
        if d.doc_type == "final_bill" and d.phash and any(hamming_distance(d.phash, prev) == 0 for prev in prior_bill_phashes):
            return True
    return False


def _get_prior_bill_fingerprints(db: Session, claim_id: str) -> set[tuple[str, str, float]]:
    prior_pages = db.query(DocumentPage).filter(
        DocumentPage.claim_id != claim_id,
        DocumentPage.doc_type == "final_bill",
    ).all()
    fps: set[tuple[str, str, float]] = set()
    for p in prior_pages:
        raw = p.raw_ocr_json or {}
        bn = raw.get("bill_number")
        total = raw.get("stated_total")
        name = raw.get("patient_name") or ""
        if bn and total is not None:
            fps.add((" ".join(name.lower().split()), " ".join(str(bn).lower().split()), round(float(total), 2)))
    return fps


async def run_claim_pipeline(claim_id: str, policy_number: str, file_paths: list[Path], db: Session) -> ClaimResult:
    claim = db.get(Claim, claim_id)
    if claim is None:
        claim = Claim(claim_id=claim_id, policy_number=policy_number, status="processing", progress_pct=15)
        db.add(claim)
    else:
        claim.status = "processing"
        claim.progress_pct = 15
    db.commit()

    policy_task = asyncio.create_task(soap_client.get_policy(policy_number))
    docs_task = asyncio.create_task(extract_documents(file_paths))
    policy, (docs, _within_dup) = await asyncio.gather(policy_task, docs_task)

    # Persist rendered page JPEGs so the Officer Workbench can display supporting documents
    pages_root = Path(settings.pages_dir) / claim_id
    pages_root.mkdir(parents=True, exist_ok=True)
    for fpath in file_paths:
        try:
            rendered = render_file_to_image_bytes(fpath)
            for idx, img_bytes in enumerate(rendered, start=1):
                safe_name = Path(fpath.name).name
                (pages_root / f"{safe_name}_p{idx}.jpg").write_bytes(img_bytes)
        except Exception:
            pass

    cross_dup = _check_cross_claim_duplicates(db, claim_id, docs)
    duplicate_files = cross_dup
    prior_fps = _get_prior_bill_fingerprints(db, claim_id)

    result, line_breakdown, citations = adjudicate_claim_detailed(
        policy=policy,
        docs=docs,
        duplicate_files=duplicate_files,
        prior_bill_fingerprints=prior_fps,
        network=claim.network,
    )

    if claim:
        # Clear prior pages/line items if re-running same claim_id
        db.query(DocumentPage).filter(DocumentPage.claim_id == claim_id).delete()
        db.query(LineItemRecord).filter(LineItemRecord.claim_id == claim_id).delete()

        for d in docs:
            db.add(
                DocumentPage(
                    claim_id=claim_id,
                    filename=d.filename,
                    page_number=d.page_number,
                    doc_type=d.doc_type,
                    sha256_hash=d.sha256_hash or "",
                    phash=d.phash or "",
                    raw_ocr_json=d.model_dump(),
                )
            )
        primary_bill = next((d for d in docs if d.doc_type == "final_bill"), docs[0] if docs else None)
        src_file = primary_bill.filename if primary_bill else ""
        src_page = primary_bill.page_number if primary_bill else 1
        for lb in line_breakdown:
            db.add(
                LineItemRecord(
                    claim_id=claim_id,
                    description=lb["description"],
                    category=lb["category"],
                    billed_amount=lb["billed_amount"],
                    payable_amount=lb["payable_amount"],
                    deduction_reason=lb["deduction_reason"],
                    policy_clause_ref=lb["policy_clause_ref"],
                    source_file=src_file,
                    source_page=src_page,
                )
            )

        field_sources: dict[str, dict] = {}
        for attr in ("patient_name", "admission_date", "discharge_date", "diagnosis"):
            src_doc = next((d for d in docs if getattr(d, attr)), None)
            if src_doc:
                field_sources[attr] = {"file": src_doc.filename, "page": src_doc.page_number}
        if primary_bill:
            field_sources["total_billed"] = {"file": primary_bill.filename, "page": primary_bill.page_number}

        fields_payload = result.fields.model_dump()
        fields_payload["_sources"] = field_sources
        fields_payload["_claim_type"] = result.claim_type

        claim.policy_type = policy.plan
        claim.status = "ready"
        claim.progress_pct = 100
        claim.decision = result.decision
        claim.payable_amount = result.payable_amount
        claim.total_billed = result.fields.total_billed
        claim.extracted_fields = fields_payload
        claim.fraud_flags = result.fraud_flags
        claim.policy_citations = citations
        claim.reason = result.reason
        claim.completed_at = datetime.now(timezone.utc)

        db.add(
            AuditLog(
                claim_id=claim_id,
                actor_type="system",
                actor_id="sh-copilot",
                action="adjudicated",
                new_state=result.model_dump(),
                reason=result.reason,
            )
        )
        db.commit()

    if settings.submit_to_core:
        idem_key = f"{claim_id}:v1"
        await soap_client.submit_claim_decision(
            claim_id=claim_id,
            decision=result.decision,
            payable_amount=result.payable_amount,
            remarks=result.reason,
            request_id=idem_key,
        )
        if claim:
            claim.soap_sync_status = "synced"
            claim.soap_idempotency_key = idem_key
            db.commit()

    return result


async def run_claim_from_urls_job(claim_id: str, policy_number: str, file_urls: list[str]) -> None:
    db = SessionLocal()
    try:
        with tempfile.TemporaryDirectory(prefix=f"claim_{claim_id}_") as tmp:
            paths = await download_claim_files(file_urls, Path(tmp))
            await run_claim_pipeline(claim_id, policy_number, paths, db)
    except Exception as exc:
        claim = db.get(Claim, claim_id)
        if claim:
            claim.status = "failed"
            claim.error = str(exc)
            db.add(
                AuditLog(
                    claim_id=claim_id,
                    actor_type="system",
                    actor_id="sh-copilot",
                    action="failed",
                    reason=str(exc),
                )
            )
            db.commit()
    finally:
        db.close()


def get_celery_task():
    from app.workers.celery_app import celery_app

    @celery_app.task(name="app.workers.tasks.process_claim_task", bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
    def process_claim_task(self, claim_id: str, policy_number: str, file_urls: list[str]) -> dict:
        asyncio.run(run_claim_from_urls_job(claim_id, policy_number, file_urls))
        return {"claim_id": claim_id, "status": "done"}

    return process_claim_task


if settings.task_mode == "celery":
    process_claim_task = get_celery_task()
else:
    process_claim_task = None
