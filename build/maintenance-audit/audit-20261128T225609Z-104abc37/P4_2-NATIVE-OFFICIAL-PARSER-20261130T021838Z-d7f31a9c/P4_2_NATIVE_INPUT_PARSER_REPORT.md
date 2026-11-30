# P4.2 Native Official Input Parser Report

## Result

**Implemented and focused-regression tested.** The opt-in `scip_p1b_solver
--official-input FILE` path now parses the official CG:SHOP input schema in
native C++, retains original-byte provenance, validates and rasterizes its
geometry, and passes the resulting canonical cell sets to the existing native
P1B builder. The parser and builder export path do not invoke Python.

This is not a complete official input-to-solution pipeline. The existing
SCIP execution semantics remain opt-in, and this phase did not run SCIP,
serialize an official solution, or invoke the official verifier on native
solver output. Those remain outside P4.2.

## Repository state and preservation

- Worktree: `/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling`
- Branch: `work/p2-r2-scaling`
- HEAD: `5385d94e285148b9dd28543946703342f5c55fda`
- The worktree was already dirty with pre-existing P2/P3 code and evidence;
  that content was preserved. The original
  `cgshop2027` main checkout remained clean at the same HEAD; the separate
  dirty integration worktree (`amirhosseinpartovi06-blip-prompt-7-integration`,
  `/Users/amirpartovi/.copilot/repos/copilot-worktrees/cgshop2027/amirhosseinpartovi06-blip-legendary-fishstick`)
  was inspected read-only and not edited.
- No branch switch, commit, push, reset, stash, clean, rebase, remote/ref
  mutation, or deletion was performed.
- The P4.1 directory was treated as read-only. Its seven listed artifacts
  passed `shasum -a 256 -c SHA256SUMS.txt`; the captured result is in
  `logs/p4-1-integrity.txt`.
- The existing P2-R2/R3, P2-R4/P3-Q2, P3 native-builder, P3 SCIP backend, and
  P4.1 evidence directories were not modified. This report and its logs are in
  a new uniquely named P4.2 directory.
- The recorded repository and build configuration state is in
  `logs/repository-state.txt`, with a final preservation snapshot in
  `logs/final-state.txt`; build environment details are in
  `logs/environment.txt`.

## P4.1 evidence and current-source reconciliation

Read the complete P4.1 evidence set before implementation:

- `P4_1_OFFICIAL_IO_AUDIT.md`
- `input_contract.json`
- `output_contract.json`
- `source_inventory.json`
- `integration_matrix.csv`
- `test_coverage.csv`
- `commands_and_results.txt`
- `SHA256SUMS.txt`

The audit pins `cgshop2027-pyutils==0.2.0`, upstream commit
`80ce533adc3a09cd90e3bf74666f26a85a8bc367`. The archived authoritative
schema is
`build/maintenance-audit/audit-20261128T225609Z-104abc37/A5-03-P1A-Official-Semantics-20261129T062700Z-a34492dd/official-snapshots/pyutils27/80ce533adc3a09cd90e3bf74666f26a85a8bc367/src/cgshop2027_pyutils/schemas/instance.py`;
the official rasterizer is in the matching snapshot's `grid.py`.
The current Python bridge remains `tools/rooted_flow/pyutils_adapter.py` and
the current model input remains `tools/rooted_flow/graph.py`.

The implementation was checked against these sources and the checked-in
fixtures. The audit's key behaviors are preserved: defaulted
`content_type`, empty `instance_uid` accepted by the official schema, ignored
unknown keys, last-value-wins duplicate JSON keys, Pydantic integer
coercions, orientation/topology constraints, and center-on-or-inside-cutter
validation. No field for robot IDs, paths, or references exists in this
schema, so no such identifier/reference rules were added. The existing
ordinary C++ `InstanceReader` was not reused: it requires explicit
`content_type`, uses narrower application geometry types, and does not retain
source bytes.

The pinned-reader probe specifically confirmed underscore handling for
integer strings: `"1_0"` and `"1_0.0"` are accepted, while `"1.0_0"`,
`"1e0"`, and `"1."` are rejected. The native parser and tests follow those
observed cases; see `logs/pydantic-coercion-probe.txt`.

## Implemented input contract and native mapping

| Official field | Native representation and handling |
|---|---|
| `content_type` | `std::string`; defaults to `CGSHOP2027_Instance` when omitted; rejects other values. |
| `instance_uid` | `std::string`; required and preserved exactly, including the empty string accepted by the pinned schema. |
| `region_to_cover.outer_boundary` | `OfficialRing`, preserving vertex order and exact integer coordinates. |
| `region_to_cover.inner_boundaries` | Ordered `std::vector<OfficialRing>`; empty list accepted. |
| `cutter` | `OfficialRing`, preserving order, orientation, and exact integer coordinates. |
| `cutter_center` | `OfficialPoint`; exactly two coordinates, validated on or inside the cutter. |
| `number_of_cutters` | GMP `mpz_class` while parsing; required to be positive, then range-checked before conversion to the existing P1B `int`. |
| Unknown properties | Ignored, matching the pinned Pydantic models' default extra-field behavior. |

`OfficialInput.h/.cpp` define the typed parse boundary. Integer JSON tokens
remain exact GMP integers; integral float/string/bool coercions follow the
observed official Pydantic behavior. Non-finite or fractional values are
rejected. Before conversion to the established P1B types, raster coordinates,
center-relative cutter offsets, robot count, center-domain dimensions, and
derived bounds are checked against the native `int`/`int64_t`/`size_t`
limits. Unrepresentable inputs produce a canonicalization error rather than
silent narrowing.

The parser validates parallel coordinate-array lengths, minimum ring size,
duplicate points, orthogonal closing edges, simple rings, required
orientations, region/hole containment and non-overlap, cutter orientation,
and cutter-center location. Geometry is checked with exact GMP arithmetic;
the Python package is not called by native execution.

## Canonical construction, ordering, and provenance

The native rasterizer sweeps integer rows using active vertical-edge
crossings, producing the same cell-set meaning as
`rasterize(region_to_cover)` and `rasterize_ring(cutter)`. The cutter cells
are translated by `-cutter_center`, matching the official Python preparation
path. Target and offset sets are passed into the existing `P1bInstance` and
`build_p1b_graph`; graph generation is not duplicated in the parser.

Ring point order and hole-array order are retained in `OfficialInput`.
Canonical diagnostic point sets use deterministic `(y, x)` order. Repeated
parsing emits byte-identical snapshots for identical bytes.

The reader captures the original file bytes before parsing, retains them
under RAII ownership in `OfficialInput::original_bytes`, retains the source
name, and calculates SHA-256 over those exact bytes via the existing
`sha256_hex` implementation. The digest propagates to `P1bInstance` and the
existing model source-digest field. No canonical-instance digest was
invented. The model fingerprint remains the existing canonical LinearModel
fingerprint and is distinct from the raw-input digest. Snapshots and public
result JSON do not expose the original bytes or local source path.

Because the official schema accepts an empty UID but the existing rooted-flow
model contract rejects one, empty-identity acceptance is explicitly scoped
through `allow_empty_identity` / `allow_empty_instance_identity`. The
official parser opts in; the default Python and native synthetic/legacy paths
remain strict. Tests cover both behaviors.

## JSON, diagnostics, and CLI

`Json.cpp/.h` add Unicode escape decoding and an explicit
`parse_json_allow_duplicate_keys` entry point for official input; duplicate
object keys follow the reference's last-value-wins behavior. Existing strict
JSON parsing remains the default for LinearModel callers.

Errors distinguish file access, empty input, malformed JSON, schema, numeric,
geometry, and canonicalization failures, include a bounded source basename
and field/context detail, and return deterministic nonzero CLI status.
The existing internal solve-result JSON now uses the repository's JSON
escaping helper for the official UID; this is not an official solution
serializer.

The opt-in CLI modes are:

- `--official-input FILE --export-instance-only`: typed canonical diagnostic
  snapshot, without P1B model construction.
- `--official-input FILE --export-only`: build the existing native P1B
  General-Integer model, run the existing structural audit, and emit internal
  LinearModel JSON.
- `--official-input FILE` without export flags: preserves the existing CLI's
  native SCIP execution behavior. This solver-execution branch was not run.

The pre-existing point-set P1B mode and LinearModel JSON CLI remain distinct;
official input is never inferred from an existing input mode. No official
solution serializer or verifier was added.

## Differential tests and model parity

`tests/test_official_input_native.py` is registered in normal optional-SCIP
CMake/CTest configuration. Differential cases begin with the same original
official input bytes in Python and C++. Coverage includes:

- All three checked-in tiny official instances (`tiny-single`,
  `tiny-square`, `tiny-hole-multicutter`), comparing every parsed schema field,
  rasterized target and cutter-offset cell, and raw-byte digest.
- An irregular region with a hole and an irregular cutter, compared with the
  pinned Python rasterizers.
- Defaults, ignored unknown fields, Unicode, duplicate keys, numeric
  coercions (including the pinned reader's accepted underscore-separated
  integer string), stable repeated snapshots, and empty UID.
- Existing invalid official fixtures and synthetic malformed, missing,
  wrong-type, mismatched-dimension, fractional, non-finite, out-of-range,
  invalid-geometry, invalid-center, invalid-count, and inaccessible-file cases.
- Field-specific diagnostics and bounded error output.
- Python/native native-P1B model parity over variable and constraint IDs,
  families, domains, bounds, complete coefficient maps, senses, RHS values,
  objective sense/coefficients/constant, and canonical fingerprint.
- Empty official UID accepted through the explicit official path while the
  legacy Python and native synthetic paths reject it.

The existing five-case P3 native model parity test remains intact and passed.
The native model parity fixture exports only and does not invoke SCIP.

## Validation and safety

The captured current results are in `logs/` and summarized below:

- SCIP-enabled native target `scip_p1b_solver`: build succeeded.
- Ordinary non-SCIP build: succeeded.
- Seven safe CTest regressions passed: `geometry`,
  `execution_control`, `official_pyutils_compat`, `rooted_flow`,
  `rooted_flow_official_verifier`, `rooted_flow_native_p1b_parity`, and
  `rooted_flow_native_official_input`.
- The parser-specific test and existing P3 parity test both passed.
- P4.1 artifact integrity verification passed for all seven audited files.

No KONT, Gurobi, SCIP solve, `scip_backend_smoke`, other solver execution,
official Tier 0/1/2 instance model, census, or performance benchmark was run.
The successful native link emitted macOS deployment-target warnings because
the installed SCIP/TBB dylibs target macOS 27 while this build targets
macOS 26.2; the build completed successfully.

## Limitations

- The orthogonal-ring self-intersection check is pairwise in the number of
  ring edges. No parser performance claim or benchmark is made.
- Rasterization materializes the cell sets required by the existing P1B
  builder, so resource use is proportional to the rasterized geometry.
- Native coordinate/robot-count domains are narrower than Python's
  unbounded integers; values outside the existing P1B representation are
  explicitly rejected.
- Native official solution serialization, native decoding, official
  verification of native output, and default competition-path integration
  are not part of P4.2.
