# Prompt 4 heuristic benchmark comparison

New runs use seed 2027, one repetition, one concurrent solver, a 10-second per-instance/algorithm timeout, 2048 MiB, and official validation. Baseline is the seed-2027 first repetition from the read-only audit pilot. Makespan change is `(new / baseline - 1) * 100`; positive values are worse. The baseline pilot used a broader hybrid portfolio; results are best-known feasible values, not optima.

Coverage: 9 paired/unpaired instances; 8/9 new trials officially feasible; 1 new trials without valid solution.

| Instance | Baseline status / makespan | New status / makespan | Change | New producer | New source |
|---|---:|---:|---:|---|---|
| bgf4475_195k_3l3 | TIMEOUT_WITH_VALID_INCUMBENT / 71760 | VALID_FEASIBLE / 71760 | 0.00% | partition | partition |
| euronight0070000_8749k_3s12 | TIMEOUT_NO_SOLUTION /  | TIMEOUT_NO_SOLUTION /  | % | null |  |
| fry33203_11k_1p4 | TIMEOUT_WITH_VALID_INCUMBENT / 13188 | VALID_FEASIBLE / 13188 | 0.00% | partition | partition |
| phase8-relocation | VALID_FEASIBLE / 38 | VALID_FEASIBLE / 38 | 0.00% | frederickson | frederickson |
| phase8-staircase | VALID_FEASIBLE / 28 | VALID_FEASIBLE / 28 | 0.00% | partition | partition |
| pntset0040000_90k_2s3 | TIMEOUT_WITH_VALID_INCUMBENT / 62854 | VALID_FEASIBLE / 61484 | -2.18% | frederickson | frederickson |
| tiny-hole-multicutter | VALID_FEASIBLE / 6 | VALID_FEASIBLE / 6 | 0.00% | partition | partition |
| tiny-single | VALID_FEASIBLE / 0 | VALID_FEASIBLE / 0 | % | partition | partition |
| tiny-square | VALID_FEASIBLE / 4 | VALID_FEASIBLE / 4 | 0.00% | partition | partition |
