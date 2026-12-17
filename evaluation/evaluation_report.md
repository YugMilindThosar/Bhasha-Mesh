# Bhasha-Mesh Evaluation Report

- **Execution Mode:** `cached_deterministic_replay`
- **Total Queries:** 3
- **Verdict Accuracy:** 3/3
- **Discrepancy Category Match:** 3/3
- **Unit Ambiguity Detection:** 3/3
- **Overall Pass:** `True`

| Query ID | Languages | Expected Verdict | Actual Verdict | Risk Score | Unit Check | Pass |
| --- | --- | --- | --- | ---: | --- | --- |
| `eval_01_unit_drift_mr_en` | `mr/en` | `HIGH_RISK_MISMATCH` | `HIGH_RISK_MISMATCH` | 84 | Area drift detected: 1214.06 sq.m. vs. 1050.00 sq.m. (delta 164.06 sq.m., 13.51%). | PASS |
| `eval_02_heirship_hi_en` | `hi/en` | `HIGH_RISK_MISMATCH` | `HIGH_RISK_MISMATCH` | 91 | State-dependent regional unit detected (e.g., bigha/kanal) without deterministic state conversion; flagged for human verification. | PASS |
| `eval_03_clean_baseline_mr_en` | `mr/en` | `CONSISTENT` | `CONSISTENT` | 4 | Areas align within rounding tolerance (1011.71 sq.m. vs. 1012.00 sq.m.; delta 0.29 sq.m., 0.03%). | PASS |
