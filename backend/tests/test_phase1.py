import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.main import app
from app.models import ExtractedDocument, LineItem, PolicyInfo
from app.services.rules_engine import adjudicate_claim


def test_health_and_eval_hook_contract():
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"
        assert r.json()["eval_hook_enabled"] is True

        # Missing claim returns 404
        r404 = client.get("/api/eval/claims/DOES_NOT_EXIST")
        assert r404.status_code == 404


def test_adjudicator_clm001_approve_with_non_payables():
    policy = PolicyInfo(
        policy_number="STH2400074",
        plan="SMART",
        member_name="Geeta Menon",
        age=52,
        sum_insured=500000,
        first_policy_start_date="2024-01-20",
    )
    doc = ExtractedDocument(
        filename="scan_01.pdf",
        doc_type="final_bill",
        patient_name="Geeta Menon",
        age=52,
        admission_date="2026-11-21",
        discharge_date="2026-11-27",
        diagnosis="Dengue fever",
        room_type="normal",
        room_rent_per_day=5000,
        room_days=6,
        stated_total=51950,
        line_items=[
            LineItem(description="Room rent", category="room_rent", amount=30000),
            LineItem(description="Nursing charges", category="nursing", amount=4800),
            LineItem(description="Doctor visit charges", category="doctor", amount=7200),
            LineItem(description="Pharmacy", category="pharmacy", amount=5300),
            LineItem(description="Diagnostics", category="diagnostics", amount=2800),
            LineItem(description="Consumables", category="consumables", amount=1200),
            LineItem(description="Diet charges for attendant", category="non_payable", amount=400),
            LineItem(description="Gloves", category="non_payable", amount=250),
        ],
    )
    res = adjudicate_claim(policy, [doc])
    assert res.decision == "approve"
    assert res.payable_amount == 51300
    assert res.fraud_flags == []


def test_adjudicator_query_still_computes_payable():
    policy = PolicyInfo(
        policy_number="STH2400000",
        plan="SENIOR",
        member_name="Test Senior",
        age=65,
        sum_insured=300000,
        first_policy_start_date="2020-01-01",
    )
    doc = ExtractedDocument(
        filename="scan_01.pdf",
        doc_type="final_bill",
        patient_name="Test Senior",
        age=65,
        admission_date="2026-11-19",
        discharge_date="2026-11-20",
        diagnosis="Cataract",
        stated_total=90000,
        line_items=[LineItem(description="Package", category="other", amount=80000)],
    )
    res = adjudicate_claim(policy, [doc])
    assert res.decision == "query"
    assert "total_mismatch" in res.fraud_flags
    assert res.payable_amount == 24000  # 30,000 sublimit * 0.80 co-pay
