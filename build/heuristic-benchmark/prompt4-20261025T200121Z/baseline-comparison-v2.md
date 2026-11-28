# Prompt 4 heuristic benchmark comparison

New runs use seed 2027, one repetition, one concurrent solver, 10 seconds per instance/algorithm, a 2048 MiB limit, and official validation. Baseline values are from repetition 0 / seed 2027 in the read-only audit pilot (same inputs and 10-second limit); its hybrid used the earlier broader portfolio. Makespan changes are computed only when both values exist; positive means worse. Baseline candidates that did not pass the official checker are shown for diagnosis but are not treated as official-feasible quality comparisons. No value is an optimum.

New official feasibility: 8/9; baseline official feasibility: 7/9. Paired official-feasible instances: 7; unchanged: 6; improved: 1.

| Instance | Tier | Baseline status / score (official) | New status / score (official) | Change (%) | New producer / source |
|---|---|---:|---:|---:|---|
| bgf4475_195k_3l3 | LIGHT | TIMEOUT_WITH_VALID_INCUMBENT / 71760 (false) | VALID_FEASIBLE / 71760 (true) | 0.00 | partition / partition |
| euronight0070000_8749k_3s12 | HEAVY | TIMEOUT_NO_SOLUTION /  (false) | TIMEOUT_NO_SOLUTION /  (false) |  | null /  |
| fry33203_11k_1p4 | LIGHT | TIMEOUT_WITH_VALID_INCUMBENT / 13188 (true) | VALID_FEASIBLE / 13188 (true) | 0.00 | partition / partition |
| phase8-relocation | REGRESSION_FIXTURE | VALID_FEASIBLE / 38 (true) | VALID_FEASIBLE / 38 (true) | 0.00 | frederickson / frederickson |
| phase8-staircase | REGRESSION_FIXTURE | VALID_FEASIBLE / 28 (true) | VALID_FEASIBLE / 28 (true) | 0.00 | partition / partition |
| pntset0040000_90k_2s3 | MEDIUM | TIMEOUT_WITH_VALID_INCUMBENT / 62854 (true) | VALID_FEASIBLE / 61484 (true) | -2.18 | frederickson / frederickson |
| tiny-hole-multicutter | REGRESSION_FIXTURE | VALID_FEASIBLE / 6 (true) | VALID_FEASIBLE / 6 (true) | 0.00 | partition / partition |
| tiny-single | REGRESSION_FIXTURE | VALID_FEASIBLE / 0 (true) | VALID_FEASIBLE / 0 (true) | 0.00 (both zero) | partition / partition |
| tiny-square | REGRESSION_FIXTURE | VALID_FEASIBLE / 4 (true) | VALID_FEASIBLE / 4 (true) | 0.00 | partition / partition |
