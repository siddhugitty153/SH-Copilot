# SH-Copilot Gold-Set Evaluation Report (G1)

- **Claims Evaluated:** 20
- **Decision Accuracy:** 20/20 (100%)
- **Payable Accuracy (±₹1):** 20/20 (100%)
- **Payable MAE:** ₹0.1
- **Field-Level F1:** 98.75% (Name 20/20 | Adm 20/20 | Dis 19/20 | Diag 20/20)
- **Avg Latency / Claim:** 7.36s
- **Est. VLM Cost / Claim:** ₹0.08

| Claim | Pred | Gold | Payable (Pred / Gold) | Flags | Latency | Status |
|---|---|---|---|---|---|---|
| CLM001 | approve | approve | ₹51,300 / ₹51,300 | — | 9.45s | PASS |
| CLM002 | partial | partial | ₹29,900 / ₹29,900 | — | 5.25s | PASS |
| CLM003 | partial | partial | ₹83,767 / ₹83,767 | — | 7.05s | PASS |
| CLM004 | approve | approve | ₹35,700 / ₹35,700 | — | 26.93s | PASS |
| CLM005 | partial | partial | ₹33,733 / ₹33,733 | — | 8.21s | PASS |
| CLM006 | approve | approve | ₹84,400 / ₹84,400 | — | 7.27s | PASS |
| CLM007 | approve | approve | ₹83,900 / ₹83,900 | — | 4.85s | PASS |
| CLM008 | query | query | ₹43,743 / ₹43,743 | total_mismatch | 5.45s | PASS |
| CLM009 | partial | partial | ₹100,080 / ₹100,080 | — | 5.47s | PASS |
| CLM010 | partial | partial | ₹44,144 / ₹44,145 | — | 5.63s | PASS |
| CLM011 | approve | approve | ₹114,500 / ₹114,500 | — | 6.85s | PASS |
| CLM012 | partial | partial | ₹40,000 / ₹40,000 | — | 4.96s | PASS |
| CLM013 | partial | partial | ₹24,000 / ₹24,000 | — | 4.68s | PASS |
| CLM014 | partial | partial | ₹56,080 / ₹56,080 | — | 7.08s | PASS |
| CLM015 | partial | partial | ₹59,844 / ₹59,845 | — | 6.82s | PASS |
| CLM016 | query | query | ₹40,000 / ₹40,000 | impossible_dates | 4.69s | PASS |
| CLM017 | approve | approve | ₹131,400 / ₹131,400 | — | 5.94s | PASS |
| CLM018 | partial | partial | ₹24,000 / ₹24,000 | — | 6.76s | PASS |
| CLM019 | partial | partial | ₹33,522 / ₹33,522 | — | 6.48s | PASS |
| CLM020 | partial | partial | ₹35,000 / ₹35,000 | — | 7.33s | PASS |
