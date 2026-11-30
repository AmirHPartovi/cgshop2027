# P2-R2 Rooted-Flow Graph Construction and Scalability

## Status

**Overall: PASS_WITH_LIMITATIONS**

| Area | Status |
|---|---|
| Adjacency and direct coverage equivalence | PASS |
| A1 reconciliation and canonical model fingerprints | PASS |
| Euler decoder regressions | PASS |
| Focused test and CTest registration | PASS |
| Synthetic construction matrix | PASS |
| Tier 0 memory fit | MEMORY_FIT_UNDETERMINED |
| Solver integration or official-instance execution | NOT_TESTED (out of scope) |

## Starting state and preservation

- Baseline commit: `5385d94e285148b9dd28543946703342f5c55fda`.
- New branch/worktree: `work/p2-r2-scaling` at `/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling`, based on the baseline commit.
- Original checkout remains on `main` at the baseline commit with a clean status.
- Existing dirty integration worktree `amirhosseinpartovi06-blip-prompt-7-integration` was not modified; it remains at `f43b30f986f5ac1e87e6b561aa2f7c60f3d3f665` with its pre-existing dirty changes.
- No commit, push, fetch, remote update, solver, KONT, or official Tier 0/1/2 model build was performed.

## Modified production and test sources

Only these four source/test files were edited:

- `tools/rooted_flow/graph.py`
- `tools/rooted_flow/decoder.py`
- `tests/test_rooted_flow.py`
- `tests/CMakeLists.txt`

`builder.py`, `ir.py`, `a1.py`, the P1B specification/version, and all mathematical coefficients, domains, RHS values, objective, and constraint families remain unchanged.

## Construction and decoder changes

Previously, `outgoing(vertex)` and `incoming(vertex)` filtered the complete A-arc tuple on every call. Their use inside per-vertex builder loops and multiple constraint families caused repeated O(N*A) incidence work (with additional robot/family factors). The graph now creates outgoing and incoming tuple indices in one O(N+A) pass. The indices are held in read-only mapping proxies; each vertex lookup returns only its incident tuple, in original arc order. A counting-arc regression verifies vertex queries do not rescan the arc sequence.

Previously, each of M targets scanned all N useful centers, making coverage construction O(M*N). Coverage now generates `p-c` for each target p and each unique cutter offset c, then sorts centers by the existing `(y, x)` convention. Every candidate lies in Q by the rectangle bounds; conversely, the old membership test holds exactly when a center is one of these candidates. Construction is O(M*P) candidate generation plus per-target sorting, with unchanged deduplication and coverage semantics.

The Euler decoder now consumes sorted per-vertex neighbor queues with `deque.popleft()`. Traversal consumption is O(1)-amortized per selected arc occurrence, while deterministic neighbor ordering, closed-tour semantics, and the unavoidable O(total traversal length) output remain intact.

## Equivalence and correctness evidence

The independent exhaustive coverage oracle matched direct coverage for singleton, rectangular, sparse irregular, non-convex, asymmetric-offset, negative/positive-coordinate, and translated fixtures. Outgoing and incoming adjacency matched independent full-arc scans; tests also establish one incidence per arc at each endpoint, grid degree at most four, and deterministic order.

Before editing, four fixture graph fingerprints and both canonical model SHA-256 values per fixture were captured from the pinned implementation. All graph fingerprints and all eight canonical model hashes remained identical after the changes; therefore no ordering-only or semantic canonical discrepancy was found. Hashes are asserted by `test_preoptimization_graph_and_model_fingerprints`:

| Fixture | Graph fingerprint | General-integer model SHA-256 | Binary-expanded model SHA-256 |
|---|---|---|---|
| singleton | `28e8986f2aa5538ad35bc0efb09c3ad13d0015770414f177f0840cb55f48c85a` | `eaccff7ae5cb3f14f6ac8219da5afab7e98dd56e1c1dd4c6daaf08c43e46c459` | `ac232eba9c7a4079f7117a972fa1fe5900769b714640d9d033ea5b3a3b310bbc` |
| rectangle | `54c18082b61cd92a82a1f79f2069d248fbbd673c10cebb14922eb3eae25c00fa` | `c9aa43bfb73cf4963c9271e4d85ae9cca687406f7413a58fb6e0cd632f172c97` | `881a8edf33d94f8b5cb29d0d4b65eb02d75608a79161108a6a41a2189bcc55cf` |
| irregular | `988e76521858402e21be1d66b08f627cefd569644f3d52618e29bfbf1fa24ccf` | `c799e6927313cd2f5fb8308da6ace89b239426b298e575967e8ded869e0ca640` | `e7a4510bda208bbd3bf1a1cc0dcc690c30e3d09c1f7e7d2a0be007111c7d21dc` |
| translated | `790f11c95b77b94b0a186bad6328586ad60a3becfb569907baa3376b3083a06d` | `d2d1ec67c6027567cb5e6ffecbbb8f621feae9ec2cf56bc6cee8f26b3e7a3827` | `894b5438a2ae205c50364d27b3a2b9abf3ef83fa580e7ea06f4b80a8e95d878b` |

`reconcile_with_canonical()` returned an empty mismatch for both formulations on all four fixtures. This compares variable domains/counts, each constraint family's row and nonzero counts, and total rows/nonzeros. Existing zero-arc/U=0, saturated binary codes, stationary tours, two-vertex closed routes, and repeated directed multiplicities remain covered. Decoder tests verify root closure, exact consumed multiplicities, deterministic output, and independent decoded-route verification. Canonical serialization determinism remains tested, and the existing 250-record A4 count reconciliation also passes.

## Test registration and executed tests

`tests/test_rooted_flow.py` is registered as `rooted_flow` when `Python3_Interpreter_FOUND`; CTest invokes that exact file, runs it from the project root, and sets `PYTHONDONTWRITEBYTECODE=1`. It has no solver/license dependency.

- Exact focused test file: **21 tests passed**.
- CTest `rooted_flow`: **1/1 passed**.
- CMake configured in `/tmp/cgshop2027-p2-r2-cmake-0ULpoP`; no CMake/CTest build files or logs were written under the repository `build/` tree.

No solver-dependent qualification tests were registered or run.

## Synthetic construction measurements

All inputs below are generated in memory from the recorded rectangle dimensions; none is an official instance. Each graph, general-integer, and binary-expanded stage ran in a fresh Python process. The builder timings include the builder's graph construction; the separate graph column measures `UnitGraph.from_instance()` alone. The raw 21 per-stage records contain the exact source revision, parameters, N/A/M/P/k/D/U, variables by domain and family, rows and nonzeros by constraint family, wall time, process peak RSS, success/failure, and exception detail: `results/synthetic-matrix.jsonl`. The reproducible bounded supervisor is `analysis/measure_synthetic.py`.

| Case | Targets W×H | Cutter W×H | k | N | A | M | P | D | U | Graph s | General s | Binary s | Graph / general / binary peak RSS, MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| smoke | 1×1 | 1×1 | 1 | 1 | 0 | 1 | 1 | 0 | 0 | 0.000020 | 0.000099 | 0.000112 | 16.4 / 16.5 / 16.3 |
| small | 4×3 | 2×2 | 1 | 20 | 62 | 12 | 4 | 7 | 84 | 0.000123 | 0.003707 | 0.007636 | 16.1 / 16.6 / 17.1 |
| medium-1 | 8×6 | 3×3 | 2 | 80 | 284 | 48 | 9 | 16 | 768 | 0.000651 | 0.032772 | 0.083180 | 16.4 / 21.4 / 29.4 |
| medium-2 | 16×12 | 5×3 | 3 | 280 | 1,052 | 192 | 15 | 32 | 6,144 | 0.002952 | 0.195085 | 0.601255 | 16.9 / 48.3 / 110.9 |
| medium-3 | 24×18 | 5×5 | 4 | 616 | 2,364 | 432 | 25 | 48 | 20,736 | 0.007779 | 0.632963 | 2.088965 | 18.1 / 110.7 / 317.3 |
| scale-1 | 40×30 | 7×5 | 4 | 1,564 | 6,096 | 1,200 | 35 | 78 | 93,600 | 0.023873 | 1.783292 | 6.063090 | 22.0 / 267.3 / 870.0 |
| scale-2 | 48×36 | 7×7 | 4 | 2,268 | 8,880 | 1,728 | 49 | 94 | 162,432 | 0.044085 | 2.724677 | 9.576878 | 26.5 / 403.7 / 1,343.8 |

All 21 stages succeeded; none reached the 1.9 GB safety stop. At scale-2 the general model contained 133,781 variables, 242,844 rows, and 1,078,616 nonzeros; the binary model contained 737,621 variables, 278,364 rows, and 4,737,176 nonzeros. Full domain and family breakdowns are in the raw JSONL.

### RSS measurement limits

The current host reports 17,179,869,184 bytes physical memory, 77–78% system-wide free during these checks, and no finite shell virtual-memory limit. The earlier frozen A5-03 protocol records a 2,326,450,176-byte resource cap. To remain below that observed cap, this run's supervisor stopped any child at 1,900,000,000 bytes. Peak RSS uses the child's macOS `getrusage(RUSAGE_SELF)` high-water mark with concurrent `ps` sampling; the result file records both. The maximum measured child peak was 1,343,799,296 bytes. No RSS values were inferred or substituted for a failed measurement.

## Frozen Tier 0 counts and memory assessment

The following expected counts were read from the frozen A5-02 benchmark portfolio, not built or solved. D is U/M for these records. The construction measurements above are synthetic and are intentionally presented separately.

| Frozen Tier 0 instance | k | N | A | M | P | D | U | General vars / rows / NZ | Binary vars / rows / NZ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fry33203_11k_1p4 | 1 | 18,810 | 74,662 | 11,463 | 12 | 12 | 137,556 | 280,418 / 516,446 / 1,688,962 | 1,848,320 / 591,108 / 11,171,036 |
| ics39603_9468_1l5 | 1 | 13,356 | 52,938 | 9,468 | 13 | 13 | 123,084 | 198,884 / 367,653 / 1,223,372 | 1,310,582 / 420,591 / 7,946,498 |
| pjh17845_13k_1s4 | 1 | 20,188 | 80,154 | 12,508 | 16 | 16 | 200,128 | 301,028 / 554,597 / 1,865,568 | 1,984,262 / 634,751 / 12,045,126 |
| xia16928_10k_1p4 | 1 | 19,558 | 77,570 | 10,378 | 12 | 12 | 124,536 | 291,386 / 535,137 / 1,736,598 | 1,920,356 / 612,707 / 11,587,988 |
| xib32892_14k_1s4 | 1 | 20,099 | 79,796 | 13,977 | 16 | 16 | 223,632 | 299,687 / 553,653 / 1,881,651 | 1,975,403 / 633,449 / 12,015,743 |

The Python IR in `ir.py` stores individual variable and constraint dataclass objects, per-row coefficient dictionaries, and string identifiers; the builders retain these objects and dictionaries simultaneously. A simple least-squares extrapolation from the seven observed synthetic model builds gives:

- General integer: `RSS ≈ 19,002,173 + 360.369 × NZ` bytes; projected Tier 0 range **0.460–0.697 GB**.
- Binary expanded: `RSS ≈ 19,657,862 + 279.762 × NZ` bytes; projected Tier 0 range **2.243–3.389 GB**.

These are model-building-process estimates from observed synthetic RSS, not measured Tier 0 memory. The binary projections are 1.7–2.5× beyond the largest synthetic binary nonzero count; four exceed the recorded cap and one is close to it. Given that extrapolation distance and the dictionary/object IR, **MEMORY_FIT_UNDETERMINED** is the overall classification. General-integer construction appears more likely to remain under the cap, but that is also an extrapolation, not a PASS.

## Integrity and next-stage recommendation

`P2-R2-MEASUREMENT-ENVIRONMENT.json` records the execution environment and resource limits. `P2-R2-INTEGRITY-MANIFEST.tsv` hashes the changed sources, measurement script, raw results, environment record, and this report. `P2-R2-INTEGRITY-MANIFEST.sha256` contains the manifest's own SHA-256 digest.

Outstanding blocker: no full Tier 0 construction was attempted, as required. Before any authorized Tier 0 model construction, profile the exact general/binary IR under the bounded supervisor. If memory projections remain near or above the cap, address IR representation in a separate phase (for example, compact coefficient storage or a streaming builder) with independent correctness tests; this phase deliberately did not redesign the IR.

Solver adapters, LP/MPS export, KONT/Gurobi execution, official pyutils live-instance integration, and all official instance modeling remain out of scope and NOT_TESTED.
