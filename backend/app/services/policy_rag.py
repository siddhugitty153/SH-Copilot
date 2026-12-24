import re
from pathlib import Path
from typing import Optional

import fitz  # PyMuPDF

POLICIES_DIR_CANDIDATES = [
    Path(__file__).resolve().parents[2] / "policies",  # backend/policies (Docker & local)
    Path(__file__).resolve().parents[4] / "policies",  # e:\Acciojiobs\policies
    Path(__file__).resolve().parents[3] / "data" / "starr_claims_v1" / "policies",
]

CLAUSE_PATTERN = re.compile(r"(?m)^(\d+\.\d+)\s+([^\n]+(?:\n(?!\d+\.\d+\s).*)*)")

# Fallback clause snippets when policy PDFs are not mounted (e.g. minimal container)
FALLBACK_CLAUSES: dict[str, str] = {
    "1.3": "Sum insured is the maximum amount payable in a policy year.",
    "3.1": "Initial waiting period: Expenses for any illness contracted within 30 days of the first policy start date are not payable (except accidents).",
    "3.2": "Specific waiting period: Cataract, inguinal hernia, knee replacement, hysterectomy and kidney stones are payable only after 24 months.",
    "4.1": "Room rent limit applies per day for normal room and ICU.",
    "4.2": "Proportionate deduction applies to nursing, doctor, surgeon, anaesthetist and OT charges when room rent exceeds limit.",
    "4.3": "Cataract surgery sub-limit applies per eye, inclusive of all charges, after other deductions.",
    "5.1": "Non-payable items: admission kit, toiletries, attendant charges, documentation charges, gloves, diet charges for attendant, telephone charges, cosmetic charges.",
    "5.2": "Cosmetic treatment, self-inflicted injury and treatment outside India are excluded.",
    "6.1": "Co-payment applies after all other deductions and sub-limits.",
    "7.4": "Fraud and misrepresentation: Claims supported by duplicate, altered or inconsistent documents will be investigated and may be denied.",
}


def _find_policies_dir() -> Optional[Path]:
    for candidate in POLICIES_DIR_CANDIDATES:
        if candidate.exists():
            return candidate
    return None


class PolicyClauseIndex:
    """Indexes policy PDFs by clause_id so adjudication returns exact page + quote citations."""

    def __init__(self) -> None:
        self._clauses: dict[str, dict[str, dict]] = {}
        self._loaded = False

    def _load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        pdir = _find_policies_dir()
        if not pdir:
            return

        plan_files = {
            "SMART": "smart_policy_wording.pdf",
            "FAMILY": "family_policy_wording.pdf",
            "SENIOR": "senior_policy_wording.pdf",
        }
        for plan_key, filename in plan_files.items():
            pdf_path = pdir / filename
            if not pdf_path.exists():
                continue
            doc = fitz.open(pdf_path)
            plan_map: dict[str, dict] = {}
            for page_idx, page in enumerate(doc, start=1):
                text = page.get_text()
                for match in CLAUSE_PATTERN.finditer(text):
                    cid = match.group(1)
                    quote = " ".join(match.group(2).split())[:260]
                    plan_map[cid] = {"clause_id": cid, "page": page_idx, "quote": quote}
            self._clauses[plan_key] = plan_map

    def get_citations(self, plan: str, clause_ids: list[str]) -> list[dict]:
        self._load()
        plan_upper = plan.upper()
        plan_key = "SMART" if "SMART" in plan_upper else ("FAMILY" if "FAMILY" in plan_upper else "SENIOR")
        plan_map = self._clauses.get(plan_key, {})
        results: list[dict] = []
        for cid in sorted(set(clause_ids)):
            if cid in plan_map:
                results.append(plan_map[cid])
            else:
                results.append(
                    {
                        "clause_id": cid,
                        "page": 1,
                        "quote": FALLBACK_CLAUSES.get(cid, f"Policy clause {cid}"),
                    }
                )
        return results


policy_index = PolicyClauseIndex()
