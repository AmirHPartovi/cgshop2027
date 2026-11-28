# Read-only solver architecture audit and bounded baseline

Audit directory: `build/cleanup-baseline/audit-20261025T190344.871913Z-68257/`  
Branch/HEAD: `main` / `f57bf22a7d82b329a6fd39ee5d15a3b23885b502`  
Final worktree status: clean. No source/config/test/input edits, commit, push, remote branch, PR, or workflow was performed.

## Verified outcome

- Release configure/build succeeded; CTest **17/17 passed**, 0 failed, 0 skipped. Local interpreter: `.venv/bin/python` (Python 3.13.0), official utilities `cgshop2027-pyutils==0.2.0`.
- Differential validation: 5 regression fixtures, 52 candidates, 52 official checks, 52 internal/official agreements, 0 mismatches.
- Pilot total: **162 trials**, all 15 canonical algorithms, over four actual contest instances and five valid regression fixtures. Actual workload tiers are two LIGHT, one MEDIUM, one HEAVY. Fixtures are a distinct regression-only set.
- Trial statuses: `{'TIMEOUT_WITH_VALID_INCUMBENT': 14, 'VALID_FEASIBLE': 130, 'TIMEOUT_NO_SOLUTION': 14, 'ERROR': 4}`. Official checker outcomes: `{'TIMEOUT': 5, 'VALID': 139, 'NOT_RUN': 14, '': 4}`. No optimum or exactness was asserted.
- LIGHT: `fry33203_11k_1p4`, `bgf4475_195k_3l3`; MEDIUM: `pntset0040000_90k_2s3`; HEAVY: `euronight0070000_8749k_3s12`. The medium input was selected at the median estimated raster-work point of the MEDIUM tier.
- HEAVY cell: 18 attempts, 14 `TIMEOUT_NO_SOLUTION`, 4 worker `PermissionError: [Errno 1] Operation not permitted`; no solution. Logs show the solver had loaded 8,748,612 region cells before the 10-second deadline. Treat this as an insufficient short pilot, not algorithm failure or infeasibility.
- MEDIUM cell: 18/18 candidate files passed official verification (13 completed, 5 timeout incumbents). Regression-fixture cell: 90/90 official validations passed.
- The other three actual inputs collectively: 49 official successes, 5 internal-only candidates because official verification timed out in the remaining budget. Those candidates remain below official validation level.
- No memory-limit terminations reported. Resource monitoring is sampled and may miss peaks; missing short-run RSS data is null, never zero.

## Effective run bounds

Per instance/algorithm/outer wall clock 10 seconds; 2,048 MiB memory limit; 2 concurrent solver jobs; one solver thread; seed 2027; 2 repetitions for randomized `local`, `lns`, `hybrid` (seeds 2027 and 2028); LNS 250 iterations, 5,000-anchor cap, move cap 16; TSP anchor cap 3,500; 12 2-opt passes; KONT child timeout 30 seconds, subordinate to parent budget; no global deadline. Official verification enabled. The hybrid nested portfolio excluded standalone `ilp`, while the standalone `ilp` trial remained in the 15-ID benchmark. Raw configs/fingerprints are stored in each pilot directory.

## Architecture conclusions

The 15 canonical solver IDs and source-grounded details are in `algorithm-inventory.tsv`. `ilp` is a KONT column-assignment surrogate minimizing a max sum of `2 * vertical_span + 2`, not the original closed-tour makespan; route order and exact tour length are absent. It may return a partition fallback. The public exact IP-KONT mode is not implemented; `auto_solve.py --policy exact` correctly rejects the request. There is no public `decompose` mode or exact local/global-merge proof. Region partition, MSTC, connected growth, and giant-tour splitting are heuristics. The objective metric does include the return edge, but there is no proof-grade optimum or lower bound. Full rationale is in `architecture-findings.md`.

## Findings and limitations

1. Official-verifier timeout branches in `scripts/benchmark.py` omit source/implementation metadata. Five LIGHT incumbent rows are affected; their saved JSON `meta` proves `partition_fallback` was the producer. Raw benchmark records were not changed; `pilot-provenance-recovery.tsv` supplies an audit-only supplement. Add a regression and preserve provenance on every path before a larger benchmark.
2. Four HEAVY benchmark-worker exceptions are process-monitoring errors, not solver infeasibility; diagnose before ranking reliability.
3. Five LIGHT candidates remain `internal_cpp` only because their official check timed out.
4. A 10-second HEAVY pilot is too short to support quality comparisons.
5. RSS/CPU are sampled; null is missing data, not zero.
6. `docs/architecture/repository-map.md` and `module-dependency-graph.mmd` are stale relative to this checkout (old HEAD/dirty-state/data inventory/test count).

## Integrity and data state

All 9 pilot instance inputs were SHA-256 checked before/after; all match. `data/test/master-table.tsv` SHA-256 `01c0ab7bfa680f92024bcf66f5f63087b985bfb34d9ba280cac9e74a8af71a16` matches its committed HEAD blob. No fixtures or contest JSON changed. Tracked counts: `data/instances` 250, `data/test` 75 (73 instance JSONs, README, legacy table), `tests/fixtures` 19; `build` and `.venv` have zero tracked files. `integrity-check.json` and `input-integrity.tsv` contain the evidence.

## Files and artifacts

Repository source/config/test/docs: **no files changed**. Reports and candidate artifacts are under `build/cleanup-baseline/audit-20261025T190344.871913Z-68257/` only: `audit-summary.md`, `architecture-findings.md`, `algorithm-inventory.tsv`, `inspection-scope.txt`, `commands.tsv`, `pilot-summary.tsv`, `best-official-pilot-candidate.tsv`, `pilot-provenance-recovery.tsv`, `pilot-real/`, `pilot-medium/`, `pilot-fixtures/`, `differential-results/`, build/test logs, and before/after hash ledgers.

## Next stage

Stop at this audit gate. Before the next broad experiment, add a regression for provenance persistence when official validation times out and diagnose the HEAVY worker `PermissionError`. Then begin the heuristic public-mode stage using validated candidates and improvement, keeping the exact IP-KONT and globally equivalent decomposition proof gates separate.
