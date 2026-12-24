import json
from datetime import date
from pathlib import Path
from typing import Callable, Optional

from app.models import ClaimFields, ClaimResult, ExtractedDocument, LineItem, PolicyInfo
from app.services.fraud import detect_fraud_signals
from app.services.policy_rag import policy_index

RULES_PATH = Path(__file__).resolve().parents[1] / "rules_config" / "policy_rules.json"
RULES = json.loads(RULES_PATH.read_text(encoding="utf-8"))

NON_PAYABLE_KEYWORDS = tuple(RULES["non_payable_keywords"])
SPECIFIC_WAITING_DIAGNOSES = tuple(RULES["waiting_periods"]["specific_diagnoses"])
PROPORTIONATE_CATEGORIES = set(RULES["proportionate_categories"])

M7_EFFECTIVE_DATE = date.fromisoformat(RULES["m7_effective_date"])
DAYCARE_PROCEDURES = tuple(RULES["daycare_procedures"])
NON_NETWORK_COPAY = float(RULES["non_network_copay_rate"])
MAX_TOTAL_COPAY = float(RULES["max_total_copay_rate"])
CLAIM_TYPE_HANDLERS: dict[str, Callable[[PolicyInfo, float, list[str], list[str]], float]] = {}


def register_claim_handler(keyword: str):
    def decorator(fn: Callable[[PolicyInfo, float, list[str], list[str]], float]):
        CLAIM_TYPE_HANDLERS[keyword] = fn
        return fn

    return decorator


def _parse_date(val: Optional[str]) -> Optional[date]:
    if not val:
        return None
    try:
        return date.fromisoformat(val.strip()[:10])
    except ValueError:
        return None


def _plan_key(plan: str) -> str:
    up = plan.upper()
    if "FAMILY" in up:
        return "FAMILY"
    if "SENIOR" in up:
        return "SENIOR"
    return "SMART"


def _is_non_payable(item: LineItem) -> bool:
    if item.category == "non_payable":
        return True
    desc = item.description.lower()
    return any(kw in desc for kw in NON_PAYABLE_KEYWORDS)


def _room_rent_limit(policy: PolicyInfo, room_type: str) -> float:
    cfg = RULES["plans"][_plan_key(policy.plan)]
    is_icu = room_type == "icu"
    if "room_rent_normal_pct" in cfg:
        pct = cfg["room_rent_icu_pct"] if is_icu else cfg["room_rent_normal_pct"]
        return policy.sum_insured * pct
    return cfg["room_rent_icu_inr"] if is_icu else cfg["room_rent_normal_inr"]


@register_claim_handler("cataract")
def _apply_cataract_sublimit(policy: PolicyInfo, payable: float, clauses: list[str], reasons: list[str]) -> float:
    sublimit = RULES["plans"][_plan_key(policy.plan)]["cataract_sublimit"]
    if payable > sublimit:
        clauses.append("4.3")
        reasons.append(f"Cataract sub-limit INR {int(sublimit):,} (clause 4.3)")
        return sublimit
    return payable


def _copay_rate(policy: PolicyInfo, network: bool = True, is_m7: bool = False) -> tuple[float, bool]:
    cfg = RULES["plans"][_plan_key(policy.plan)]
    threshold = cfg.get("copay_age_threshold")
    if threshold is not None and policy.age >= threshold:
        base_copay = float(cfg.get("copay_rate_above_threshold", 0.0))
    else:
        base_copay = float(cfg.get("copay_rate_default", 0.0))

    if is_m7 and not network:
        total_copay = min(MAX_TOTAL_COPAY, base_copay + NON_NETWORK_COPAY)
        return total_copay, True
    return base_copay, False


def _detect_claim_type(
    docs: list[ExtractedDocument],
    adm_dt: Optional[date],
    dis_dt: Optional[date],
    diagnosis: str,
    is_m7: bool,
) -> str:
    if not is_m7:
        return "inpatient"
    if any(d.is_day_care for d in docs):
        return "daycare"
    if adm_dt and dis_dt and adm_dt == dis_dt:
        return "daycare"
    diag_lower = diagnosis.lower()
    if adm_dt and dis_dt and (dis_dt - adm_dt).days <= 0 and any(kw in diag_lower for kw in DAYCARE_PROCEDURES):
        return "daycare"
    return "inpatient"


def adjudicate_claim_detailed(
    policy: PolicyInfo,
    docs: list[ExtractedDocument],
    duplicate_files: bool = False,
    prior_bill_fingerprints: Optional[set[tuple[str, str, float]]] = None,
    network: bool = True,
) -> tuple[ClaimResult, list[dict], list[dict]]:
    """Run fraud checks + deterministic rules engine. Returns (ClaimResult, line_breakdown, citations)."""
    fraud_flags, clauses, reasons = detect_fraud_signals(
        policy=policy,
        docs=docs,
        duplicate_files=duplicate_files,
        prior_bill_fingerprints=prior_bill_fingerprints,
    )

    bill_docs = [d for d in docs if d.doc_type == "final_bill"]
    primary_bill = bill_docs[0] if bill_docs else (docs[0] if docs else None)

    patient_name = next((d.patient_name for d in docs if d.patient_name), policy.member_name)
    admission_str = next((d.admission_date for d in docs if d.admission_date), "")
    discharge_str = next((d.discharge_date for d in docs if d.discharge_date), "")
    diagnosis = next((d.diagnosis for d in docs if d.diagnosis), "")

    adm_dt = _parse_date(admission_str)
    dis_dt = _parse_date(discharge_str)
    start_dt = _parse_date(policy.first_policy_start_date)
    is_accident = any(d.is_accident for d in docs)
    is_m7 = bool(adm_dt and adm_dt >= M7_EFFECTIVE_DATE)
    claim_type = _detect_claim_type(docs, adm_dt, dis_dt, diagnosis, is_m7)
    if claim_type == "daycare":
        reasons.append("Day-care procedure (no room-rent deduction)")

    line_items: list[LineItem] = primary_bill.line_items if primary_bill else []
    stated_total = (
        primary_bill.stated_total
        if (primary_bill and primary_bill.stated_total is not None)
        else sum(i.amount for i in line_items)
    )
    fields = ClaimFields(
        patient_name=patient_name,
        admission_date=admission_str,
        discharge_date=discharge_str,
        diagnosis=diagnosis,
        total_billed=round(stated_total),
    )

    # Exclusions & waiting periods
    if any(d.treatment_outside_india for d in docs):
        clauses.append("5.2")
        res = ClaimResult(
            decision="reject",
            payable_amount=0,
            fields=fields,
            fraud_flags=fraud_flags,
            reason="Treatment outside India excluded (clause 5.2)",
            policy_clauses=sorted(set(clauses)),
        )
        return res, [], policy_index.get_citations(policy.plan, res.policy_clauses)

    if start_dt and adm_dt:
        days_since_start = (adm_dt - start_dt).days
        if days_since_start < RULES["waiting_periods"]["initial_days"] and not is_accident:
            clauses.append("3.1")
            res = ClaimResult(
                decision="reject",
                payable_amount=0,
                fields=fields,
                fraud_flags=fraud_flags,
                reason="Within 30-day initial waiting period (clause 3.1)",
                policy_clauses=sorted(set(clauses)),
            )
            return res, [], policy_index.get_citations(policy.plan, res.policy_clauses)

        if days_since_start < RULES["waiting_periods"]["specific_days"] and any(
            kw in diagnosis.lower() for kw in SPECIFIC_WAITING_DIAGNOSES
        ):
            clauses.append("3.2")
            res = ClaimResult(
                decision="reject",
                payable_amount=0,
                fields=fields,
                fraud_flags=fraud_flags,
                reason="Within 24-month specific waiting period (clause 3.2)",
                policy_clauses=sorted(set(clauses)),
            )
            return res, [], policy_index.get_citations(policy.plan, res.policy_clauses)

    # Deterministic line-item arithmetic
    non_payable_deducted = 0.0
    room_rent_charged = 0.0
    proportionate_base = 0.0
    non_reduced_base = 0.0

    for item in line_items:
        if _is_non_payable(item):
            non_payable_deducted += item.amount
        elif item.category == "room_rent":
            room_rent_charged += item.amount
        elif item.category in PROPORTIONATE_CATEGORIES:
            proportionate_base += item.amount
        else:
            non_reduced_base += item.amount

    if non_payable_deducted > 0:
        clauses.append("5.1")

    room_type = primary_bill.room_type if primary_bill and primary_bill.room_type else "normal"
    days = (
        primary_bill.room_days
        if (primary_bill and primary_bill.room_days)
        else (max(1, (dis_dt - adm_dt).days) if (adm_dt and dis_dt and dis_dt >= adm_dt) else 1)
    )
    per_day_limit = _room_rent_limit(policy, room_type)
    actual_per_day = (
        primary_bill.room_rent_per_day
        if (primary_bill and primary_bill.room_rent_per_day)
        else (room_rent_charged / days if days > 0 else 0.0)
    )

    ratio = 1.0
    if claim_type != "daycare" and room_rent_charged > 0 and actual_per_day > per_day_limit:
        ratio = per_day_limit / actual_per_day
        allowed_room = per_day_limit * days
        allowed_prop = proportionate_base * ratio
        clauses.extend(["4.1", "4.2"])
    else:
        allowed_room = room_rent_charged
        allowed_prop = proportionate_base

    # Build line-item breakdown for Officer Workbench & auditability
    line_breakdown: list[dict] = []
    for item in line_items:
        if _is_non_payable(item):
            line_breakdown.append(
                {
                    "description": item.description,
                    "category": item.category,
                    "billed_amount": item.amount,
                    "payable_amount": 0.0,
                    "deduction_reason": "Non-payable item",
                    "policy_clause_ref": "5.1",
                }
            )
        elif item.category == "room_rent" and ratio < 1.0:
            line_breakdown.append(
                {
                    "description": item.description,
                    "category": item.category,
                    "billed_amount": item.amount,
                    "payable_amount": round(item.amount * ratio, 2),
                    "deduction_reason": f"Capped at room rent limit INR {int(per_day_limit):,}/day",
                    "policy_clause_ref": "4.1",
                }
            )
        elif item.category in PROPORTIONATE_CATEGORIES and ratio < 1.0:
            line_breakdown.append(
                {
                    "description": item.description,
                    "category": item.category,
                    "billed_amount": item.amount,
                    "payable_amount": round(item.amount * ratio, 2),
                    "deduction_reason": f"Proportionate deduction ({ratio:.2%})",
                    "policy_clause_ref": "4.2",
                }
            )
        else:
            line_breakdown.append(
                {
                    "description": item.description,
                    "category": item.category,
                    "billed_amount": item.amount,
                    "payable_amount": item.amount,
                    "deduction_reason": None,
                    "policy_clause_ref": None,
                }
            )

    payable = allowed_room + allowed_prop + non_reduced_base

    # Claim-type handlers (e.g. cataract sub-limit, extensible for M7)
    diag_lower = diagnosis.lower()
    for kw, handler in CLAIM_TYPE_HANDLERS.items():
        if kw in diag_lower:
            payable = handler(policy, payable, clauses, reasons)

    # Co-payment (6.1 + M7 non-network)
    copay, non_network_applied = _copay_rate(policy, network=network, is_m7=is_m7)
    if copay > 0:
        payable = payable * (1.0 - copay)
        clauses.append("6.1")
        if non_network_applied:
            reasons.append(f"Co-pay {int(round(copay * 100))}% incl. non-network 15% (capped at 30%, clause 6.1)")
        else:
            reasons.append(f"Co-pay {int(round(copay * 100))}% (clause 6.1)")

    # Sum Insured cap (1.3)
    if payable > policy.sum_insured:
        payable = policy.sum_insured
        clauses.append("1.3")

    payable_rounded = round(payable)

    if fraud_flags or any(d.tampering_notes for d in docs):
        decision = "query"
    elif payable_rounded == 0:
        decision = "reject"
    elif any(c in clauses for c in ("4.1", "4.3", "6.1", "1.3")) or (
        fields.total_billed > 0 and (payable_rounded / fields.total_billed) < 0.95
    ):
        decision = "partial"
    else:
        decision = "approve"

    if not reasons:
        reasons.append("Payable as per policy")

    final_clauses = sorted(set(clauses)) or ["5.1"]
    citations = policy_index.get_citations(policy.plan, final_clauses)

    res = ClaimResult(
        decision=decision,
        claim_type=claim_type,  # type: ignore[arg-type]
        payable_amount=payable_rounded,
        fields=fields,
        fraud_flags=fraud_flags,
        reason="; ".join(reasons),
        policy_clauses=final_clauses,
    )
    return res, line_breakdown, citations


def adjudicate_claim(
    policy: PolicyInfo,
    docs: list[ExtractedDocument],
    duplicate_files: bool = False,
    prior_bill_fingerprints: Optional[set[tuple[str, str, float]]] = None,
    network: bool = True,
) -> ClaimResult:
    result, _, _ = adjudicate_claim_detailed(
        policy=policy,
        docs=docs,
        duplicate_files=duplicate_files,
        prior_bill_fingerprints=prior_bill_fingerprints,
        network=network,
    )
    return result
