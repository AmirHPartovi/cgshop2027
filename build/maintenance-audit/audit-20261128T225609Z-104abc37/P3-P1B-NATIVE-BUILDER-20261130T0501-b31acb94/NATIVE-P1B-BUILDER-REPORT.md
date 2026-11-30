# Native C++ P1B General-Integer Builder Report

## 1. Execution summary

**Task status: `PARTIAL`**

Scope completed:

- Audited the live worktree and exact Python P1B reference implementation.
- Measured the existing Python graph/model/JSON/native-SCIP pipeline.
- Implemented native C++ useful-center graph construction, movement arcs,
  coverage, adjacency, and exact P1B General-Integer model construction.
- Integrated the native model with the existing native SCIP backend.
- Added deterministic variable and constraint IDs, validation, and SHA-256
  canonical model fingerprints.
- Added structural Python/C++ parity tests on five fixtures.
- Added native solve-through-normalization/decoding/local-verification checks
  on three small fixtures.
- Repeated controlled three-run baseline/post benchmarks on three fixtures.
- Preserved the ordinary non-SCIP build.

Scope not completed:

- Native official-instance ingestion and native canonical provenance adapter.
- Native C++ official solution serialization and official-verifier integration.
- Native C++ decoder/verifier integration (existing Python bridge remains in
  the validation path).
- Large or official benchmarks.
- Competition default-path qualification.

## 2. Repository safety

- Initial/final branch: `work/p2-r2-scaling`
- Initial/final HEAD:
  `5385d94e285148b9dd28543946703342f5c55fda`
- Pre-existing modified and untracked P2/P3 work was preserved.
- Historical evidence directories were not overwritten or deleted.
- No destructive Git operation, commit, push, or branch switch was performed.

## 3. Architecture

Before the port:

```text
Python RootedFlowInstance
  -> Python UnitGraph
  -> Python build_general_integer
  -> canonical JSON
  -> C++ JSON parser
  -> C++ LinearModel
  -> existing native SCIP backend
  -> JSON raw assignment
  -> Python normalizer
  -> Python decoder
  -> Python local verifier
```

After this phase:

```text
Native P1bInstance
  -> Native C++ P1bGraph
  -> Native C++ build_general_integer_p1b
  -> existing C++ LinearModel
  -> existing native SCIP backend
  -> JSON raw assignment
  -> Python normalizer
  -> Python decoder
  -> Python local verifier
```

New native CLI:

```text
scip_p1b_solver
  --targets x,y;...
  --cutters x,y;...
  --robots N
  --instance-name NAME
  --source-sha256 SHA256
```

`--export-only` exports the canonical native `LinearModel`. Normal solve mode
also reports builder mode, graph/model timings, SCIP metrics, and raw values.
The old `scip_ir_solver` JSON Phase A path remains available.

The remaining Python dependency is construction of the official instance and
the existing normalization/decoder/local-verifier path. Official solution
serialization and native official verification are not implemented.

## 4. Mathematical fidelity

The Python reference entry point is:

`tools/rooted_flow/builder.py::build_general_integer`.

The native implementation ports:

- useful-center rectangle and y-major/x-major lattice vertices;
- four-neighbour unit movement arcs in `(1,0),(-1,0),(0,1),(0,-1)` order;
- direct candidate-center coverage from `p-c`;
- coverage target ordering `(x,y)` and incident ordering `(y,x)`;
- outgoing/incoming adjacency preserving graph arc order;
- `y`, `r`, `s`, `S`, `w`, `x`, `f`, and `L` variable families;
- exact binary/general-integer/continuous domains;
- exact variable lower and upper bounds;
- coverage, root selection, root-to-visited, Euler balance,
  arc activation, endpoint linking, visited support,
  root supply linearization, flow conservation, root supply definition,
  flow capacity, and makespan constraints;
- objective sense `minimize`, coefficient `L=1`, and constant `0`.

No P1B coefficients, bounds, senses, objective, or variable meanings were
changed. The native model uses exact 64-bit integers for model integers.

## 5. Structural parity

Fixtures:

| Fixture | Variables | Constraints | Nonzeros | Result |
|---|---:|---:|---:|---|
| tiny-one | 5 | 10 | 18 | PASS |
| tiny-line-three | 23 | 47 | 118 | PASS |
| tiny-square-two | 38 | 75 | 202 | PASS |
| tiny-square-cross-cutter | 101 | 190 | 557 | PASS |
| tiny-square-two-robots | 75 | 146 | 404 | PASS |

Every fixture compared:

- formulation and specification version;
- instance identity and source SHA-256;
- objective sense, constant and coefficients;
- complete variable ID set and family/domain/lower/upper fields;
- complete constraint ID set and family/sense/RHS/coefficient map;
- canonical Python and native SHA-256 values.

No structural mismatch remains in the designated fixtures.

## 6. Native solve and validation

Native solved line, square and cross-cutter fixtures were accepted by the
existing normalizer, decoded, and passed local route verification:

| Fixture | Objective | Normalizer | Verification |
|---|---:|---|---|
| tiny-line-three | 4 | ACCEPTED | VALID |
| tiny-square-two | 4 | ACCEPTED | VALID |
| tiny-square-cross-cutter | 2 | ACCEPTED | VALID |

The table's square row used the existing synthetic route verifier.

## 7. Test results

| Command / target | Exit | Passed | Failed |
|---|---:|---:|---:|
| `python3 tests/test_rooted_flow.py -v` | 0 | 33 | 0 |
| `python3 tests/test_rooted_flow_official.py -v` | 0 | 9 | 0 |
| CTest `rooted_flow` | 0 | 1 | 0 |
| CTest `rooted_flow_official_verifier` | 0 | 1 | 0 |
| CTest `scip_backend_smoke` | 0 | 1 | 0 |
| CTest `rooted_flow_native_p1b_parity` | 0 | 5 fixtures | 0 mismatches |
| Ordinary non-SCIP CMake build | 0 | compiled | 0 |

All log paths and exact commands are recorded in `logs/`.

## 8. Performance

Controlled settings:

- official SCIP 10.1.0 ARM64 SDK;
- one SCIP thread;
- `randomization/permutevars=false`;
- no time limit;
- one warm-up followed by three measured repetitions;
- monotonic wall clock and process CPU accounting.

Median baseline versus native:

| Fixture | Baseline model prep | Native graph+model | Baseline end-to-end | Native end-to-end |
|---|---:|---:|---:|---:|
| tiny-one | 0.000559 s | 0.000064 s | 0.014857 s | 0.013932 s |
| tiny-line-three | 0.000908 s | 0.000230 s | 0.016653 s | 0.016580 s |
| tiny-square-two | 0.001396 s | 0.000365 s | 0.037588 s | 0.036297 s |

Baseline model prep sums graph construction, Python model build and JSON
serialization. Native model prep sums C++ graph construction and C++ P1B
model construction. Median native end-to-end was slightly lower in all three
fixtures, but process startup and solve overhead dominate, so these tiny
fixtures do not establish a general competitive advantage.

The native post model also records separate:

- SCIP model construction time;
- SCIP solve wall time;
- solution extraction time;

Raw machine-readable measurements are in `raw/baseline.jsonl` and
`raw/post.jsonl`.

Peak RSS measurements were observed, but they are process/session aggregate
values and are not presented as precise P1B memory allocations.

## 9. Remaining limitations

- Official instance parsing remains Python-side.
- Existing normalization/decoder/local-verifier remain Python-side.
- Official verifier bridge is only available for canonical fixtures and was
  not run for newly reconstructed native solutions.
- No native official solution serialization is implemented.
- Only tiny synthetic fixtures were benchmarked.
- The native path has not been tested on medium/large instances or official
  competition instances.
- LP iterations were not exposed in the benchmark record.

## 10. Recommendation

**Native P1B is usable behind an opt-in flag but needs more evidence.**

The exact model, five-fixture structural parity, SHA-256 canonical
fingerprints, native solve, normalization and local verification are
supported by executed evidence. It is not ready to replace the existing
default path until native canonical input, official solution serialization,
official verification, medium-fixture parity, and controlled performance
are completed.
