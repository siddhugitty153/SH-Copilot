import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.db.models import Claim
from app.db.session import SessionLocal, init_db
from app.main import app


def test_officer_queue_detail_override_and_chat():
    init_db()
    db = SessionLocal()
    cid = "TEST_CLM_P5"
    try:
        existing = db.get(Claim, cid)
        if existing:
            db.delete(existing)
            db.commit()
        db.add(
            Claim(
                claim_id=cid,
                policy_number="STH2400074",
                policy_type="SMART",
                status="ready",
                progress_pct=100,
                decision="partial",
                payable_amount=30000.0,
                total_billed=45000.0,
                extracted_fields={"patient_name": "Test Patient", "diagnosis": "Cataract"},
                fraud_flags=[],
                policy_citations=[{"clause_id": "4.3", "page": 1, "quote": "Cataract sub-limit"}],
                reason="Cataract sub-limit",
            )
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        # 1. Queue list
        q_resp = client.get("/api/claims")
        assert q_resp.status_code == 200
        assert any(c["claim_id"] == cid for c in q_resp.json())

        # 2. Detail view
        d_resp = client.get(f"/api/claims/{cid}")
        assert d_resp.status_code == 200
        assert d_resp.json()["claim"]["decision"] == "partial"

        # 3. Override without reason -> 422
        bad_override = client.post(
            f"/api/claims/{cid}/decision",
            json={"decision": "approve", "payable_amount": 45000.0},
        )
        assert bad_override.status_code == 422

        # 4. Override with reason -> 200 + audit log entry
        ok_override = client.post(
            f"/api/claims/{cid}/decision",
            json={
                "decision": "approve",
                "payable_amount": 45000.0,
                "override_reason": "Verified exception approved by senior officer",
                "actor_id": "officer-test",
            },
        )
        assert ok_override.status_code == 200
        assert ok_override.json()["action"] == "officer_override"

        d_after = client.get(f"/api/claims/{cid}").json()
        assert len(d_after["audit_logs"]) >= 1
        assert d_after["audit_logs"][-1]["action"] == "officer_override"

        # 5. Claim chat
        chat_resp = client.post(
            f"/api/claims/{cid}/chat",
            json={"question": "What is the payable amount?"},
        )
        assert chat_resp.status_code == 200
        ans = chat_resp.json()["answer"]
        assert cid in ans or "45000" in ans or "45,000" in ans
