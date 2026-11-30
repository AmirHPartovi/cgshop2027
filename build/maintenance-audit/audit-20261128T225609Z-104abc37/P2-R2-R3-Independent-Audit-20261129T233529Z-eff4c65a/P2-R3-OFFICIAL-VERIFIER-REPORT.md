# P2-R3 Official Verifier Integration

## Verdict: PASS

The rooted-flow adapter now invokes the pinned official CG:SHOP checker on the actual official instance parsed from the original serialized source file. On the canonical tiny-square fixture, the checker accepts a decoded route that also passes the independent local verifier. Negative controls prove official coverage errors and official solution-schema route errors are not reported as verified. This is verifier integration only, not solver qualification.

## Official API inspected

The package was absent from the shell's system Python and no project `.venv` existed. To inspect and test the required installed implementation without modifying the repository or global Python, the pinned `requirements-cgshop.txt` dependency was installed in a new temporary Python 3.13 environment at `/tmp/cgshop2027-p2r3-venv-eff4c65a`.

Observed package identity:

- Distribution metadata: `cgshop2027-pyutils` **0.2.0**.
- Module `cgshop2027_pyutils.__version__`: **0.1.0**.
- This discrepancy is recorded as-is; the installed package was not modified.

Actual inspected interfaces:

- `read_instance(file: IO[str] | IO[bytes]) -> CGSHOP2027Instance`. Its public file decorator additionally accepts a string or `Path`; implementation reads and calls `CGSHOP2027Instance.model_validate_json`.
- `read_solution(file: IO[str] | IO[bytes]) -> CGSHOP2027Solution`, with the same path decorator and Pydantic JSON validation behavior.
- `check_for_errors(instance: CGSHOP2027Instance, solution: CGSHOP2027Solution) -> list[str]`. It returns an empty list for accepted feasibility and strings describing rejection. The implementation delegates to `SolutionValidator(instance).check_for_errors(solution)`.
- `CGSHOP2027Solution.max_tour_length` is the maximum `CutterTour.length`, with zero for no tours. It is the official objective (`objective` aliases it).
- `CutterTour` is constructed with integer `x` and `y` lists. It is implicitly closed, validates coordinate-list lengths and orthogonal nonzero edges, and computes length including the closing edge.
- `SolutionValidator` checks instance UID, required tour count, and swept-cell coverage. Objective comparison is therefore performed explicitly by the adapter rather than attributed to `check_for_errors`.

Full inspected signatures and source excerpts are preserved in:

- `metadata/official-pyutils-interface.txt`
- `metadata/official-instance-checker-source.txt`

## Canonical source and provenance

The bridge requires an explicit canonical source path. It reads the bytes once, computes SHA-256, and passes those exact bytes through the official `read_instance` reader via `BytesIO`. The resulting official instance object is passed unchanged to `check_for_errors`; the bridge never constructs a polygon instance from `RootedFlowInstance`, graph data, or model coverage.

The bridge then verifies that:

- canonical UID equals both the rooted-flow instance identity and decoded result identity;
- the canonical file SHA-256 equals both rooted-flow and decoded source hashes;
- robot count, official-rasterized target cells, and center-relative cutter offsets match the rooted-flow data.

Any absent source, parse failure, unsupported package version, or provenance mismatch returns `INDETERMINATE`, never `VERIFIED`. Solution-schema failures and checker-reported invalidity return `REJECTED`. A disagreement between `CGSHOP2027Solution.max_tour_length`, the decoded objective, or independently recomputed local objective returns `OBJECTIVE_MISMATCH`. `VERIFIED` requires all source/provenance checks, an empty official checker result, matching objective values, and a valid independent local verification. Diagnostics are bounded; successful verification explicitly makes no optimality claim.

Canonical fixture used:

- Original tracked source: `tests/fixtures/instances/tiny-square.instance.json`.
- Official UID: `tiny-square`.
- Content type: `CGSHOP2027_Instance`.
- Source SHA-256: `f929eeea170d6b7200d6d71c389e4681d951611c2734348893197033beb03163`.
- Officially rasterized target cells: `(0,0), (0,1), (1,0), (1,1)`.
- Center-relative cutter offsets: `(0,0)`.
- Rooted-flow identity and source hash exactly match the canonical source.

The fixture is an existing original serialized instance, not generated from the rooted-flow IR; it was not modified. Complete provenance is recorded in `metadata/canonical-fixture.json`.

## Acceptance and negative-control tests

`tests/test_rooted_flow_official.py` adds seven focused, unmocked package integration tests:

1. A decoded 4-edge tour is `VERIFIED`; local verification also returns `VALID`, objectives agree at 4, and the serialized official solution is read back through `read_solution`.
2. A translated route leaves canonical cells uncovered; the actual official checker reports “not covered” and the adapter returns `REJECTED`.
3. A diagonal route is rejected by the official `CutterTour` schema.
4. Missing canonical source information returns `INDETERMINATE`.
5. Root UID, root source SHA, and decoded source SHA mismatches each prevent verification.
6. Missing source file and mismatch between canonical rasterization and rooted-flow geometry return `INDETERMINATE`.
7. An otherwise accepted route with a mismatched decoded objective returns `OBJECTIVE_MISMATCH` (official objective 4, local route objective 4, decoded claimed objective 5).

No principal acceptance test mocks `check_for_errors`; it is imported and run from the installed official package.

## Validation and exact results

- `PYTHONDONTWRITEBYTECODE=1 /tmp/cgshop2027-p2r3-venv-eff4c65a/bin/python tests/test_rooted_flow.py -v` — exit 0, **21 tests passed**.
- `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=<repository> /tmp/cgshop2027-p2r3-venv-eff4c65a/bin/python tests/test_rooted_flow_official.py -v` — exit 0, **7 tests passed**.
- Fresh CMake configure using the same venv's interpreter — exit 0.
- `ctest --test-dir /tmp/cgshop2027-p2-r3-ctest-I223n9 -N -R '^(rooted_flow|rooted_flow_official_verifier)$'` — exit 0, **2 tests registered**.
- `ctest --test-dir /tmp/cgshop2027-p2-r3-ctest-I223n9 -R '^(rooted_flow|rooted_flow_official_verifier)$' --output-on-failure` — exit 0, **2/2 targets passed**.
- `git diff --check` — exit 0.

Logs are in `logs/`; the CMake build directory is outside the repository. No existing validation suite, historical build output, full census, official Tier 0 model, or solver was run.

## Changed-files inventory

The source/test changes relative to the pinned baseline are:

- `tools/rooted_flow/graph.py` — P2-R2 immutable adjacency indices and direct coverage candidates.
- `tools/rooted_flow/decoder.py` — P2-R2 deque-based deterministic traversal consumption.
- `tools/rooted_flow/pyutils_adapter.py` — P2-R3 canonical-source verifier bridge and explicit result states.
- `tests/test_rooted_flow.py` — P2-R2 graph, coverage, model-equivalence, and decoder regressions.
- `tests/test_rooted_flow_official.py` — P2-R3 actual official-package acceptance and rejection tests.
- `tests/CMakeLists.txt` — focused rooted-flow and official bridge test registrations.

`metadata/changed-files.tsv` gives the same inventory with milestone labels. The frozen P1B specification, builder mathematics, coefficients, domains, RHS values, objective, and model family definitions are unchanged.

The run-root `SHA256SUMS` covers every report, log, metadata file, changed source/test file, and the original fixture; `SHA256SUMS.sha256` records the manifest digest. The historical P2-R2 artifacts retain their separate original manifest.

## Readiness and boundaries

P2-R3 is verifier-integration ready for the tested canonical fixture and pinned pyutils API. It does **not** establish solver readiness, official Tier 0 readiness, or broad solver-path qualification. The known Tier 0 memory assessment remains `MEMORY_FIT_UNDETERMINED`; the model construction estimates are not Tier 0 measurements. No solver was invoked, no official instance was solved, and no LP/MPS export or optimizer integration was implemented.
