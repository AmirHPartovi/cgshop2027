# P4.5 — Differential Validation, Robustness, and Controlled Benchmarks

## 1. Executive summary

**Final status: `OPT_IN_ONLY`**

P4.5 established correctness across the existing P4.4 pipeline for its tested
scope: three repository official tiny fixtures, five earlier P3 synthetic P1B
fixtures, and 50 fixed-seed deterministic small synthetic models. Native/Python
P1B structural parity passed for every designated fixture. Native/Python
decoder and serializer behavior passed the existing P4.3/P4.4 differential
tests, and the P4.5 solver-backed official-input subset was accepted by the
existing verifier.

Robustness tests passed for missing input, output collision, process timeout,
verifier timeout, reused run IDs, and corrupt accepted-handoff envelopes.
The P4.5 hardening change added explicit solver/verifier process timeouts and
safe rejection of reused isolated run directories.

The bounded benchmark measured native process startup and end-to-end stages,
but did not establish a measurable native performance advantage in the tested
tiny scope. Native parsing is materially slower as a process than Python
in-process preparation, and solver/runtime overhead does not compensate for
that difference in the measured fixtures. P4.5 therefore does not justify
default-path activation and recommends opt-in-only use.

## 2. Initial Git state

- Repository: `/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling`
- Branch: `work/p2-r2-scaling`
- HEAD: `5385d94e285148b9dd28543946703342f5c55fda`
- Pre-existing P2/P3/P4.3/P4.4 work remained uncommitted and was preserved.
- No reset, clean, stash, branch switch, rebase, commit, push, evidence edit,
  or integration-worktree edit occurred.

## 3. Previous evidence and integrity

P4.1, P4.2, P4.3, P4.4, P3 P1B builder, and P3 SCIP backend evidence
manifests were verified before use. The P4.1-P4.4 manifests and P3 manifests
all returned `PASS`.

P4.5 did not modify or reuse a previous evidence directory. Historical reports
were read but live executable behavior was treated as authoritative.

## 4. Implementations compared

The reference side used the repository Python official parser/rasterizer,
`RootedFlowInstance`, `UnitGraph`, `build_general_integer`, existing
normalization, Python decoder and official pyutils bridge where available.

The native side used the P4.2 official parser, native graph/P1B builder,
SCIP backend, P4.3 handoff validation, native decoder/serializer and P4.4
coordinator.

The benchmark used one-thread SCIP 10.1.0, fixed seed `20261130`, no solver
time limit or node limit beyond the P4.5 30-second process cap, and the same
small official fixtures.

## 5. Fixture matrix

The matrix contains 58 fixtures:

- 3 checked-in official tiny fixtures:
  `tiny-single`, `tiny-square`, `tiny-hole-multicutter`.
- 5 P3 synthetic structural fixtures.
- 50 fixed-seed P4.5 synthetic cell-set models.

The synthetic generator used seed `20261130` and individual seeds `0–49`.
Targets were rectangular-grid subsets; cutter offsets were sampled from the
same grid; robot counts were 1–3. No official JSON was fabricated for these
models. They were structural-only fixtures and were not solver-backed.

Exact provenance and dimensions are in `fixture_matrix.csv`.
All 50 synthetic P1B models and all 5 P3 synthetic models passed structural
parity. All 3 official fixtures passed parser/canonical/model parity and full
native end-to-end official-verifier execution.

## 6. Differential correctness

`differential_results.json` records each designated fixture. There were no
observed parser, model, decoder or serializer mismatches.

The 50 synthetic test was structural only, so decoder, serializer and official
verifier fields are marked `NOT_APPLICABLE`. The three official fixtures
completed solver-backed end-to-end native execution and official verification.

The P4.3/P4.4 differential suite remains the authoritative accepted-assignment
decoder/serializer comparison; P4.5 reran it in CTest and direct Python tests.

## 7. Robustness

`robustness_results.csv` records:

| Test | Result |
|---|---|
| Missing input | PASS |
| Existing output collision | PASS |
| Solver-process timeout | PASS |
| Verifier-process timeout | PASS |
| Reused run ID | PASS |
| Corrupt accepted handoff | PASS |

An existing destination remained byte-identical. Timeout and corrupt-handoff
tests left no final output. Temporary run directories were isolated and stale
run IDs were rejected.

No verifier-failure implementation was modified. The verifier timeout test
uses the coordinator process boundary only.

## 8. Benchmark methodology

Each parse/model fixture ran five repetitions. The tiny-square end-to-end
pipeline ran three repetitions with a 30-second process cap and one SCIP thread.
Measurements used monotonic wall clocks. Missing CPU, RSS and LP-iteration
metrics are explicitly marked unavailable.

The benchmark did not use competition instances, census data or Tier0.
The ceiling for P4.5 work remained below 5,000 variables and 30 solver seconds
per run.

## 9. Results

The complete timing summary is in `benchmark_summary.csv` and raw records are
in `benchmark_raw.csv`.

For the three fixture preparation measurements:

| Fixture | Python median | Native process median |
|---|---:|---:|
| tiny-single | 0.884 ms | 22.053 ms |
| tiny-square | 1.274 ms | 23.610 ms |
| tiny-hole-multicutter | 3.997 ms | 31.570 ms |

For tiny-square:

| Stage | Median |
|---|---:|
| Native solve | 52 ms |
| Native decode/serialize | 27 ms |
| Staged official verifier | 171 ms |
| Final publication | 29 ms |
| Final official verifier | 179 ms |
| Complete end-to-end pipeline | 653 ms |

The 653 ms median had 630–683 ms range and 22.54 ms MAD. The native stage
comparison does not establish a total-performance advantage. Python
preparation is faster than native process startup in the measured tiny scope.
The SCIP solve itself is dominated by end-to-end verification and process
startup for these fixtures.

Peak RSS and LP iterations were unavailable. CPU-time fields were unavailable
at the stage boundary and are not fabricated.

## 10. Build and regression

A fresh P4.5 SCIP build was configured with:

- SCIP enabled.
- P4.2 SDK path.
- P4.5 pyutils virtual-environment Python.
- `CMAKE_CXX_STANDARD=17`.

Fresh CTest result: 29/29 passed, zero failed, zero not run.

Direct Python regression:

- Rooted-Flow reference: 33/33.
- Official bridge: 9/9.
- Native decoder/serializer: 5/5.
- P4.4/P4.5 pipeline and robustness: 6/6.

The P4.5 differential test passed 50 generated structural fixtures plus three
official parser/model and three official solver-backed end-to-end cases.

A fresh ordinary non-SCIP build also succeeded. The default
`CGSHOP_ENABLE_ROOTED_FLOW_SCIP` option remains off.

## 11. Defect findings and changes

P4.5 found no P1B, parser, decoder, serializer or official-verifier mismatch.
It demonstrated that P4.4 needed bounded process behavior and reused-run
protection. P4.5 therefore made two narrow hardening changes:

- Added explicit solver-process and verifier-process timeout options.
- Added explicit rejection of an existing reused run directory.

No P1B coefficients, normalizer tolerance, solver defaults or official
schemas changed.

## 12. Changed files

- `scripts/native_rooted_flow_pipeline.py`: process timeouts and reused-run
  isolation hardening.
- `tests/test_native_pipeline.py`: P4.5 missing-input, timeout, reuse,
  verifier-failure and corrupt-handoff coverage.
- `tests/test_p4_5_differential.py`: official and 50-fixture structural
  differential/end-to-end test.
- `scripts/p4_5_benchmark.py`: bounded benchmark and summary generator.
- `tests/CMakeLists.txt`: P4.5 differential CTest registration.

No P3, P4.1, P4.2, P4.3 or P4.4 source file was changed.

## 13. Known limitations

- The 50-fixture generator is structural-only and does not provide official
  JSON bytes or solver-backed assignments.
- Solver-backed official end-to-end testing used only three tiny fixtures.
- Peak RSS and LP iterations were unavailable on this macOS/SCIP API boundary.
- CPU time and memory speedups were not established.
- No randomized decoded-result matrix beyond the existing P4.3/P4.4 cases was
  added.
- No competition instance, Tier0 or census run was performed.

## 14. Readiness recommendation

**OPT_IN_ONLY**

The native path is mathematically and operationally correct within the broad
P4.5 test scope: 58 model fixtures, 3 official end-to-end fixtures, all native
and official verifications, 29 CTest tests, and robust failure handling.

However, P4.5 found no measured performance advantage. Tiny native process
startup is slower than in-process Python preparation and official verification
dominates end-to-end runtime. Memory and solver LP-iteration advantages are
unmeasured. These limitations do not make the native path unsafe, but they do
not justify a separate default activation review solely on P4.5 evidence.

The path remains suitable for opt-in controlled experimentation and should
remain non-default until P4.5 coverage is followed by broader instance,
memory, solver and performance qualification in a later authorized phase.
