from datetime import date
from typing import Optional

from app.models import ClaimFields, ClaimResult, ExtractedDocument, LineItem, PolicyInfo

NON_PAYABLE_KEYWORDS = (
    "admission kit",
    "toiletries",
    "attendant",
    "documentation",
    "gloves",
    "diet",
    "telephone",
    "cosmetic",
)

SPECIFIC_WAITING_DIAGNOSES = (
    "cataract",
    "inguinal hernia",
    "hernia",
    "knee replacement",
    "hysterectomy",
    "kidney stone",
    "renal calcul",
)

PROPORTIONATE_CATEGORIES = {"nursing", "doctor", "surgeon", "anaesthetist", "ot"}
NON_REDUCED_CATEGORIES = {"pharmacy", "implants", "consumables", "diagnostics"}


def _parse_date(val: Optional[str]) -> Optional[date]:
    if not val:
        return None
    try:
        return date.fromisoformat(val.strip()[:10])
    except ValueError:
        return None


def _normalize_name(name: Optional[str]) -> str:
    if not name:
        return ""
    return " ".join(name.lower().strip().split())


def _is_non_payable(item: LineItem) -> bool:
    if item.category == "non_payable":
        return True
    desc = item.description.lower()
    return any(kw in desc for kw in NON_PAYABLE_KEYWORDS)


def _room_rent_limit(policy: PolicyInfo, room_type: str) -> float:
    plan = policy.plan.lower()
    is_icu = room_type == "icu"
    if "smart" in plan:
        return policy.sum_insured * (0.02 if is_icu else 0.01)
    if "family" in plan:
        return 12000.0 if is_icu else 6000.0
    if "senior" in plan:
        return 10000.0 if is_icu else 5000.0
    return policy.sum_insured * (0.02 if is_icu else 0.01)


def _cataract_sublimit(policy: PolicyInfo) -> float:
    plan = policy.plan.lower()
    if "smart" in plan:
        return 40000.0
    if "family" in plan:
        return 35000.0
    if "senior" in plan:
        return 30000.0
    return 40000.0


def _copay_rate(policy: PolicyInfo) -> float:
    plan = policy.plan.lower()
    if "senior" in plan:
        return 0.20
    if "smart" in plan and policy.age >= 61:
        return 0.10
    return 0.0


def adjudicate_claim(
    policy: PolicyInfo,
    docs: list[ExtractedDocument],
    duplicate_files: bool = False,
) -> ClaimResult:
    fraud_flags: list[str] = []
    clauses: list[str] = []
    reasons: list[str] = []

    if duplicate_files:
        fraud_flags.append("duplicate_bill")
        clauses.append("7.4")
        reasons.append("Duplicate document or bill detected (clause 7.4)")

    # Merge primary fields across documents
    bill_docs = [d for d in docs if d.doc_type == "final_bill"]
    primary_bill = bill_docs[0] if bill_docs else (docs[0] if docs else None)

    patient_name = next((d.patient_name for d in docs if d.patient_name), policy.member_name)
    admission_str = next((d.admission_date for d in docs if d.admission_date), "")
    discharge_str = next((d.discharge_date for d in docs if d.discharge_date), "")
    diagnosis = next((d.diagnosis for d in docs if d.diagnosis), "")

    # Check duplicate bill numbers across multiple final bills
    bill_numbers = [d.bill_number for d in bill_docs if d.bill_number]
    if len(bill_docs) > 1 and len(set(bill_numbers)) < len(bill_numbers):
        if "duplicate_bill" not in fraud_flags:
            fraud_flags.append("duplicate_bill")
            clauses.append("7.4")
            reasons.append("Duplicate bill number across submitted bills (clause 7.4)")

    # Check name / age mismatch against core policy
    for d in docs:
        if d.patient_name and _normalize_name(d.patient_name) != _normalize_name(policy.member_name):
            if "name_age_mismatch" not in fraud_flags:
                fraud_flags.append("name_age_mismatch")
                clauses.append("7.4")
                reasons.append(f"Patient name mismatch: {d.patient_name} vs {policy.member_name} (clause 7.4)")
        if d.age is not None and abs(d.age - policy.age) > 1:
            if "name_age_mismatch" not in fraud_flags:
                fraud_flags.append("name_age_mismatch")
                clauses.append("7.4")
                reasons.append(f"Patient age mismatch: {d.age} vs {policy.age} (clause 7.4)")

    # Check dates across documents
    adm_dates = {d.admission_date for d in docs if d.admission_date}
    dis_dates = {d.discharge_date for d in docs if d.discharge_date}
    adm_dt = _parse_date(admission_str)
    dis_dt = _parse_date(discharge_str)

    if len(adm_dates) > 1 or len(dis_dates) > 1 or (adm_dt and dis_dt and dis_dt < adm_dt):
        fraud_flags.append("impossible_dates")
        clauses.append("7.4")
        reasons.append("Discharge date before admission date or conflicting dates on documents (clause 7.4)")

    # Check bill total vs line items
    line_items: list[LineItem] = primary_bill.line_items if primary_bill else []
    stated_total = primary_bill.stated_total if (primary_bill and primary_bill.stated_total is not None) else sum(i.amount for i in line_items)
    items_sum = sum(i.amount for i in line_items)
    if line_items and primary_bill and primary_bill.stated_total is not None:
        if abs(items_sum - primary_bill.stated_total) > 1.0:
            fraud_flags.append("total_mismatch")
            clauses.append("7.4")
            reasons.append("Bill total does not match its line items (clause 7.4)")

    # Check tampering notes
    if any(d.tampering_notes for d in docs):
        clauses.append("7.4")
        reasons.append("Potential document alteration detected (clause 7.4)")

    # Waiting periods & exclusions
    start_dt = _parse_date(policy.first_policy_start_date)
    is_accident = any(d.is_accident for d in docs)
    if any(d.treatment_outside_india for d in docs):
        clauses.append("5.2")
        return ClaimResult(
            decision="reject",
            payable_amount=0,
            fields=ClaimFields(
                patient_name=patient_name,
                admission_date=admission_str,
                discharge_date=discharge_str,
                diagnosis=diagnosis,
                total_billed=round(stated_total),
            ),
            fraud_flags=fraud_flags,
            reason="Treatment outside India excluded (clause 5.2)",
            policy_clauses=sorted(set(clauses)),
        )

    if start_dt and adm_dt:
        days_since_start = (adm_dt - start_dt).days
        if days_since_start < 30 and not is_accident:
            clauses.append("3.1")
            return ClaimResult(
                decision="reject",
                payable_amount=0,
                fields=ClaimFields(
                    patient_name=patient_name,
                    admission_date=admission_str,
                    discharge_date=discharge_str,
                    diagnosis=diagnosis,
                    total_billed=round(stated_total),
                ),
                fraud_flags=fraud_flags,
                reason="Within 30-day initial waiting period (clause 3.1)",
                policy_clauses=sorted(set(clauses)),
            )
        if days_since_start < 730 and any(kw in diagnosis.lower() for kw in SPECIFIC_WAITING_DIAGNOSES):
            clauses.append("3.2")
            return ClaimResult(
                decision="reject",
                payable_amount=0,
                fields=ClaimFields(
                    patient_name=patient_name,
                    admission_date=admission_str,
                    discharge_date=discharge_str,
                    diagnosis=diagnosis,
                    total_billed=round(stated_total),
                ),
                fraud_flags=fraud_flags,
                reason="Within 24-month specific waiting period (clause 3.2)",
                policy_clauses=sorted(set(clauses)),
            )

    # Calculate payable amount
    non_payable_deducted = 0.0
    room_rent_charged = 0.0
    proportionate_base = 0.0
    non_reduced_base = 0.0

    for item in line_items:
        if _is_non_payable(item):
            non_payable_deducted += item.amount
            continue
        if item.category == "room_rent":
            room_rent_charged += item.amount
        elif item.category in PROPORTIONATE_CATEGORIES:
            proportionate_base += item.amount
        else:
            non_reduced_base += item.amount

    if non_payable_deducted > 0:
        clauses.append("5.1")

    # Room rent limit & proportionate deduction
    room_type = (primary_bill.room_type if primary_bill and primary_bill.room_type else "normal")
    days = primary_bill.room_days if (primary_bill and primary_bill.room_days) else (
        max(1, (dis_dt - adm_dt).days) if (adm_dt and dis_dt and dis_dt >= adm_dt) else 1
    )
    per_day_limit = _room_rent_limit(policy, room_type)
    actual_per_day = (
        primary_bill.room_rent_per_day
        if (primary_bill and primary_bill.room_rent_per_day)
        else (room_rent_charged / days if days > 0 else 0.0)
    )

    if room_rent_charged > 0 and actual_per_day > per_day_limit:
        ratio = per_day_limit / actual_per_day
        allowed_room = per_day_limit * days
        allowed_prop = proportionate_base * ratio
        clauses.extend(["4.1", "4.2"])
    else:
        allowed_room = room_rent_charged
        allowed_prop = proportionate_base

    payable = allowed_room + allowed_prop + non_reduced_base

    # Cataract sub-limit (4.3)
    if "cataract" in diagnosis.lower():
        sublimit = _cataract_sublimit(policy)
        if payable > sublimit:
            payable = sublimit
            clauses.append("4.3")
            reasons.append(f"Cataract sub-limit INR {int(sublimit):,} (clause 4.3)")

    # Co-payment (6.1)
    copay = _copay_rate(policy)
    if copay > 0:
        payable = payable * (1.0 - copay)
        clauses.append("6.1")
        reasons.append(f"Co-pay {int(copay * 100)}% (clause 6.1)")

    # Cap at Sum Insured (1.3)
    if payable > policy.sum_insured:
        payable = policy.sum_insured
        clauses.append("1.3")

    payable_rounded = round(payable)
    total_billed_rounded = round(stated_total)

    if fraud_flags or any(d.tampering_notes for d in docs):
        decision = "query"
    elif payable_rounded == 0:
        decision = "reject"
    elif "4.1" in clauses or "4.3" in clauses or "6.1" in clauses or "1.3" in clauses or payable_rounded < (total_billed_rounded - non_payable_deducted):
        decision = "partial"
    else:
        decision = "approve"

    if not reasons:
        reasons.append("Payable as per policy")

    return ClaimResult(
        decision=decision,
        payable_amount=payable_rounded,
        fields=ClaimFields(
            patient_name=patient_name,
            admission_date=admission_str,
            discharge_date=discharge_str,
            diagnosis=diagnosis,
            total_billed=total_billed_rounded,
        ),
        fraud_flags=fraud_flags,
        reason="; ".join(reasons),
        policy_clauses=sorted(set(clauses)) or ["5.1"],
    )
