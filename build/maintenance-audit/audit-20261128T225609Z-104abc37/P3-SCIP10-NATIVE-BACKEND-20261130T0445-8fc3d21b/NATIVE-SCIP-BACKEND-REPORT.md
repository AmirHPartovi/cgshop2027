# Native SCIP 10.1.0 Backend Report

## Verdict

**Phase A implemented and tested: PASS_WITH_LIMITATIONS**

The native C++ backend consumes the canonical solver-independent
Rooted-Flow `LinearModel` JSON, constructs the exact variable domains,
bounds, objective coefficients and constant, sparse linear constraints,
audits the original SCIP problem, solves with SCIP 10.1.0, and extracts raw
incumbent values and solve metadata. Native general-integer and
binary-expanded Rooted-Flow fixtures pass normalization, decoding and local
route verification.

**Phase B native C++ Rooted-Flow builder: NOT_STARTED**

The existing Python builder remains the reference path. No native C++
geometry, graph or P1B builder was added.

**Production readiness: NOT_ESTABLISHED**

This is a correct tiny-model/reference-bridge integration, not yet a
competition-ready native input-to-solution pipeline.

## Repository state

- Repository: `/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling`
- Branch: `work/p2-r2-scaling`
- HEAD: `5385d94e285148b9dd28543946703342f5c55fda` (historical ID; see the
  repository-state log for the exact live 40-character SHA)
- Existing P2-R2/R3/P2-R4/P3-Q2 work remained uncommitted and was preserved.
- No commit or push was performed.
- No official CG:SHOP instance was executed.
- No full benchmark suite or memory-intensive experiment was executed.

## Implemented

New source files:

- `src/solvers/scip/Json.h`
- `src/solvers/scip/Json.cpp`
- `src/solvers/scip/LinearModel.h`
- `src/solvers/scip/LinearModel.cpp`
- `src/solvers/scip/ScipBackend.h`
- `src/solvers/scip/ScipBackend.cpp`
- `src/solvers/scip/scip_ir_solver.cpp`
- `tools/rooted_flow/export_ir_json.py`
- `tools/rooted_flow/validate_scip_result.py`
- `tests/test_scip_backend.cpp`

Modified build/test files:

- `CMakeLists.txt`
- `tests/CMakeLists.txt`

The backend provides:

- deterministic JSON parsing with duplicate-key and malformed-input rejection;
- exact signed 64-bit integer parsing for coefficients, bounds and RHS values;
- binary/general-integer/continuous variable-domain construction;
- objective sense and objective constant support;
- sparse linear constraints;
- original-problem structural audit of every variable and constraint;
- missing, extra and duplicate variable/constraint detection;
- variable domain, bound and objective-coefficient audit;
- constraint RHS/LHS and every sparse coefficient audit;
- SCIP status, incumbent, primal/dual objectives, gaps, node count and time;
- thread, time-limit and node-limit configuration;
- raw incumbent extraction without premature rounding;
- deterministic FNV-64 model fingerprint;
- independently linked official-SDK library-path reporting.

The legacy `src/algorithms/IlpAlgorithm.cpp` was not modified or reused.
The P1B Python IR/builder/formulation was not changed.

## SDK and linkage

The official SDK is:

`/Users/amirpartovi/opt/scip-10.1.0/scipoptsuite-10.1.0-macos13-arm64`

Verified native linkage reports:

- architecture: Mach-O 64-bit executable arm64;
- library:
  `/Users/amirpartovi/opt/scip-10.1.0/scipoptsuite-10.1.0-macos13-arm64/lib/libscip.10.1.0.dylib`;
- executable dynamic loads: SDK `libscip`, `libgmp.10`, `libgmpxx.4`,
  `libmpfr.6`, and `libtbb.12.19`;
- build RPATH:
  `/Users/amirpartovi/opt/scip-10.1.0/scipoptsuite-10.1.0-macos13-arm64/lib`;
- no Homebrew SCIP linkage was introduced.

SCIP 10.1.0 reported primal feasibility tolerance `1e-06` in the native
smoke test. This value is read from `numerics/feastol`; the backend does not
assume or change it.

## Validation

Native LP/MIP smoke test:

- LP optimum: `8.0`;
- MIP optimum: `8.0`;
- objective constant: `5`;
- infeasible model: proven infeasible and no incumbent;
- malformed JSON: rejected;
- structural audit: passed for correct models and rejected unknown
  coefficients.

Rooted-Flow reference bridge:

- general-integer tiny fixture: SCIP solved to proven optimality, raw
  incumbent passed P2-R4 normalization, decoding, and local verification;
- binary-expanded tiny fixture: SCIP solved to proven optimality, raw
  incumbent passed P2-R4 normalization, decoding, and local verification;
- both synthetic fixtures returned local verification status `VALID`.

Existing tests:

- rooted-flow suite: `33/33`;
- official verifier bridge: `9/9`;
- focused isolated CTest (SCIP smoke plus rooted-flow suites): `3/3`.

The normal non-SCIP build configured and built successfully in a temporary
build directory.

## Limitations and blockers

1. Phase A has no native C++ P1B graph/builder. Python remains necessary to
   construct the tested IR from a problem instance.
2. Official verification was not run on the native extracted assignments
   because the tiny synthetic fixtures have no official canonical instance;
   the existing official canonical-fixture bridge remains unchanged.
3. No official instance was solved and no large benchmark was run.
4. No custom heuristics, cuts or branching rules were added.
5. The Phase A `audit()` method is a reference-IR structural audit; the actual
   SCIP-variable/constraint audit is performed immediately before solve.
6. The CLI output is deterministic JSON for extraction, but a production
   native solution decoder/output pipeline is not yet complete.
7. Competition readiness requires Phase B structural parity against Python,
   complete native input/route/output verification, and authorized bounded
   performance qualification.
