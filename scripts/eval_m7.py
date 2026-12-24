"""M7 Evaluation Suite: 5 new cases (day-care, non-network, both, and 2027-01-01 cut-off)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.models import ExtractedDocument, LineItem, PolicyInfo  # noqa: E402
from app.services.rules_engine import adjudicate_claim  # noqa: E402


def main() -> None:
    cases = [
        (
            "M7_CASE_1_DAYCARE_CATARACT_NET",
            PolicyInfo(policy_number="P1", plan="SMART", member_name="A", age=50, sum_insured=500000, first_policy_start_date="2020-01-01"),
            ExtractedDocument(
                filename="b.pdf", doc_type="final_bill", patient_name="A", age=50,
                admission_date="2027-01-02", discharge_date="2027-01-02", diagnosis="Cataract",
                is_day_care=True, room_type="normal", room_rent_per_day=10000, room_days=1, stated_total=55000,
                line_items=[LineItem(description="Room", category="room_rent", amount=10000), LineItem(description="Surgery", category="surgeon", amount=45000)],
            ),
            True,
            ("partial", "daycare", 40000),
        ),
        (
            "M7_CASE_2_NON_NETWORK_FAMILY",
            PolicyInfo(policy_number="P2", plan="FAMILY", member_name="B", age=35, sum_insured=500000, first_policy_start_date="2020-01-01"),
            ExtractedDocument(
                filename="b.pdf", doc_type="final_bill", patient_name="B", age=35,
                admission_date="2027-01-15", discharge_date="2027-01-17", diagnosis="Dengue fever",
                stated_total=40000,
                line_items=[LineItem(description="Pharmacy", category="pharmacy", amount=40000)],
            ),
            False,
            ("partial", "inpatient", 34000),  # 15% non-network copay
        ),
        (
            "M7_CASE_3_DAYCARE_AND_NON_NETWORK_SENIOR",
            PolicyInfo(policy_number="P3", plan="SENIOR", member_name="C", age=68, sum_insured=500000, first_policy_start_date="2020-01-01"),
            ExtractedDocument(
                filename="b.pdf", doc_type="final_bill", patient_name="C", age=68,
                admission_date="2027-01-20", discharge_date="2027-01-20", diagnosis="Lithotripsy",
                stated_total=50000,
                line_items=[LineItem(description="Lithotripsy", category="surgeon", amount=50000)],
            ),
            False,
            ("partial", "daycare", 35000),  # 20% + 15% capped at 30%
        ),
        (
            "M7_CASE_4_DAYCARE_AND_NON_NETWORK_SMART61",
            PolicyInfo(policy_number="P4", plan="SMART", member_name="D", age=62, sum_insured=500000, first_policy_start_date="2020-01-01"),
            ExtractedDocument(
                filename="b.pdf", doc_type="final_bill", patient_name="D", age=62,
                admission_date="2027-02-10", discharge_date="2027-02-10", diagnosis="Endoscopic procedure",
                is_day_care=True, room_type="normal", room_rent_per_day=10000, room_days=1, stated_total=40000,
                line_items=[LineItem(description="Room", category="room_rent", amount=10000), LineItem(description="Scope", category="surgeon", amount=30000)],
            ),
            False,
            ("partial", "daycare", 30000),  # No room cap + 25% copay (10% + 15%)
        ),
        (
            "M7_CASE_5_PRE_2027_CUTOFF",
            PolicyInfo(policy_number="P5", plan="SENIOR", member_name="E", age=70, sum_insured=500000, first_policy_start_date="2020-01-01"),
            ExtractedDocument(
                filename="b.pdf", doc_type="final_bill", patient_name="E", age=70,
                admission_date="2026-12-31", discharge_date="2026-12-31", diagnosis="Dialysis",
                stated_total=50000,
                line_items=[LineItem(description="Dialysis", category="pharmacy", amount=50000)],
            ),
            False,
            ("partial", "inpatient", 40000),  # Pre-2027 -> 20% Senior only (no 15% non-network)
        ),
    ]

    passed = 0
    for cid, pol, doc, net, (exp_dec, exp_type, exp_pay) in cases:
        res = adjudicate_claim(pol, [doc], network=net)
        ok = res.decision == exp_dec and res.claim_type == exp_type and abs(res.payable_amount - exp_pay) <= 1
        passed += int(ok)
        print(f"[{'PASS' if ok else 'FAIL'}] {cid}: pred=({res.decision}, {res.claim_type}, {res.payable_amount}) exp=({exp_dec}, {exp_type}, {exp_pay})")
    print(f"\nM7 Eval Summary: {passed}/{len(cases)} passed")
    assert passed == len(cases)


if __name__ == "__main__":
    main()
