# SH-Copilot Gold-Set Evaluation Report (G1)

- **Claims Evaluated:** 20
- **Decision Accuracy:** 18/20 (90%)
- **Payable Accuracy (±₹1):** 20/20 (100%)
- **Payable MAE:** ₹0.1
- **Field Accuracy:** Name 20/20 | Admission 20/20 | Discharge 19/20
- **Avg Latency / Claim:** 34.45s

| Claim | Pred | Gold | Payable (Pred / Gold) | Flags | Latency | Status |
|---|---|---|---|---|---|---|
| CLM001 | approve | approve | ₹51,300 / ₹51,300 | — | 47.59s | PASS |
| CLM002 | partial | partial | ₹29,900 / ₹29,900 | — | 55.83s | PASS |
| CLM003 | partial | partial | ₹83,767 / ₹83,767 | — | 26.96s | PASS |
| CLM004 | approve | approve | ₹35,700 / ₹35,700 | — | 18.99s | PASS |
| CLM005 | partial | partial | ₹33,733 / ₹33,733 | — | 35.97s | PASS |
| CLM006 | approve | approve | ₹84,400 / ₹84,400 | — | 14.7s | PASS |
| CLM007 | query | approve | ₹83,900 / ₹83,900 | duplicate_bill | 24.45s | DIFF |
| CLM008 | query | query | ₹43,743 / ₹43,743 | total_mismatch | 23.18s | PASS |
| CLM009 | partial | partial | ₹100,080 / ₹100,080 | — | 36.03s | PASS |
| CLM010 | partial | partial | ₹44,144 / ₹44,145 | — | 35.7s | PASS |
| CLM011 | approve | approve | ₹114,500 / ₹114,500 | — | 35.52s | PASS |
| CLM012 | partial | partial | ₹40,000 / ₹40,000 | — | 35.1s | PASS |
| CLM013 | partial | partial | ₹24,000 / ₹24,000 | — | 36.95s | PASS |
| CLM014 | partial | partial | ₹56,080 / ₹56,080 | — | 36.04s | PASS |
| CLM015 | partial | partial | ₹59,844 / ₹59,845 | — | 36.46s | PASS |
| CLM016 | query | query | ₹40,000 / ₹40,000 | impossible_dates | 49.55s | PASS |
| CLM017 | approve | approve | ₹131,400 / ₹131,400 | — | 37.42s | PASS |
| CLM018 | partial | partial | ₹24,000 / ₹24,000 | — | 20.55s | PASS |
| CLM019 | query | partial | ₹33,522 / ₹33,522 | duplicate_bill | 43.37s | DIFF |
| CLM020 | partial | partial | ₹35,000 / ₹35,000 | — | 38.62s | PASS |
