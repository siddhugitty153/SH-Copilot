import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.models import ExtractedDocument, LineItem, PolicyInfo
from app.services.policy_rag import policy_index
from app.services.rules_engine import adjudicate_claim_detailed


def test_policy_rag_citations():
    citations = policy_index.get_citations("SMART", ["4.1", "5.1", "7.4"])
    assert len(citations) == 3
    ids = {c["clause_id"] for c in citations}
    assert ids == {"4.1", "5.1", "7.4"}
    assert all(c["quote"] for c in citations)


def test_proportionate_deduction_and_line_breakdown():
    policy = PolicyInfo(
        policy_number="STH2400100",
        plan="FAMILY",
        member_name="Venkat Pillai",
        age=45,
        sum_insured=500000,
        first_policy_start_date="2020-01-01",
    )
    # Family room rent limit = 6,000/day. Charged = 12,000/day -> ratio = 0.5
    doc = ExtractedDocument(
        filename="bill.pdf",
        doc_type="final_bill",
        patient_name="Venkat Pillai",
        age=45,
        admission_date="2026-11-21",
        discharge_date="2026-11-23",
        diagnosis="Dengue fever",
        room_type="normal",
        room_rent_per_day=12000,
        room_days=2,
        stated_total=54000,
        line_items=[
            LineItem(description="Room rent", category="room_rent", amount=24000),
            LineItem(description="Nursing charges", category="nursing", amount=10000),
            LineItem(description="Pharmacy", category="pharmacy", amount=20000),
        ],
    )
    res, breakdown, citations = adjudicate_claim_detailed(policy, [doc])
    assert res.decision == "partial"
    # Room: 12000, Nursing: 5000, Pharmacy: 20000 -> 37000
    assert res.payable_amount == 37000
    assert "4.1" in res.policy_clauses and "4.2" in res.policy_clauses
    assert len(breakdown) == 3
    assert any(c["clause_id"] == "4.2" for c in citations)


def test_waiting_period_reject_3_1_and_3_2():
    policy = PolicyInfo(
        policy_number="STH2400200",
        plan="SMART",
        member_name="Ramesh Kumar",
        age=40,
        sum_insured=500000,
        first_policy_start_date="2026-10-01",
    )
    doc_3_1 = ExtractedDocument(
        filename="bill.pdf",
        doc_type="final_bill",
        patient_name="Ramesh Kumar",
        age=40,
        admission_date="2026-10-15",
        discharge_date="2026-10-17",
        diagnosis="Typhoid fever",
        stated_total=20000,
        line_items=[LineItem(description="Ward", category="other", amount=20000)],
    )
    res1, _, _ = adjudicate_claim_detailed(policy, [doc_3_1])
    assert res1.decision == "reject"
    assert res1.payable_amount == 0
    assert "3.1" in res1.policy_clauses

    doc_3_2 = ExtractedDocument(
        filename="bill.pdf",
        doc_type="final_bill",
        patient_name="Ramesh Kumar",
        age=40,
        admission_date="2027-05-01",
        discharge_date="2027-05-02",
        diagnosis="Cataract",
        stated_total=45000,
        line_items=[LineItem(description="Package", category="other", amount=45000)],
    )
    res2, _, _ = adjudicate_claim_detailed(policy, [doc_3_2])
    assert res2.decision == "reject"
    assert res2.payable_amount == 0
    assert "3.2" in res2.policy_clauses


def test_all_four_fraud_flags():
    policy = PolicyInfo(
        policy_number="STH2400300",
        plan="SMART",
        member_name="Anita Iyer",
        age=35,
        sum_insured=500000,
        first_policy_start_date="2020-01-01",
    )
    doc = ExtractedDocument(
        filename="bill.pdf",
        doc_type="final_bill",
        patient_name="Completely Different Name",
        age=60,
        admission_date="2026-11-10",
        discharge_date="2026-11-05",  # impossible
        diagnosis="Pneumonia",
        bill_number="INV-999",
        stated_total=50000,
        line_items=[LineItem(description="Ward", category="other", amount=30000)],  # total mismatch
    )
    prior_fps = {("completely different name", "inv-999", 50000.0)}
    res, _, _ = adjudicate_claim_detailed(policy, [doc], prior_bill_fingerprints=prior_fps)
    assert res.decision == "query"
    assert set(res.fraud_flags) == {"duplicate_bill", "name_age_mismatch", "impossible_dates", "total_mismatch"}
