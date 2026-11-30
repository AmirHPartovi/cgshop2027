# P5.1 — Native Pipeline Performance Forensics

**Final status: `PARTIAL`**

## 1. Executive summary

P4.5's SHA-256 integrity checks pass, and its raw measurements support narrow descriptive conclusions: three tiny official fixtures were prepared five times per path, and tiny-square native E2E ran three times. The recorded medians reproduce: Python preparation 0.884/1.274/3.997 ms; native subprocess preparation 22.053/23.610/31.570 ms; native-only E2E 652.991 ms (range 630.450–682.658 ms; MAD 22.541 ms).

The apparent Python/native preparation comparison is **not an equivalent benchmark**: Python executes inside the already-running benchmark process, whereas native preparation launches `scip_p1b_solver`, loads libraries, reads/hashes/parses the file, builds and audits the model, serializes it, then the Python benchmark parses the output. P4.5 did not measure a complete reference E2E path. Native `native_solve` is an outer wrapper duration, not SCIP solve time. The P4.5 report's stage table is directionally useful, but it does not identify parser-only, model-only, or solver-only bottlenecks.

The largest measured E2E component is the two required official-verifier subprocesses: their paired sum is 337/346/369 ms, or 53.45% median paired share of the three outer E2E observations. This includes Python process startup as well as official validation and is not an optimization target under the frozen validation contract. A narrow, conditional candidate is avoiding the second native decode/serialize operation when publishing the already verified staged bytes; that entire stage is 29 ms median (29–34 ms), only 4.44% paired median E2E share, and the possible removable portion is unknown. Do not implement until an A/B measurement demonstrates material benefit and preserves atomic no-overwrite publication.

P5.1 modifies no production source or configuration. No solver run, competition instance, Tier0, census, commit, or push was performed. The evidence supports a `PARTIAL` rather than `PASS` because SCIP/model-loading and parser-component costs cannot be attributed from retained measurements.

## 2. Final status and scope

`PARTIAL` means the P4.5 evidence is valid enough to rank measured pipeline stages, but insufficient to attribute several important component costs or claim a native-vs-reference performance result. The next phase should first repair measurement boundaries and retain internal timings; only one small publication-path optimization merits a conditional experiment.

The P1B formulation, solver configuration/defaults, official input/output contract, normalization policy, and verifier remain unchanged. This is diagnosis only.

## 3. Repository baseline and safety

- Repository: `/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling`
- Branch: `work/p2-r2-scaling`
- HEAD: `5385d94e285148b9dd28543946703342f5c55fda`
- Pre-audit tracked status already contained nine modified files from P2 work; untracked P3/P4 sources, tests, and historical evidence were also present. These were preserved.
- The P5.1 audit added only this new evidence directory. No source, test, build configuration, historical evidence, or P4.5 evidence was edited.
- No git state mutation, commit, or push occurred.

## 4. P4.5 evidence integrity and evidence scope

`SHA256SUMS.txt` validated every listed P4.5 artifact; `SHA256SUMS.txt.sha256` validated the manifest itself. The P4.5 raw CSV SHA-256 is `d7958628519612ce51d33f3efd73a5295ba9f2661107f07108e09fb57765f6f1`. The P4.5 evidence directory was read-only throughout.

The raw file has 57 observations: 30 preparation rows (five repetitions × three fixtures × two paths), plus three E2E rows and 24 rounded coordinator-stage rows (eight stages × three successful E2E runs). Every row is marked non-warmup. No failed/timed-out run appears in the measured raw CSV; P4.5 separately tested timeout and failure handling. The E2E status is optimal in all three repetitions.

`fixture_matrix.csv` covers three official fixtures, five earlier structural fixtures, and 50 fixed-seed synthetic structural models. The maximum generated structural model has 5,530 variables, 10,036 constraints, and 30,903 nonzeros; generated cases were parity-only, not timed or solver-run. The three timed official models are only 5/10/18, 38/75/202, and 201/380/1,106 (variables/constraints/nonzeros).

P4.5's test code independently compares full model fields, variables, constraints, objective, coefficients, and fingerprints for official and generated cases. The results artifact nevertheless reports `N/A` fingerprints and parser field counts for the three official rows, so those claims rely on test code/logs rather than the JSON artifact alone. All three raw preparation fixtures have identical source bytes across the Python and native calls: fixture hashes match the P4.5 fixture matrix. The raw benchmark rows record byte length, not per-run SHA.

## 5. Benchmark methodology and equivalence audit

The benchmark harness (`scripts/p4_5_benchmark.py`) measures `python_prepare` using `perf_counter_ns` inside an already-running process. It measures `native_prepare` by timing a fresh `scip_p1b_solver --official-input FILE --export-only` subprocess. The two paths use the same official file and report identical dimension counts, and separate P4.5 differential tests establish structural parity. However, the timed work differs materially, so the ratios are descriptive only and **not** evidence that native parsing is slower by a specific factor.

The native preparation timer includes executable startup/dynamic-library loading, file I/O, raw-byte SHA-256, JSON/schema parsing, geometry rasterization/canonicalization, graph and movement-arc construction, P1B model construction, native audit, model JSON serialization, and Python output JSON parsing/counting. Python preparation includes `read_bytes`, Python official parsing/rasterization, the Python graph/model build, canonical JSON generation and hashing; Python module/interpreter startup is excluded. It performs no equivalent native-process launch, and the output handling is different. The native raw fingerprint column is empty; `native_prepare` returns `instance_identity`, not a model fingerprint, and the caller discards it. No model coefficient map is recorded in benchmark raw output.

The source code verifies the same fixture path was used by both prep calls, but the raw CSV does not retain its SHA. Current fixture hashes match the P4.5 matrix. One thread is passed to the native E2E solver, but P4.5's `random_seed=20261130` field is metadata only: the native CLI/backend does not set SCIP's random seed. The backend sets one thread and `randomization/permutevars=false`; no solver time/node limit is passed, while the process timeout is 30 seconds. Thus the report's fixed-seed statement overstates the applied solver controls.

Only native E2E was measured. `ir_solver` is discovered by the harness but not used. There is no Python-reference complete solve → normalization → decode → serialize → verifier result and no paired solver-time comparison. Solver runtime comparisons are therefore unavailable, not merely low-confidence.

## 6. Recomputed timing statistics

`recomputed_benchmark_statistics.csv` independently recomputes count, median, min, max, and median absolute deviation from every raw observation. All sample sizes are 3 or 5, so p95 is reported as `UNAVAILABLE` rather than implying a stable tail estimate. There are no warmups to exclude and no failed measurements in the raw dataset. The three native E2E totals reproduce the P4.5 report: 630.449959, 652.991208, 682.657584 ms; median 652.991208 ms; MAD 22.541249 ms.

The three paired verifier sums are 337, 346, and 369 ms. Their per-run shares of outer E2E are 53.45%, 52.99%, and 54.05%; median 53.45%. This is a useful tiny-fixture workload attribution, but stage timers are rounded to whole milliseconds and include verifier subprocess startup. Do not add independent stage medians to reconstruct total time.

The five-sample prep statistics reproduce P4.5's summary. Python/native prep timing dispersion is small in these repeated tiny runs, but the sample is too small for a defensible p95 or general workload inference. The hole-multicutter Python max (5.342 ms) is a visible small-sample outlier; it does not affect the median/MAD conclusion.

## 7. Timing-boundary map

See `timing_boundary_matrix.csv` for every required stage and explicit reference/native start/end events. The key E2E boundaries are:

- Outer E2E: benchmark timer starts immediately before launching the Python coordinator subprocess. It includes coordinator startup, pipeline work, process launches, stage file I/O, both verifier subprocesses, and all nested stages. Temporary directory creation is outside this outer timer.
- `input_acquisition`: despite its label, includes Python official parsing/rasterization, graph construction, and Python P1B model building. Raw hash and input copy occur before this stage timer (but inside outer E2E).
- `native_solve`: starts before the native solver subprocess and ends after the coordinator receives stdout, writes solver artifacts, parses the JSON, and records/hashes stage artifacts. It includes native parsing, native graph/model build and audit, SCIP setup/loading, optimization, assignment extraction, and process overhead.
- `python_normalization` and `accepted_handoff`: each is rounded to integer milliseconds. Recorded zeros mean under 0.5 ms at this reporting precision, not zero work.
- `native_decode_and_serialize`: includes a fresh native process, input/model reconstruction, accepted-handoff validation, decoding, serialization, output I/O, and coordinator hashing.
- `official_verifier` and `official_verifier_final`: two sequential fresh Python processes; each includes interpreter startup, instance/solution parsing, checker work, log writing and hashes.
- `final_publication`: fresh native process repeats input/model reconstruction and handoff validation/decode/serialization for the final path, then compares final and staged hashes. Its 29 ms median is not a pure copy or serializer time.

The native CLI itself emits graph build, model build, SCIP model construction, SCIP solve, and extraction timings. These inner metrics are not captured in `benchmark_raw.csv`; benchmark temporary directories are removed after each E2E call, so the stdout logs are not retained there. Although SCIP timing fields exist in code, they are not evidence in the P4.5 raw benchmark.

## 8. Parser timing analysis

P4.5's 22–32 ms is **native official-input → model export subprocess time**, not parser-only time. The parser reads original bytes, computes SHA-256, parses JSON with duplicate-key-compatible handling, validates schema/geometry, rasterizes target/cutter cells, and canonicalizes center-relative offsets. In the same process, `scip_p1b_solver` constructs the graph and P1B model, audits it, and serializes the model. The benchmark then parses the JSON output in Python. Native parser-only time, hash-only time, process startup, library load, graph/model, and serialization are not separately observed.

Python's 0.9–4.0 ms includes in-process reading/hash, Python parsing/rasterization, graph/model construction, canonical JSON and fingerprinting, but not interpreter/import startup. It is not an equivalent workload boundary. No evidence identifies the JSON parser as the dominant part of the native measurement. P5.2 should use one matched harness and timers around file read/hash, parse/schema, rasterization/canonicalization, graph/arcs, P1B build/audit, serialization, and process startup separately; do not modify production parser code just to add timers in P5.1.

## 9. Graph and P1B model construction

P4.5 confirms semantic parity, not a time comparison of the same isolated builder boundary. The three timed fixtures agree in variable, constraint, and nonzero counts, and the differential test code compares complete model maps/fingerprints. The raw prep benchmark does not record the native fingerprint or coefficient map and includes unlike process/output overhead. Native `graph_construction_seconds` and `native_model_build_seconds` are emitted by the solver CLI, but `--export-only` preparation records no such values in the raw table. The 50 synthetic models (up to 5,530 variables) prove structural coverage only; they do not establish construction scalability.

No P1B formulation change is indicated. Avoidable graph/model construction cost remains unmeasured and not a justified optimization target.

## 10. SCIP initialization, model loading, and solve

P4.5's 52 ms median `native_solve` (51–55 ms) is the pipeline wrapper's full native-solver subprocess stage, not SCIP solve time. It includes process startup, official input parsing, graph/model build and native structural audit, SCIP environment initialization and variable/constraint construction, `SCIPsolve`, extraction of the complete raw assignment, output serialization, and coordinator file/JSON handling.

`ScipBackend.cpp` separately measures SCIP model construction, `SCIPsolve()` wall time, and solution extraction; these are printed in native solver JSON. They were not retained in the P4.5 benchmark rows/run artifacts. Presolve, root LP, heuristics, branch-and-bound, and LP iterations are not separately reported. No Python-reference solver run exists. Therefore SCIP solve cannot be ranked against model construction or the reference path, and no claim that C++ invocation is faster than PySCIPOpt is supportable.

## 11. Normalization and handoff

The Python `normalize_assignment` acceptance gate remains mandatory and untouched. The three P4.5 stage rows display `0 ms` because the pipeline rounds to whole milliseconds; these values only bound each stage below roughly half a millisecond and do not support a cost claim. The normalization stage also persists a summary and hashes its artifacts; `accepted_handoff` validates accepted normalized data, builds provenance envelope, serializes it, and hashes artifacts.

No Python model-load, assignment JSON load, normalizer subcomponent, or handoff serialization timing is isolated. Do not bypass, weaken, or port the normalizer based on this evidence. Provenance includes exact raw-input SHA, canonical instance identity, model fingerprint and accepted assignment; a future interface change requires exact differential acceptance tests.

## 12. Decoder, serialization, verifier, and publication

`native_decode_and_serialize` median is 27 ms (27–29 ms), but includes native process startup, reparsing/rebuilding the official model, accepted-handoff validation, decode, serialization, output file write and coordinator checks. `final_publication` median is 29 ms (29–34 ms), with the same repeated native parse/build/decode/serialize work directed at the final path. These are wrapper costs, not decoder-only or serializer-only timings.

The official verifier stages are 171 ms (167–185) and 179 ms (166–184) medians; each includes a new Python interpreter process and official instance/solution parsing plus validation. The final verifier is run after publication and byte-equality checking. Do not weaken or remove either required verification step, and do not modify the official verifier. The direct measurable opportunity is the second native finalization invocation, but preserving race-safe no-overwrite publication and staged/final byte identity is mandatory.

## 13. Memory and scalability

P4.5 raw `peak_rss_bytes`, CPU-time, and LP-iteration fields are blank/unavailable. The 16 GiB value in environment metadata is physical system memory, not process RSS. No comparable peak-memory measurements exist for Python/native, model construction, JSON interchange, SCIP, or orchestration. The benchmark uses short-lived temporary E2E directories, but does not preserve failure-cleanup evidence for all filesystem artifacts; robustness tests only establish their specific assertions.

Only three tiny official inputs were solver-run. The largest P4.5 synthetic model was 5,530 variables/10,036 constraints/30,903 nonzeros, but it was structural-parity-only and had no timing, memory, or solver measurement. The project is performance-qualified only on tiny official fixtures; it supports no competition-scale or memory-scaling claim.

## 14. Reproducibility and environment

The benchmark environment is recorded in `environment.json`: macOS 27.2.1, arm64 Apple M1 Pro, 16 GiB system memory, Apple clang 17, C++17, CMake 4.5.1, default/unset CMake build type, SCIP 10.1.0, P4.5 isolated SDK, Python 3.13.0, and `cgshop2027-pyutils==0.2.0`. P4.5 used one native solver thread, no solver time/node limit, and 30-second process timeout; the outer E2E subprocess timeout is 60 seconds. Seed 20261130 is recorded but not applied by the native CLI. No CPU-load telemetry or per-process RSS was recorded.

The same checked-in fixture paths were passed to both prep functions; their raw SHA-256 values match `fixture_matrix.csv`. Benchmark summary and exact per-run values are in `recomputed_benchmark_statistics.csv`; raw evidence remains in the historical P4.5 directory.

## 15. Ranked bottlenecks and candidate decisions

`bottleneck_ranking.csv` ranks the measured stages, while distinguishing runtime contribution from justified optimization:

1. Two official verifiers: about 53.45% of the tiny-square E2E wall clock, but mandatory and externally owned; `NOT_JUSTIFIED` to optimize here.
2. Native solve wrapper: about 52 ms / 7.96% paired share, but inner SCIP/model timings were not preserved; `NOT_JUSTIFIED` pending instrumentation.
3. Native final publication: 29 ms / 4.44% paired share; the current code repeats model reconstruction and decoding. `MEDIUM_PRIORITY_CONDITIONAL` for a matched P5.2 A/B only.
4. Native parser/prep: 22–32 ms but unlike Python boundaries; `NOT_JUSTIFIED` until decomposed.
5. Normalization: displayed as 0 ms due rounding; no measurable cost; preserve the acceptance gate.

The fraction estimates for stages were computed per paired repetition as stage duration divided by that same repetition's outer E2E duration; no residual subtraction or sum of independent medians is used. They apply only to tiny-square and rounded stage clocks.

## 16. P5.2 specification and rollback criteria

The only conditional implementation candidate is to publish the already verified staged solution bytes without launching a second native parse/model-build/decode/serialize operation. It must preserve atomic no-overwrite and race semantics, exact byte identity, all raw/model provenance checks, and final official verification. `optimization_candidates.json` includes target files, evidence, benefit boundary, invariants, regression requirements, threshold, and rollback criteria.

Before implementation, run at least 20 paired tiny-square E2E repetitions with equivalent build/input/solver settings and compare outer E2E and publication boundaries. A candidate qualifies only if median E2E improves by at least 15 ms or 3%, with exact staged/final SHA equality, collisions/races rejected, and both verifier steps still passing. The measured 29 ms entire publication stage is an upper bound, not a promised saving. If atomic no-overwrite cannot be preserved or the improvement is below threshold/noise, do not implement.

First priority for P5.2 is to repair the benchmark: measure process startup separately; add stable stage-level raw logs; preserve native solver JSON timing fields and model fingerprints; apply and record a fixed SCIP seed if a seed is intended; measure reference and native under identical process/work boundaries; run at least 20 pairs; and keep the mandatory Python normalizer and official verifier. Do not expand to competition instances in that instrumentation pass.

## 17. Explicit no-change and scope statement

No production source, test, or configuration file was modified during P5.1. Historical P4.5 and P4.1–P4.4 evidence was read-only. No KONT, Gurobi, SCIP solve, official Tier 0/1/2 instance model, census, or additional benchmark was run. No commit or push occurred.
