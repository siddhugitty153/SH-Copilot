from typing import Literal, Optional
from pydantic import BaseModel, Field

DecisionType = Literal["approve", "partial", "reject", "query"]
ClaimType = Literal["inpatient", "daycare"]
JobStatusType = Literal["queued", "processing", "ready", "failed"]


class PolicyInfo(BaseModel):
    policy_number: str
    plan: str
    member_name: str
    age: int
    gender: str = ""
    date_of_birth: str = ""
    sum_insured: float
    first_policy_start_date: str


class LineItem(BaseModel):
    description: str
    category: Literal[
        "room_rent",
        "nursing",
        "doctor",
        "surgeon",
        "anaesthetist",
        "ot",
        "pharmacy",
        "implants",
        "consumables",
        "diagnostics",
        "non_payable",
        "other",
    ] = "other"
    amount: float = 0.0


class ExtractedDocument(BaseModel):
    filename: str
    page_number: int = 1
    doc_type: Literal[
        "final_bill",
        "discharge_summary",
        "prescription",
        "member_id",
        "lab_report",
        "other",
    ] = "other"
    patient_name: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    date_of_birth: Optional[str] = None
    policy_number: Optional[str] = None
    admission_date: Optional[str] = None
    discharge_date: Optional[str] = None
    diagnosis: Optional[str] = None
    is_accident: bool = False
    is_day_care: bool = False
    treatment_outside_india: bool = False
    room_type: Optional[Literal["normal", "icu"]] = None
    room_rent_per_day: Optional[float] = None
    room_days: Optional[int] = None
    bill_number: Optional[str] = None
    stated_total: Optional[float] = None
    line_items: list[LineItem] = Field(default_factory=list)
    tampering_notes: Optional[str] = None
    raw_hindi_text: Optional[str] = None
    sha256_hash: Optional[str] = None
    phash: Optional[str] = None


class ClaimFields(BaseModel):
    patient_name: str = ""
    admission_date: str = ""
    discharge_date: str = ""
    diagnosis: str = ""
    total_billed: float = 0.0


class ClaimResult(BaseModel):
    decision: DecisionType
    claim_type: ClaimType = "inpatient"
    payable_amount: float
    fields: ClaimFields
    fraud_flags: list[str] = Field(default_factory=list)
    reason: str = ""
    policy_clauses: list[str] = Field(default_factory=list)


class EvalClaimRequest(BaseModel):
    claim_id: str
    policy_number: str
    files: list[str]
    network: bool = True


class EvalClaimResponse(BaseModel):
    status_url: str


class EvalStatusResponse(BaseModel):
    status: JobStatusType
    result: Optional[ClaimResult] = None
    error: Optional[str] = None


class OfficerDecisionRequest(BaseModel):
    decision: DecisionType
    payable_amount: float
    override_reason: Optional[str] = None
    actor_id: str = "officer-1"
    network: Optional[bool] = None
    push_to_soap: bool = False


class ClaimChatRequest(BaseModel):
    question: str


class ClaimChatResponse(BaseModel):
    claim_id: str
    answer: str
