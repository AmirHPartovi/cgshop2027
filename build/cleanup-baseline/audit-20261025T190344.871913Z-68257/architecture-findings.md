# Architecture audit findings

## Public registry and call sites

The canonical public registry is the hard-coded `src/main.cpp:360-395` conditional dispatch, not a plugin/factory registry. It exposes 15 canonical IDs. Legacy aliases are normalized by `scripts/runtime_config.py` and are not independent algorithms. CMake compiles a shared base, shared tour-construction implementation, and 15 concrete entrypoint translation units into `cgshop_core`; `tests/test_algorithms.cpp` exercises all canonical modes. Python batch runners invoke solver IDs generically. `algorithm-inventory.tsv` records each concrete entrypoint, helper functions, route assignment shape, objective/proxy, randomness, deadline behavior, validation, fallback/provenance, and callers.

`local` is initialized from a partition solution. `hybrid` runs a configured portfolio and LNS improvement. Several methods construct one route and pad other cutters with stationary tours; these are not genuine multi-cutter assignments. `BaseAlgorithm::finishCandidate`, CLI fallback handling, and `Solution::validate` preserve a complete validated candidate and distinguish requested mode, implementation, candidate source, and fallback reason. Official validation is separate from internal C++ checks and is done through `scripts/validate.py` / `cgshop2027-pyutils==0.2.0`.

## Objective and exactness

C++ `solutionMakespan` and `scripts/solution_metrics.py` use maximum closed-tour Manhattan length, including the implicit last-to-first edge. No registered algorithm has a proved approximation guarantee, proof-grade lower bound, or certified optimum for this objective.

The current `ilp` entry is an IP-KONT vertical-column assignment surrogate. It groups anchors by x-coordinate and assigns each column to one cutter. The LP minimizes `z` subject to each cutter's sum of `2 * vertical_span(column) + 2` proxy costs being at most `z`. It does not encode route ordering, inter-column travel, or actual closed-tour makespan. Routes are reconstructed and validated after the model. KONT's `OPTIMAL` can only apply to the surrogate; valid routes are not global optima. A missing/unusable assignment returns a partition fallback with explicit metadata. `scripts/ilp_coverage.py` is a separate static placement-count set-cover study, not a route lower bound. `auto_solve.py --policy exact` correctly refuses because an exact original-objective solver is unavailable.

There is no public `decompose` mode, exact local route subproblem solver, or proved global merge. `region-partition`, MSTC, connected growth, and Frederickson splitting are heuristics.

## Audit-only issues found

- **Benchmark provenance omission:** official-validation-timeout returns in `scripts/benchmark.py` omit `candidate_source`, `algorithm_implementation`, and related fields. Five internally validated `bgf4475_195k_3l3` incumbents are blank in raw `benchmark.tsv`, while their candidate JSON metadata identifies `candidate_source=partition_fallback`, `algorithm_implementation=partition`, and the requested algorithm. `pilot-provenance-recovery.tsv` supplements the records without modifying raw outputs. Add a focused regression and preserve metadata on every exit path before the next broad benchmark.
- **Worker exceptions:** four HEAVY trials have benchmark-worker `PermissionError: [Errno 1] Operation not permitted` exceptions. These are not evidence of infeasibility and need process-monitoring diagnosis before interpreting rates.
- **Official verifier timeouts:** five LIGHT candidates passed internal validation but did not finish official checking within the remaining 10-second trial wall clock. They are not official-quality eligible.
- **Short HEAVY budget:** 18 HEAVY trials yielded 14 no-solution timeouts and four worker errors; no HEAVY solution was obtained, so no quality ranking is supportable.
- **Stale documentation:** `docs/architecture/repository-map.md` describes an old HEAD, dirty `docs/architecture.md`, and local/untracked data counts that disagree with the current clean checkout. `module-dependency-graph.mmd` has an older CTest count; current CTest has 17 tests.

All raw trial artifacts, input integrity records, build/test logs, and environment/config fingerprints are retained beneath this audit directory.
