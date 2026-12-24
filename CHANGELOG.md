# Changelog

## [2.0.0] — 2026-12-24 (M7 Scope Change)

### Added
- **Effective-Date Rule Versioning (`2027-01-01` cut-off):** Claims with `admission_date >= 2027-01-01` apply the new policy-year rules; claims admitted before `2027-01-01` (including all in-queue 2026 claims and the 20-claim gold set) retain original rules with zero regression.
- **Day-Care Claim Type (`"claim_type": "inpatient" | "daycare"`):**
  - Detects day-care claims when discharge summary indicates `"day care"` / `"day-care"` (`is_day_care=True`) or `admission_date == discharge_date` (covering cataract surgery, dialysis, chemotherapy, lithotripsy, tonsillectomy, and endoscopic procedures).
  - Exempts day-care claims from Clause 4.1 room-rent capping and Clause 4.2 proportionate deduction while preserving Clause 5.1 non-payables, waiting periods, cataract sub-limits, and co-pays.
  - Exposed `"claim_type"` in `GET /api/eval/claims/{claim_id}` and rendered in the Officer Workbench Queue, Claim Detail header, and decision reason.
- **Non-Network Hospital Co-Pay (`network == False`):**
  - Adds `15%` co-pay after all other deductions on top of age/plan co-pay (`SMART 61+`: 10%, `SENIOR`: 20%), capped at `30%` total co-pay.
  - Added `Network / Non-Network` badge and officer toggle in the Claim Detail Workbench.

### Why
- Starr Health approved policy-year updates effective `2027-01-01` requiring date-versioned adjudication without disrupting claims already in the queue.

### Verification
- `pytest` (`backend/tests/`): **12/12 passing** (8 existing + 4 new `test_m7.py` tests).
- `scripts/eval_m7.py`: **5/5 passing** across day-care, non-network, combined, and pre-2027 cut-off cases.
- `scripts/run_evals.py 20` (Gold Set): **20/20 decision, 20/20 payable (MAE ₹0.10)** unchanged.
