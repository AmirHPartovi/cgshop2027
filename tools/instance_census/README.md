# Instance census tools

This package preprocesses only instance files explicitly named by the caller.
It does not scan the official instance directory for work and does not run a
solver.

## Responsibilities

- `geometry.py` loads instances through the official `cgshop2027_pyutils`
  reader and rasterizer, then derives a compact center-domain summary.
- `model_counts.py` is the canonical A1 model-size counter. Production code
  calls it rather than duplicating variable, row, or nonzero formulas.
- `records.py` owns the closed version-2 instance-record schema and canonical
  JSONL encoding.
- `census.py` validates an explicit selection, checks source integrity, and
  writes a new run directory.
- `reconcile.py` validates completed runs read-only against the source files
  and a fresh A1 calculation.
- `build_report.py` writes deterministic rankings only from a successfully
  reconciled run.

The package uses namespace-package imports already supported by the
repository; it needs no `__init__.py`.

## Geometry semantics

The region and cutter are rasterized once with the official APIs. Cutter cells
are translated by the negative cutter center to form the unique relative
offset set. Bounds are inclusive `(x_min, y_min, x_max, y_max)` tuples.

For region bounds `R` and relative cutter bounds `C0`, the compact center
domain is
`[rx_min-cx_max, rx_max-cx_min] × [ry_min-cy_max, ry_max-cy_min]`.
Its dimensions, vertex count, directed-arc formula, and Manhattan diameter
bound follow from those bounds. Each target has exactly one distinct
candidate center per relative cutter cell, so coverage extrema are derived
directly as `P`; the implementation does not traverse the full target/cutter
Cartesian product or calculate the optional covered-center set.

Geometry derivation consumes each coordinate iterable once and maintains only
its duplicate-detection set, count, and running minimum/maximum bounds. It
does not convert a set into a second frozenset or build full `x` and `y`
lists. Region and cutter summaries are computed sequentially, so the region
duplicate set is released before cutter validation. The official `.cells()`
generator is consumed directly; complete coordinate collections are not
materialized for both rasterized sets.

## A1 model-size integration

The orchestrator calls `count_model_sizes(k, M, P, Nx, Ny)`. Its results are
serialized for both general-integer and binary-expanded multiplicities,
including variable types, each constraint family's row/nonzero counts, and
aggregates. The record distinguishes one-robot incidence from global coverage
nonzeros. Reconciliation recomputes these values with A1 and rejects any
mismatch.

## Version-2 record schema

The canonical per-instance representation is one JSON object per line in
`records.jsonl`, with exact field sets and no unknown fields:

- `schema_version`: integer `2`.
- `file`, `instance_uid`, `robots`: selected basename, official UID, and
  positive robot count.
- `source`: `relative_path`, lowercase SHA-256, and nonnegative `size_bytes`.
- `geometry`: `M`, `P`, inclusive `region_bounds`,
  `cutter_relative_bounds`, and `center_domain_bounds`; `Nx`, `Ny`, `N`,
  `A_formula`, `D`, `U`, and `B`; `I_per_robot` and `I_coverage_total`;
  exact coverage extrema and the number of targets at each extremum.
- `model`: `binary_upper_bound_required`, and `general_integer` and
  `binary_encoded` objects. Each contains `variables` by type,
  `constraints_by_family` with `rows` and `nonzeros`, `total_rows`, and
  `total_nonzeros`.

JSONL serialization is deterministic (sorted object keys, compact separators,
UTF-8, one trailing newline per record). Duplicate JSON keys, blank lines,
duplicate filenames, incorrect types, missing/unknown keys, inconsistent
geometry, and A1 count mismatches are rejected.

The run manifest is `run_manifest.json`. Its artifact hashes cover
`records.jsonl` only; the manifest is not recursively hashed. A generated
Markdown report is a separate artifact and is not included in that map. Run
IDs are random UUID hex strings, so run manifests intentionally differ between
otherwise identical runs; records and ranking content are deterministic for
the same inputs.

The manifest records both the installed distribution version and the module
`__version__`. At the verified project environment, distribution metadata
reports `cgshop2027-pyutils` 0.2.0 while the module reports 0.1.0; this
discrepancy is preserved in the manifest's `version_discrepancy` field, not
repaired or hidden.

## Running a selected census

Use the project-approved interpreter and provide both required paths:

```sh
.venv/bin/python -m tools.instance_census.census \
  --data-dir data/instances \
  --names-file /path/to/explicit-selection.txt \
  --output-dir /path/to/new-run-directory
```

The selection file has one exact basename per line ending in
`.instance.json`. Blank lines, surrounding whitespace, duplicate names,
absolute paths, traversal, missing files, non-files, and symlink escapes are
rejected. Every selected source is hashed before processing and rechecked
after processing and before finalization.

The output directory must not exist and must be outside the selected data
directory. After exclusive directory creation, the run uses a unique
same-directory staging file to flush and fsync an initial `RUNNING` manifest,
then installs that manifest with no-clobber semantics. Processing of the first
instance begins only after the manifest is durably present.

An initialization/write failure is a bootstrap failure, not a processing
failure: no geometry loader or record file is started, staging files owned by
the invocation are cleaned, and a newly created empty directory is removed.
An unexpected or nonempty directory is preserved and reported exactly.

After a valid `RUNNING` manifest exists, a processing failure leaves
`records.jsonl.partial` when available and attempts an atomic replacement of
the manifest with `FAILED`, including the failing context and artifact hashes.
If that replacement fails, the last valid `RUNNING` manifest and available
evidence remain; the result explicitly reports FAILED-manifest persistence
failure and cannot be treated as complete.

On success, staged records are atomically finalized as `records.jsonl`, then
the manifest is atomically updated to `COMPLETE`. An interrupted run remains
`RUNNING`; reconciliation accepts only `COMPLETE`, so it is never mistaken for
a finished run. Existing output paths and manifest targets are never
overwritten.

## Reconciliation and reports

Reconciliation is read-only:

```sh
.venv/bin/python -m tools.instance_census.reconcile \
  /path/to/new-run-directory \
  --data-dir /path/to/the-selected-input-directory
```

It checks the schema, exact selected/record sequence, source containment,
sizes and SHA-256 values, family totals, coverage incidence distinction,
fresh A1 counts, completion state, and the records artifact hash.

Build a report only after reconciliation succeeds, using a new report path:

```sh
.venv/bin/python -m tools.instance_census.build_report \
  /path/to/new-run-directory \
  --data-dir /path/to/the-selected-input-directory \
  --output /path/to/new-report.md
```

Ranking is stable: general-integer results sort by total variables, rows,
nonzeros, global coverage incidences, `N`, UID, then filename; binary-expanded
results sort by binary variables, total variables, rows, nonzeros, global
coverage incidences, `N`, UID, then filename. Missing values are invalid, not
zero. Reports identify their run and schema and do not read historical
Phase-03 rows.

## Tests and preservation

Run the focused tests with bytecode generation disabled:

```sh
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B \
  tests/test_instance_census_model_counts.py
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B \
  -m unittest \
  tests.test_instance_census_geometry \
  tests.test_instance_census_records \
  tests.test_instance_census_pipeline
```

The historical `build/exact-ip/phase03/` programs and outputs remain preserved
as research evidence. They are not imported, run, moved, or overwritten by
this package. This implementation phase uses only synthetic tests and the
checked-in `tiny-single` fixture; the full contest census belongs to a
separately authorized later phase.
