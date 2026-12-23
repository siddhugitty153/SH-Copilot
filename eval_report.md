# SH-Copilot Gold-Set Evaluation Report (G1)

- **Claims Evaluated:** 20
- **Decision Accuracy:** 20/20 (100%)
- **Payable Accuracy (±₹1):** 20/20 (100%)
- **Payable MAE:** ₹0.1
- **Field Accuracy:** Name 20/20 | Admission 20/20 | Discharge 19/20
- **Avg Latency / Claim:** 16.05s

| Claim | Pred | Gold | Payable (Pred / Gold) | Flags | Latency | Status |
|---|---|---|---|---|---|---|
| CLM001 | approve | approve | ₹51,300 / ₹51,300 | — | 11.75s | PASS |
| CLM002 | partial | partial | ₹29,900 / ₹29,900 | — | 6.41s | PASS |
| CLM003 | partial | partial | ₹83,767 / ₹83,767 | — | 16.97s | PASS |
| CLM004 | approve | approve | ₹35,700 / ₹35,700 | — | 5.84s | PASS |
| CLM005 | partial | partial | ₹33,733 / ₹33,733 | — | 45.37s | PASS |
| CLM006 | approve | approve | ₹84,400 / ₹84,400 | — | 14.98s | PASS |
| CLM007 | approve | approve | ₹83,900 / ₹83,900 | — | 6.13s | PASS |
| CLM008 | query | query | ₹43,743 / ₹43,743 | total_mismatch | 6.44s | PASS |
| CLM009 | partial | partial | ₹100,080 / ₹100,080 | — | 15.93s | PASS |
| CLM010 | partial | partial | ₹44,144 / ₹44,145 | — | 6.92s | PASS |
| CLM011 | approve | approve | ₹114,500 / ₹114,500 | — | 32.7s | PASS |
| CLM012 | partial | partial | ₹40,000 / ₹40,000 | — | 47.67s | PASS |
| CLM013 | partial | partial | ₹24,000 / ₹24,000 | — | 8.38s | PASS |
| CLM014 | partial | partial | ₹56,080 / ₹56,080 | — | 7.6s | PASS |
| CLM015 | partial | partial | ₹59,844 / ₹59,845 | — | 19.49s | PASS |
| CLM016 | query | query | ₹40,000 / ₹40,000 | impossible_dates | 9.21s | PASS |
| CLM017 | approve | approve | ₹131,400 / ₹131,400 | — | 8.5s | PASS |
| CLM018 | partial | partial | ₹24,000 / ₹24,000 | — | 28.18s | PASS |
| CLM019 | partial | partial | ₹33,522 / ₹33,522 | — | 7.77s | PASS |
| CLM020 | partial | partial | ₹35,000 / ₹35,000 | — | 14.82s | PASS |
