import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.models import ExtractedDocument, LineItem, PolicyInfo
from app.services.rules_engine import adjudicate_claim_detailed


def test_m7_cutoff_pre_2027_keeps_old_rules():
    policy = PolicyInfo(
        policy_number="STH_PRE",
        plan="FAMILY",
        member_name="Asha Rao",
        age=40,
        sum_insured=500000,
        first_policy_start_date="2020-01-01",
    )
    # Same-day admission/discharge & non-network, but admitted 2026-12-31 -> old rules!
    doc = ExtractedDocument(
        filename="bill.pdf",
        doc_type="final_bill",
        patient_name="Asha Rao",
        age=40,
        admission_date="2026-12-31",
        discharge_date="2026-12-31",
        diagnosis="Dialysis",
        is_day_care=True,
        room_type="normal",
        room_rent_per_day=12000,
        room_days=1,
        stated_total=22000,
        line_items=[
            LineItem(description="Room rent", category="room_rent", amount=12000),
            LineItem(description="Nursing", category="nursing", amount=10000),
        ],
    )
    res, _, _ = adjudicate_claim_detailed(policy, [doc], network=False)
    assert res.claim_type == "inpatient"
    # Family limit = 6000/day -> ratio 0.5 -> 6000 + 5000 = 11000; NO non-network 15% copay
    assert res.payable_amount == 11000


def test_m7_daycare_skips_room_rent_deduction_2027():
    policy = PolicyInfo(
        policy_number="STH_DC",
        plan="FAMILY",
        member_name="Rohan Verma",
        age=42,
        sum_insured=500000,
        first_policy_start_date="2020-01-01",
    )
    doc = ExtractedDocument(
        filename="bill.pdf",
        doc_type="final_bill",
        patient_name="Rohan Verma",
        age=42,
        admission_date="2027-01-05",
        discharge_date="2027-01-05",
        diagnosis="Tonsillectomy",
        is_day_care=True,
        room_type="normal",
        room_rent_per_day=12000,
        room_days=1,
        stated_total=22500,
        line_items=[
            LineItem(description="Day-care bed", category="room_rent", amount=12000),
            LineItem(description="Surgeon", category="surgeon", amount=10000),
            LineItem(description="Gloves", category="non_payable", amount=500),
        ],
    )
    res, _, _ = adjudicate_claim_detailed(policy, [doc], network=True)
    assert res.claim_type == "daycare"
    assert res.payable_amount == 22000  # 500 gloves deducted, NO room-rent cap
    assert "Day-care" in res.reason


def test_m7_non_network_copay_and_30pct_cap():
    # Example from brief: Senior (20%) + Non-network (15%) = 35%, capped at 30% -> 50,000 -> 35,000
    senior = PolicyInfo(
        policy_number="STH_SEN",
        plan="SENIOR",
        member_name="Mohan Lal",
        age=68,
        sum_insured=500000,
        first_policy_start_date="2020-01-01",
    )
    doc = ExtractedDocument(
        filename="bill.pdf",
        doc_type="final_bill",
        patient_name="Mohan Lal",
        age=68,
        admission_date="2027-01-10",
        discharge_date="2027-01-12",
        diagnosis="Pneumonia",
        stated_total=50000,
        line_items=[LineItem(description="Pharmacy", category="pharmacy", amount=50000)],
    )
    res, _, _ = adjudicate_claim_detailed(senior, [doc], network=False)
    assert res.claim_type == "inpatient"
    assert res.decision == "partial"
    assert res.payable_amount == 35000


def test_m7_smart_61_plus_non_network_25pct():
    smart_senior = PolicyInfo(
        policy_number="STH_SM",
        plan="SMART",
        member_name="Sita Devi",
        age=63,
        sum_insured=500000,
        first_policy_start_date="2020-01-01",
    )
    # Day-care + Non-network: Smart 61+ (10%) + Non-network (15%) = 25%
    doc = ExtractedDocument(
        filename="bill.pdf",
        doc_type="final_bill",
        patient_name="Sita Devi",
        age=63,
        admission_date="2027-02-01",
        discharge_date="2027-02-01",
        diagnosis="Chemotherapy",
        stated_total=40000,
        line_items=[LineItem(description="Chemotherapy infusion", category="pharmacy", amount=40000)],
    )
    res, _, _ = adjudicate_claim_detailed(smart_senior, [doc], network=False)
    assert res.claim_type == "daycare"
    assert res.payable_amount == 30000
