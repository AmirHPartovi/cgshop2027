# P4.1 Official I/O Contract Audit

**Final status: `PASS` — the source-defined official input, solution, and verifier contracts are established.** The P3 native P1B path is not end-to-end: it accepts already-rasterized coordinate sets and emits solver assignment JSON, not an official solution. Native parser/serializer implementation remains out of scope.

## 1. Executive summary

The authoritative schema and feasibility implementation is the pinned `cgshop2027-pyutils==0.2.0` dependency, upstream source ref `80ce533adc3a09cd90e3bf74666f26a85a8bc367`. The repository pins that release in `requirements-cgshop.txt`; the corresponding source snapshot is preserved under `build/maintenance-audit/audit-20261128T225609Z-104abc37/A5-03-P1A-Official-Semantics-20261129T062700Z-a34492dd/official-snapshots/pyutils27/80ce533adc3a09cd90e3bf74666f26a85a8bc367/`. The installed copy inspected for this audit reported distribution version `0.2.0` and module version `0.1.0`.

The official instance is a JSON object for an orthogonal polygon-with-holes region, a cutter polygon, a cutter center, a positive cutter count, and an instance UID. Rasterization yields target cells and cutter cells relative to the cutter center. The rooted-flow instance retains only UID, the SHA-256 of the original serialized bytes, cutter count, and those cell sets. It does not retain original bytes or polygon rings.

The official solution is `content_type`, `instance_uid`, `tours` of parallel integer `x`/`y` arrays, and optional object-valued `meta`. Tours are implicitly closed; a repeated terminal copy of the start is invalid for a multi-point official tour. The rooted-flow decoder instead returns an explicitly closed point sequence, and the existing bridge removes that repeated terminal point before constructing the official schema object.

The authoritative checker call is `check_for_errors(instance, solution) -> list[str]`; an empty list means feasible. The repository wrapper is `scripts/validate.py INSTANCE SOLUTION`, with exit `0` for no checker errors, `1` for checker errors, and `2` for incorrect argument count. This exact CLI passed on the checked-in `tiny-square` pair using the existing temporary Python environment with pyutils 0.2.0. No competition instance, census, solver, or full test suite was run.

## 2. Repository baseline and preservation

Audit target: `/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling`.

| Property | Observed |
|---|---|
| Branch | `work/p2-r2-scaling` |
| HEAD | `5385d94e285148b9dd28543946703342f5c55fda` |
| Recent history | `5385d94 kont`; `06bd8db data a5`; `2c293ce a4 audit`; `4b02590 audit: Add A3 Pilot audit files and related test scripts`; `1fddbdd audit: add maintenance audit for instance census` |
| Pre-existing tracked changes | `CMakeLists.txt`, `tests/CMakeLists.txt`, `tests/test_rooted_flow.py`, `tools/rooted_flow/__init__.py`, `decoder.py`, `graph.py`, `pyutils_adapter.py` |
| Pre-existing untracked work | P2/P3 evidence directories, native SCIP sources, parity/bridge tests, normalization and interchange tools; preserved unchanged |
| Initial diff stat | 7 tracked files; 922 insertions, 53 deletions |

The initial status, HEAD, log, `git diff --stat`, full `git diff`, untracked-file listing, and worktree listing were inspected. The app's current working directory was the separate clean `cgshop2027` main checkout at the same HEAD; audit source inspection and evidence creation were performed only in the user-designated `cgshop2027-p2-r2-scaling` worktree. No existing source, evidence, worktree registration, ref, or remote was modified. Only this uniquely named P4.1 evidence directory was added.

## 3. Exact official input contract

The schema below is from the pinned `schemas/instance.py` (`PointSequence` lines 19–92, `PolyominoWithHoles` lines 94–143, `CGSHOP2027Instance` lines 145–199) and its Pydantic JSON schema. The wrapper `read_instance(file)` parses JSON and validates it as `CGSHOP2027Instance`; its installed implementation reads the supplied path/file-like object and calls `model_validate_json`.

| Field | Required in JSON | Type and semantics | Validation / transformations |
|---|---:|---|---|
| `content_type` | No | Literal `"CGSHOP2027_Instance"`; schema default is that literal | A probe of the pinned schema accepted omission and supplied the default. The native C++ `InstanceReader` requires this field explicitly (`src/io/InstanceReader.cpp:92–105`). |
| `instance_uid` | Yes | String described as the unique identifier | Official schema source has no nonempty or format constraint; a tiny-fixture probe accepted `""`. The rooted-flow adapter rejects empty IDs (`tools/rooted_flow/graph.py:24–30`); global uniqueness policy is not implemented by the parser. |
| `region_to_cover` | Yes | Object with required `outer_boundary: PointSequence` and `inner_boundaries: list[PointSequence]`; empty hole list is valid | Outer boundary CCW; holes CW; the polygon must be valid. Point sequences use parallel `x`, `y` integer lists, same length, at least four points, no duplicate vertices, orthogonal edges including closure, and simple non-self-intersecting rings. |
| `cutter` | Yes | `PointSequence` with the same coordinate/ring rules | Must be CCW. |
| `cutter_center` | Yes | Tuple/list of exactly two integer coordinates `(x, y)` | Must lie on or inside the cutter (boundary/corner is allowed). The schema normalizes a tested integral JSON float such as `0.0` to integer `0`. |
| `number_of_cutters` | Yes | Positive integer | This is the cutter/robot count. No separate robot IDs or robot records occur in the instance schema. |
| Other keys | No | No additional official fields defined | The pinned BaseModel configuration is empty and its default behavior ignored a tested unknown field. Do not rely on extra fields for provenance. |

All ring vertex ordering is part of the parsed point sequence and controls orientation validation. Coordinates are Python integers without a schema-level magnitude limit. Pydantic's JSON schema declares integer coordinates; runtime probes on the tiny fixture demonstrate integral-float coercion. Any native representation must define safe behavior for values outside its bounded integer types rather than silently narrowing them.

## 4. Original-input provenance

`tests/test_rooted_flow_official.py:36–53` is the clearest existing official-to-rooted-flow conversion example: it reads the fixture bytes, hashes those exact bytes with SHA-256, parses those bytes using `read_instance(io.BytesIO(...))`, rasterizes the region and cutter, translates cutter cells by the negative cutter center, and constructs `RootedFlowInstance`.

`RootedFlowInstance` (`tools/rooted_flow/graph.py:14–47`) stores `instance_identity`, `source_sha256`, `robots`, `target_cells`, and `cutter_offsets`; it does **not** retain source bytes, a source path, polygon ring order, or the official parsed object. `UnitGraph.from_instance` derives the useful-center box, y-major/x-major vertices, directed unit arcs, and per-target candidate centers (`graph.py:95–148`). The graph sorts/sets geometry deterministically; the original point-ring representation is discarded at rasterization.

`official_feasibility_check` (`tools/rooted_flow/pyutils_adapter.py:61–157`) requires the canonical source path, reads its original bytes, hashes them, reparses those same bytes through the official reader, and compares UID, source hash, cutter count, target rasterization, and center-relative cutter rasterization with both the rooted-flow instance and decoded result. It passes the resulting official polygon instance—not a reconstruction from the rooted-flow cell sets—to pyutils. Thus:

* `check_for_errors` itself consumes parsed official objects and does not compare source bytes.
* The existing bridge imposes a stronger provenance contract: it needs the source file available at check time and exact byte-hash agreement with the stored hash.
* The rooted-flow model contains a digest, not recoverable original bytes. Re-serializing parsed JSON cannot be treated as byte-identical.
* A future end-to-end path must retain/use the original input file (or byte buffer plus a compatible bridge) and propagate its UID and SHA-256 unchanged.

## 5. Python input and canonicalization path

Observed rooted-flow conversion:

```text
official input file bytes
  -> cgshop2027_pyutils.io.read_instance
  -> official polygon/ring validation
  -> rasterize(region_to_cover)
  -> rasterize_ring(cutter).translated(-cutter_center.x, -cutter_center.y)
  -> RootedFlowInstance(uid, sha256(original bytes), number_of_cutters,
                        target_cells, cutter_offsets)
  -> UnitGraph.from_instance
  -> build_general_integer
  -> LinearModel
```

The first five arrows are implemented explicitly in the bridge test helper (`tests/test_rooted_flow_official.py:36–53`), and the bridge independently repeats the parse/rasterization for verification (`tools/rooted_flow/pyutils_adapter.py:104–157`). `tools/instance_census/geometry.py:150–177` also uses the official parser/rasterizers, but returns only census geometry and does not build a `RootedFlowInstance`. No production factory currently constructs the rooted-flow instance directly from an official input.

`build_general_integer` consumes the rooted-flow cell sets (`tools/rooted_flow/builder.py:95–313`); the frozen P1B formulation is not changed by this audit. Its graph construction orders target/cutter cells and uses the set representation; `LinearModel.canonical_json()` serializes solver-independent model data (`tools/rooted_flow/ir.py:150–195`). This is model JSON, not canonical official instance JSON.

## 6. Existing native input capabilities

There are two distinct C++ paths:

1. The ordinary application uses `InstanceReader::readInstance` (`src/io/InstanceReader.cpp:77–120`) to parse the same-named top-level fields into `Problem`. It requires `content_type`, accepts coordinate arrays and center, and validates custom C++ polygon/raster semantics through `Problem::validate` (`src/core/Problem.cpp:389–441`). `Point` and cutter count are bounded C++ `int` (`src/core/Point.h:8–16`, `src/core/Problem.h:8–17`). It does not record original bytes or a source SHA-256. It is not the P3 `scip_p1b_solver` input path.
2. The optional P3 P1B CLI (`src/solvers/scip/scip_p1b_solver.cpp:16–78,81–120`) accepts `--targets x,y;...`, `--cutters x,y;...`, `--robots`, `--instance-name`, and `--source-sha256`. It creates sets of already-rasterized points, rejects duplicate points, defaults identity to `native-p1b` and SHA to 64 zeroes, then calls the native graph and P1B builder. It does not read an official instance file, cutter polygon, cutter center, or region polygon.

`P1bInstance` uses signed 64-bit point coordinates but `int` robots (`src/solvers/scip/RootedFlowBuilder.h:12–34`). Existing `Problem::regionCells()` and `cutterCells()` are plausible reuse points (`src/core/Problem.h:8–18`, `src/core/Problem.cpp:381–388`); cutter raster cells still need translation by the declared center before populating `P1bInstance`. Their parity with pyutils across all valid orthogonal inputs has not been established by the current tests.

## 7. Exact official solution-output contract

The pinned `schemas/solution.py` defines `CutterTour` (lines 17–130) and `CGSHOP2027Solution` (lines 132 onward). Its declared JSON schema requires `instance_uid` and `tours`; `content_type` defaults to `"CGSHOP2027_Solution"` and `meta` defaults to `{}`. Repository fixtures include both defaulted fields (`tests/fixtures/solutions/tiny-square.solution.json`).

| Field | Required in JSON | Contract |
|---|---:|---|
| `content_type` | No (defaulted) | Literal `"CGSHOP2027_Solution"`. The repository's C++ writer emits it. |
| `instance_uid` | Yes | String identifying the input instance; official checker compares it exactly with the parsed input UID. |
| `tours` | Yes | Array with exactly `number_of_cutters` entries, enforced by the checker. There is no robot identifier field; array position is the only association/order. |
| `tours[i].x`, `tours[i].y` | Yes | Parallel nonempty integer coordinate arrays of equal length. Each point is the cutter center position. Each tour is implicitly closed from last point to first. Every edge, including the closing edge, must be orthogonal and nonzero; a single-point stationary tour is allowed. |
| `meta` | No (default `{}`) | Arbitrary JSON object, described as optional algorithm metadata; no feasibility semantics. |

`max_tour_length`, `objective`, `total_tour_length`, and robot IDs are not serialized schema fields. They are computed properties. The objective is the maximum of tour lengths, each including the implicit closing edge. `check_for_errors` enforces UID, tour count, and coverage; schema validation enforces tour coordinate/edge shape. Empty checker errors mean feasible.

The tiny square output fixture provides a concrete schema example. The official integration test also constructs `CutterTour` with the decoded sequence minus its repeated closing root and round-trips the schema-generated JSON through `read_solution` (`tests/test_rooted_flow_official.py:94–122`). The P3 decoder's internal `DecodedTour.points` is explicitly closed (`tools/rooted_flow/decoder.py:252–277`); the bridge strips the repeated final point only when length exceeds one (`tools/rooted_flow/pyutils_adapter.py:165–190`). The existing C++ `SolutionWriter` serializes `Solution` tours in implicit-closure form (`src/io/SolutionWriter.cpp:15–69`) but has no adapter from native P1B decoded output.

## 8. Decoder, serializer, and verifier call graph

The verified rooted-flow bridge sequence is:

```text
SCIP raw_values
  -> normalize_assignment (tools/rooted_flow/normalization.py:95–260)
  -> ACCEPTED normalized mapping
  -> decode_assignment (tools/rooted_flow/decoder.py:106–277)
  -> DecodedResult with explicit closed routes
  -> official_feasibility_check
       -> parse original bytes and check provenance
       -> construct official CutterTour / CGSHOP2027Solution
       -> check_for_errors(official_instance, solution)
       -> verify_decoded_result independently and compare objective
```

The existing optional `tools/rooted_flow/validate_scip_result.py:33–87` rebuilds the Python model from command-line point sets, normalizes raw values, decodes, and runs the **local** route verifier. It does not parse an official input file, serialize an official solution file, or call the official verifier.

`tools/rooted_flow/verifier.py:20–74` is an independent local checker. Its `verify_official_pyutils` at lines 77–112 is explicitly unable to complete checking because it has no official instance object; it returns `INDETERMINATE`. The functional pinned bridge is `tools/rooted_flow/pyutils_adapter.py:61–276`, not the local checker.

The general C++ application's `SolutionWriter::write` is a functioning JSON writer for its `Solution`/`Problem` types, validates before writing, and includes metadata (`src/io/SolutionWriter.cpp:15–69`). Its JSON shape is compatible in intent, but its route validity rules and input provenance are not a substitute for testing native P1B output through pyutils. The writer is not currently connected to the native SCIP CLI.

## 9. Official verifier contract

Authoritative API: `cgshop2027_pyutils.verify.check_for_errors(instance, solution) -> list[str]`; pinned `verify.py` defines `SolutionValidator` at lines 24–144 and this public wrapper at lines 146 onward. It rasterizes the parsed region/cutter, checks exact UID and cutter-tour count, then computes uncovered cells. Empty list is success; nonempty list contains validation messages.

Repository CLI:

```sh
python scripts/validate.py INSTANCE SOLUTION
```

`scripts/validate.py:1–21` calls `read_instance(INSTANCE)`, `read_solution(SOLUTION)`, then `check_for_errors`; it prints checker errors to stderr and exits `0` on success, `1` on checker errors, and `2` for wrong argument count. Parsing/import exceptions are not converted to structured JSON; they propagate as Python errors/nonzero process exit. The CLI does not modify inputs.

Audit invocation on the checked-in tiny fixture:

```sh
/private/tmp/cgshop2027-p2r3-venv-eff4c65a/bin/python \
  "$HOME/Desktop/Codes/cgshop2027-p2-r2-scaling/scripts/validate.py" \
  "$HOME/Desktop/Codes/cgshop2027-p2-r2-scaling/tests/fixtures/instances/tiny-square.instance.json" \
  "$HOME/Desktop/Codes/cgshop2027-p2-r2-scaling/tests/fixtures/solutions/tiny-square.solution.json"
```

Observed exit: `0`, no stderr messages. The environment's default `python3` did not have `cgshop2027_pyutils` importable; the existing temporary pyutils 0.2.0 environment did. No install was performed. No official competition instance was used. The checker accepts parsed objects, not a byte stream or filename; the repository bridge separately requires original bytes for provenance checks.

## 10. Current P3 native pipeline

`CGSHOP_ENABLE_ROOTED_FLOW_SCIP` is opt-in and defaults `OFF` (`CMakeLists.txt:4–5`). Enabling it requires `SCIP_ROOT`, SCIP 10.1.0 headers/libraries and its GMP/GMPXX/MPFR/TBB libraries (`CMakeLists.txt:77–133`). The P3 report records the local ARM64 SCIP SDK. Native code comprises `RootedFlowBuilder`, `LinearModel`, the JSON parser, `ScipBackend`, `scip_ir_solver`, and `scip_p1b_solver`.

Native P1B flow:

```text
CLI point-set arguments (scip_p1b_solver.cpp:57–78,81–120)
  -> P1bInstance / P1bGraph (RootedFlowBuilder.cpp:106–221)
  -> build_general_integer_p1b (RootedFlowBuilder.cpp:223–484)
  -> LinearModel
  -> ScipBackend::solve (ScipBackend.cpp:104–483)
  -> stdout JSON with status, metrics and raw_values by variable ID
```

The backend records an incumbent's `SCIPgetSolVal` for every `LinearModel` variable (`src/solvers/scip/ScipBackend.cpp:420–445`), sufficient in shape for the existing Python normalizer after the exact same model is reconstructed. It does not return normalized values, tours, or official solution JSON. `scip_p1b_solver` has no input/output file option: `--export-only` writes canonical model JSON to stdout; normal mode writes solve-result JSON to stdout. Usage failure returns `64`; caught exceptions and solver errors return `2`; non-error solver statuses are reported in JSON and return `0` (`scip_p1b_solver.cpp:81–225`). The CLI does not write temporary files.

`scip_ir_solver` instead reads a pre-built LinearModel JSON file and prints SCIP result JSON (`src/solvers/scip/scip_ir_solver.cpp:8–87`). Native model JSON contains formulation, identity, source SHA, specification version, variables, constraints and objective. Native `LinearModel` omits Python IR variable/constraint indices and metadata (`tools/rooted_flow/ir.py:150–188`; `src/solvers/scip/LinearModel.h:14–47`). P3 parity compares the mathematical core and a custom canonical subset (`tests/test_p1b_native_parity.py:37–190`); the model fingerprint is a digest of canonical model JSON, not a source-instance digest (`LinearModel.cpp:371–434`). Do not conflate this fingerprint with original byte provenance.

The backend uses one thread by default and disables SCIP variable permutation (`ScipBackend.cpp:104–140`); this supports repeatable model construction but does not establish a general deterministic-solve guarantee. P3 tests show structural parity over five synthetic inputs and locally verified solve outcomes on three tiny synthetic inputs, not official-format ingestion or official validation of native-produced routes.

## 11. Existing test and fixture coverage

Normal CTest registration includes `rooted_flow`, `rooted_flow_official_verifier`, `official_pyutils_compat`, and (when SCIP is enabled) `scip_backend_smoke` and `rooted_flow_native_p1b_parity` (`tests/CMakeLists.txt:41–56,106–109,138–150`).

| Test(s) | Fixture(s) | Contract evidenced | Important gaps |
|---|---|---|---|
| `test_rooted_flow.py::test_direct_coverage_matches_exhaustive_oracle`, adjacency and decoder cases | Synthetic cell sets | Graph construction, deterministic adjacency/coverage, assignment and Euler decoding | No official JSON parser, source file, official schema or official output file |
| `test_rooted_flow_official.py` (9 tests) | `tiny-square.instance.json` plus synthetic decoded routes | Official parse/rasterization bridge, original-byte hash/UID/geometry checks, official schema construction, checker accept/reject, local/official objective agreement | Only one official fixture; no serialized native P1B route file |
| `test_pyutils_compat.py::test_official_parse_validate_schema_archive_and_plot_apis` | Tiny square instance/solution | Official `read_instance`, `read_solution`, schema dump/parse, checker, archive and plotting APIs | No native parser or native writer comparison |
| `test_p1b_native_parity.py::test_python_and_native_general_integer_models_match` | Five synthetic targets/cutters/robot combinations | Native/Python P1B mathematical model parity and canonical model fingerprints | Inputs are coordinate arguments, zero source hash; no official JSON, parser or output contract |
| `test_io.cpp` | `tiny-single`, `tiny-square`, `tiny-hole-multicutter`, malformed and invalid fixtures | C++ `InstanceReader`, `SolutionReader`, writer round-trip, UID/count/coverage/geometry and malformed cases | C++ output round-trips through its own reader, not official pyutils; no byte-hash provenance |
| `test_instance_census_geometry.py::test_verified_official_reader_and_rasterizer_fixture`, adapter cases | Tiny fixture plus synthetic geometries | Official parser/rasterizer dimensions and center translation | Returns geometry summary, not rooted-flow/native instance; not comprehensive parser differential |
| `test_solver_qualification.py::test_official_schema_and_verifier_synthetic` | In-memory synthetic official objects | Official schema/checker basics | Not official-file parsing or output-file serialization |

Checked-in fixtures cover a stationary single-cell case, simple square, a hole with two cutters, invalid JSON/content type/missing holes/fractional coordinate/self-intersection/overlapping holes, and a non-orthogonal solution (`tests/fixtures/README.md`). Missing explicit contract tests include extra/missing optional defaults against the C++ parser, unknown-field parity, empty UID policy, duplicate JSON keys, large integer range handling, differential geometry across all official fixtures, native official input, P1B assignment-to-official-file serialization, and official checker validation of a native-produced route. These gaps are future-phase test requirements, not reasons to mutate fixtures in P4.1.

## 12. Native integration boundary

| Stage | Status | Evidence / boundary |
|---|---|---|
| A. Official input parsing | **PARTIALLY IMPLEMENTED** | Python pyutils reader is authoritative and used by adapters/tests; general C++ `InstanceReader` parses the shape independently; P3 CLI has no official-file path. Native parser needed for P3 end-to-end. |
| B. Canonical instance construction | **PARTIALLY IMPLEMENTED** | Python test helper and checker bridge demonstrate exact rasterization and center subtraction. No shared production Python factory or native canonical converter exists. Use one canonical contract; compare C++ results against pinned pyutils. |
| C. Native graph/P1B construction | **ALREADY IMPLEMENTED** for already-canonical cell sets | `build_p1b_graph` and `build_general_integer_p1b`; reusable once official polygons become validated target/cutter-offset sets. |
| D. Native SCIP solving | **ALREADY IMPLEMENTED** opt-in | `ScipBackend` loads the existing `LinearModel`, reports solver status, and extracts raw values. No solver reimplementation is needed. |
| E. Assignment normalization | **ALREADY IMPLEMENTED** in Python | `normalize_assignment` is the current guarded contract. Keep it until a native replacement has equivalent differential evidence. |
| F. Decode and official serialization | **PARTIALLY IMPLEMENTED** | Python decoder and schema-construction bridge exist. No rooted-flow solution file writer or native decoder exists. Reuse Python decoder/schema path first; preserve implicit official closure semantics. |
| G. Official verification | **ALREADY IMPLEMENTED** through Python bridge/CLI | `official_feasibility_check` and `scripts/validate.py`; no native official checker exists or is needed. Preserve original input and run the existing checker independently. |

Safest first integration is to keep the original input path/bytes and pinned Python normalization, decoder, and official checker as trusted boundaries. Native parsing and P1B solving should hand off canonical identity/hash/geometry and complete raw assignments; then the existing Python model/normalizer/decoder/serializer path should produce and verify the official solution until a native serializer has independent parity evidence.

## 13. Missing and unresolved components

**Missing for a complete native execution path:** native official-file parsing in `scip_p1b_solver`; an official-to-`P1bInstance` canonicalizer; source-byte hashing/provenance propagation from an actual file; a command/API that feeds native raw values into the existing Python normalizer using the same model; native P1B result-to-official-tour adapter/serializer; output file validation by the official verifier.

**Known compatibility risks, not unknown schema fields:** Python integers have no schema magnitude bound, whereas current native `Point` is `int`, `P1bPoint` is `int64_t`, and robot counts use `int`; C++ reader requires explicit `content_type` while official schema defaults it; pyutils accepts empty UID while rooted-flow rejects it; Python and C++ polygon validity/rasterization are separate implementations. These must be made explicit and differentially tested before enabling native input by default.

**Unresolved policy outside the source-defined schema:** the repository does not establish a corpus-wide UID uniqueness registry/format, and `meta` values are intentionally unconstrained JSON. No further mandatory official field is unresolved; future native code should preserve/ignore metadata according to the official schema rather than inventing additional constraints.

## 14. Phased implementation specification

### P4.2 — Native Official Input Parser

**Prerequisites:** this audit; pinned pyutils 0.2.0 source/API; a chosen native integer-range policy; checked-in tiny valid/invalid fixtures.

**Implementation contract:** add an explicit `--instance PATH` mode to the opt-in native CLI while retaining the synthetic `--targets/--cutters` mode for parity tests. Read original bytes once, SHA-256 those exact bytes, parse the same bytes, validate every official field and polygon rule, and construct the exact canonical tuple `(uid, source_sha256, number_of_cutters, target_cells, center-relative cutter_offsets)`. Reuse existing C++ `InstanceReader`/`Problem` only if differential tests establish pyutils-equivalent rasterization/validity; otherwise add a dedicated converter without changing the existing solver. Reject out-of-range values before conversion. Do not canonical-JSON-reserialize to derive the source hash.

**Tests:** compare parser acceptance/rejection and UID/count/ring data with pyutils on tiny single, square, hole/multicutter, all invalid fixtures, missing/default content type, unknown fields, empty UID, and explicit integer-boundary/overflow synthetic cases. Compare target and cutter cell sets exactly with pyutils, including center translation.

**CLI contract:** `scip_p1b_solver --instance PATH [--export-only] ...` reads the named official file; errors are nonzero and explicit on stderr. Existing synthetic arguments remain compatible. Parsing alone must not invoke SCIP when `--export-only` is selected.

**Acceptance:** byte hash equals SHA-256 of the actual file; UID/robots/cell sets equal pyutils; parser failures are explicit and do not emit success-shaped model output; synthetic P1B parity remains unchanged; no official datasets are needed.

### P4.3 — Native Official Solution Serializer

**Prerequisites:** P4.2 canonical input and a native-decoded sequence of tours with documented closure convention.

**Implementation contract:** serialize `CGSHOP2027_Solution` with matching `instance_uid`, `tours` ordered by cutter/robot index, each as parallel integer `x`/`y` arrays, and `meta: {}` unless the caller deliberately supplies valid metadata. Emit standard decimal integers; no float coordinates, objective field, robot IDs, or repeated final start point. If the decoder supplies explicit closure, remove the final repeated root only for multi-point tours; preserve a one-point stationary tour. Validate the output structurally before replacing the destination file; report file/schema errors explicitly.

**Tests:** compare parsed Python/native JSON object structure and `max_tour_length` on tiny stationary, single-tour, multicutter, revisiting, and nontrivial closure cases; compare exact tour arrays when decoder ordering is intended to match. Verify malformed/nonclosed/empty/diagonal tours fail before output publication.

**Acceptance:** pinned `read_solution` accepts the result, `check_for_errors` returns `[]` for feasible fixtures, objective equals the existing decoded/local result, and failure leaves no success-shaped output.

### P4.4 — End-to-End Native Integration

**Prerequisites:** P4.2 and P4.3; existing `ScipBackend` and status/assignment contract; Python normalization/decoder bridge retained.

**Implementation contract:** explicit flow `original input -> native parser/canonicalizer -> native P1B builder -> existing SCIP backend -> raw assignment JSON -> existing Python normalizer -> existing Python decoder -> official-schema solution file -> local check -> official `scripts/validate.py`/`check_for_errors`. Carry UID and original-byte SHA end-to-end. Keep native solver status distinct from a feasible incumbent; never serialize absent/rejected incumbents. Keep temporary files in a unique, caller-selected or system temporary directory, clean only files created by the invocation, and preserve the original input. Exit nonzero for parser, solver API, missing incumbent, normalization, decoding, serialization, local, or official validation failures; report status and diagnostics.

**Tests:** tiny fixture end-to-end for valid output and deliberate failures at each boundary; verify original SHA survives; verify official checker accepts the serialized file; verify files and exit statuses do not conflate infeasible/no-incumbent with valid solution.

**Acceptance:** an opt-in CLI produces one official-schema output file from a tiny official input and existing SCIP backend, then official validation succeeds; default competition path remains unchanged.

### P4.5 — Differential and Performance Validation

**Prerequisites:** P4.2–P4.4 fully accepted; no official-instance/census run required.

**Fixture matrix:** tiny single/stationary, tiny square, hole/multicutter, invalid field/geometry cases, coordinate range boundaries, and a bounded synthetic set for scaling.

**Comparisons:** pyutils versus native parse status, UID/count, exact raster cells and cutter offsets; Python versus C++ graph dimensions/ordering; model structure/fingerprint; raw assignment normalization state; decoded tour closure/multiplicity/objective; output schema and official checker result. Distinguish structural equality from solver-selected route equality.

**Benchmark method:** controlled warm-up and repeated bounded synthetic construction runs, identical fixtures and machine/build configuration, separate parse, rasterization, graph/model, solver, and serialization timing; no official dataset and no unbounded/full census. Record raw results and artifact hashes.

**Acceptance to enable by default:** all fixture differentials pass; overflow and malformed cases fail safely; official checker accepts all generated feasible outputs; no regressions in existing tests; benchmarks show reproducible improvement without changing P1B semantics; maintainers explicitly approve default-path change. Until then keep native mode opt-in.

## 15. Risk register

| Risk | Evidence | Required mitigation |
|---|---|---|
| Source hash is accidentally computed from reconstructed JSON | Bridge hashes `read_bytes()` and reparses the same bytes (`pyutils_adapter.py:75–105`) | Hash the original file buffer and keep the original path/bytes through verification |
| P3 defaults provenance to a zero digest | `scip_p1b_solver.cpp:91–96` | File-backed mode must set digest from the input; never treat zero default as provenance |
| P1B receives absolute cutter cells instead of center-relative offsets | Official conversion subtracts `cutter_center`; test helper and bridge show exact transform | Differentially compare `rasterize_ring(...).translated(-center)` |
| Integer narrowing or overflow | Official Python coordinates are unbounded; C++ types are bounded | Validate bounds before conversion or provide wider exact arithmetic |
| Official and C++ parsers differ on defaults, geometry, and topology | Official content type has a default; C++ reader requires it; independent validators | Differential acceptance and geometry tests before native default use |
| Explicit closure leaks into official output | Decoder is closed; official tours close implicitly and reject duplicate adjacent closure | Canonicalize exactly once and test singleton behavior |
| Native result is described as official-valid without checker evidence | Current P3 tests use local verifier; no official output path exists | Keep official verification separate and require successful pyutils checker result |
| Solver status is misread as feasible solution | Native CLI returns JSON status; only incumbent flag guarantees values | Gate normalization/decoding/serialization on incumbent and explicit checks |

## 16. Final readiness assessment

**P4.1 audit status: `PASS`.** The pinned official schema, canonical rasterization semantics, source-byte provenance contract, decoded-to-official tour closure conversion, official checker API/CLI, and actual P3/native boundaries are source-backed and demonstrated on tiny fixtures. The remaining P4.2–P4.5 work is implementation and differential validation, not a missing definition of the official I/O contract. The production tree and P1B formulation were not changed.
