from datetime import date
from difflib import SequenceMatcher
from typing import Optional

from app.models import ExtractedDocument, PolicyInfo


def _parse_date(val: Optional[str]) -> Optional[date]:
    if not val:
        return None
    try:
        return date.fromisoformat(val.strip()[:10])
    except ValueError:
        return None


def _normalize(text: Optional[str]) -> str:
    if not text:
        return ""
    return " ".join(text.lower().strip().split())


def _name_similarity(a: str, b: str) -> float:
    na, nb = _normalize(a), _normalize(b)
    if not na or not nb:
        return 1.0
    if na == nb:
        return 1.0
    return SequenceMatcher(None, na, nb).ratio()


def detect_fraud_signals(
    policy: PolicyInfo,
    docs: list[ExtractedDocument],
    duplicate_files: bool = False,
    prior_bill_fingerprints: Optional[set[tuple[str, str, float]]] = None,
) -> tuple[list[str], list[str], list[str]]:
    """Return (fraud_flags, clauses, reasons) for a claim."""
    flags: list[str] = []
    clauses: list[str] = []
    reasons: list[str] = []

    def add_flag(flag: str, reason: str) -> None:
        if flag not in flags:
            flags.append(flag)
        if "7.4" not in clauses:
            clauses.append("7.4")
        reasons.append(reason)

    # 1. Duplicate bill / document detection
    if duplicate_files:
        add_flag("duplicate_bill", "Duplicate document or bill detected (clause 7.4)")

    bill_docs = [d for d in docs if d.doc_type == "final_bill"]
    bill_numbers = [d.bill_number for d in bill_docs if d.bill_number]
    if len(bill_docs) > 1 and len(set(bill_numbers)) < len(bill_numbers):
        add_flag("duplicate_bill", "Duplicate bill number across submitted bills (clause 7.4)")

    if prior_bill_fingerprints:
        for b in bill_docs:
            if b.bill_number and b.stated_total is not None:
                fp = (_normalize(b.patient_name or policy.member_name), _normalize(b.bill_number), round(b.stated_total, 2))
                if fp in prior_bill_fingerprints:
                    add_flag("duplicate_bill", f"Bill {b.bill_number} matches a previously submitted claim (clause 7.4)")

    # 2. Name / Age mismatch against core policy & across documents
    for d in docs:
        if d.patient_name and _name_similarity(d.patient_name, policy.member_name) < 0.80:
            add_flag("name_age_mismatch", f"Patient name mismatch: {d.patient_name} vs {policy.member_name} (clause 7.4)")
        if d.age is not None and abs(d.age - policy.age) > 2:
            add_flag("name_age_mismatch", f"Patient age mismatch: {d.age} vs {policy.age} (clause 7.4)")

    # 3. Impossible / conflicting dates
    adm_dates = {d.admission_date for d in docs if d.admission_date}
    dis_dates = {d.discharge_date for d in docs if d.discharge_date}
    adm_dt = _parse_date(next(iter(adm_dates), None))
    dis_dt = _parse_date(next(iter(dis_dates), None))

    if len(adm_dates) > 1 or len(dis_dates) > 1 or (adm_dt and dis_dt and dis_dt < adm_dt):
        add_flag("impossible_dates", "Discharge date before admission date or conflicting dates on documents (clause 7.4)")

    # 4. Bill total vs line items mismatch
    primary_bill = bill_docs[0] if bill_docs else (docs[0] if docs else None)
    if primary_bill and primary_bill.line_items and primary_bill.stated_total is not None:
        items_sum = sum(i.amount for i in primary_bill.line_items)
        if abs(items_sum - primary_bill.stated_total) > 5.0:
            add_flag("total_mismatch", "Bill total does not match its line items (clause 7.4)")

    # 5. Tampering notes from VLM
    if any(d.tampering_notes for d in docs):
        if "7.4" not in clauses:
            clauses.append("7.4")
        reasons.append("Potential document alteration detected (clause 7.4)")

    return flags, clauses, reasons
