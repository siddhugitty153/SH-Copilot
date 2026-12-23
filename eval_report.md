# SH-Copilot Gold-Set Evaluation Report (G1)

- **Claims Evaluated:** 20
- **Decision Accuracy:** 20/20 (100%)
- **Payable Accuracy (±₹1):** 20/20 (100%)
- **Payable MAE:** ₹0.1
- **Field Accuracy:** Name 19/20 | Admission 20/20 | Discharge 19/20
- **Avg Latency / Claim:** 9.51s

| Claim | Pred | Gold | Payable (Pred / Gold) | Flags | Latency | Status |
|---|---|---|---|---|---|---|
| CLM001 | approve | approve | ₹51,300 / ₹51,300 | — | 9.88s | PASS |
| CLM002 | partial | partial | ₹29,900 / ₹29,900 | — | 8.16s | PASS |
| CLM003 | partial | partial | ₹83,767 / ₹83,767 | — | 6.72s | PASS |
| CLM004 | approve | approve | ₹35,700 / ₹35,700 | — | 11.44s | PASS |
| CLM005 | partial | partial | ₹33,733 / ₹33,733 | — | 13.43s | PASS |
| CLM006 | approve | approve | ₹84,400 / ₹84,400 | — | 8.49s | PASS |
| CLM007 | approve | approve | ₹83,900 / ₹83,900 | — | 16.95s | PASS |
| CLM008 | query | query | ₹43,743 / ₹43,743 | total_mismatch | 7.09s | PASS |
| CLM009 | partial | partial | ₹100,080 / ₹100,080 | — | 6.92s | PASS |
| CLM010 | partial | partial | ₹44,144 / ₹44,145 | — | 6.41s | PASS |
| CLM011 | approve | approve | ₹114,500 / ₹114,500 | — | 14.06s | PASS |
| CLM012 | partial | partial | ₹40,000 / ₹40,000 | — | 10.13s | PASS |
| CLM013 | partial | partial | ₹24,000 / ₹24,000 | — | 7.94s | PASS |
| CLM014 | partial | partial | ₹56,080 / ₹56,080 | — | 6.8s | PASS |
| CLM015 | partial | partial | ₹59,844 / ₹59,845 | — | 8.11s | PASS |
| CLM016 | query | query | ₹40,000 / ₹40,000 | impossible_dates | 6.16s | PASS |
| CLM017 | approve | approve | ₹131,400 / ₹131,400 | — | 20.16s | PASS |
| CLM018 | partial | partial | ₹24,000 / ₹24,000 | — | 8.29s | PASS |
| CLM019 | partial | partial | ₹33,522 / ₹33,522 | — | 6.17s | PASS |
| CLM020 | partial | partial | ₹35,000 / ₹35,000 | — | 6.91s | PASS |
