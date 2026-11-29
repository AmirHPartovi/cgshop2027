# A2-R1 architecture decisions

## Scope and preservation

This implementation promotes reusable preprocessing responsibilities into
`tools/instance_census/` without copying legacy implementations verbatim.
Historical `build/` sources and results remain evidence. The existing A1
counter is immutable and remains the only model-size implementation.

No `__init__.py` was added: the repository already supports the namespace
package import `tools.instance_census.model_counts`, and the approved
interpreter successfully imported the new modules through that convention.

## Responsibility boundaries

1. `geometry.py` owns official parsing/rasterization and pure geometry
   derivation. It accepts already-rasterized coordinate iterables for its pure
   function, validates unique integer cells, and returns frozen dataclasses.
2. `model_counts.py` remains the canonical A1 layer. Callers pass robot count,
   target/cutter cardinalities, and rectangular grid dimensions; they do not
   reproduce any variable, row, or nonzero formula.
3. `records.py` owns the versioned schema, strict validation, JSONL handling,
   and source hashing utility.
4. `census.py` owns explicit selection and the run lifecycle, but delegates
   all geometry and model counts.
5. `reconcile.py` performs no writes. It checks serialized records, source
   containment and hashes, model/family/aggregate consistency, completion,
   and output artifact hashes.
6. `build_report.py` accepts a reconciled run, computes stable rankings, and
   refuses to overwrite an existing report path.

## Geometry decisions

The official APIs are imported normally from `cgshop2027_pyutils`; there is
no hard-coded site-package path, import-path mutation, fallback parser, or
repeated rasterization. The cutter is translated by `(-center_x, -center_y)`
once, yielding the center-relative set `C0`.

All bounds are inclusive `(x_min, y_min, x_max, y_max)` coordinates. For
region bounds `R` and relative cutter bounds `C0`, the center-domain bounds
are:

```text
Q = [rx_min-cx_max, rx_max-cx_min] × [ry_min-cy_max, ry_max-cy_min]
Nx = qx_max-qx_min+1
Ny = qy_max-qy_min+1
N = Nx*Ny
A_formula = 2*((Nx-1)*Ny + Nx*(Ny-1))
D = (Nx-1)+(Ny-1)
```

Nonempty target and cutter coordinate sets imply positive dimensions. Each
target's `P` cutter offsets produce distinct candidate centers inside `Q`;
therefore `coverage_min=coverage_max=P` and both target-extrema counts equal
`M`. The pipeline avoids enumerating the `R × C0` product and does not
materialize `|R-C0|`, which is not needed for model-size ranking.

## Model count and record decisions

The A1 function is called with redundant expected dimensions/incidences so the
canonical implementation also checks geometry-derived invariants. The record
includes `robots`, bounds, `U`, `B`, `I_per_robot`, and `I_coverage_total` in
addition to the required geometry fields; these make model provenance and
cross-field checks auditable. Both representations persist typed variable
counts, per-family rows/nonzeros, and aggregate totals. Reconciliation
recomputes the entire model payload and rejects even a single differing count.

Schema version `2` is a closed JSONL schema with exact keys and strict JSON
types. JSON object duplicate keys, blank records, malformed hashes, path
escapes, duplicate filenames, missing/extra fields, invalid integer domains,
inconsistent center-domain geometry, and A1 mismatches fail explicitly.
Records are serialized with sorted keys and compact separators.

## Run lifecycle and output safety

Both selection and output paths are mandatory CLI options; data directory is
explicitly configurable and defaults to the repository's `data/instances`
without scanning it. Selection names must be exact safe basenames. Every
source is resolved under the configured data root, required to be a regular
file, hashed and sized before any output directory is created, and checked
again after processing.

The output directory must be new and outside the selected source directory.
The run starts with a `RUNNING` manifest so an interrupted run cannot look
complete. JSONL rows are written to `records.jsonl.partial`, flushed and
fsynced per record, and rechecked against sources. Final records are installed
with a same-filesystem no-clobber hard link and the staging name is removed;
the final manifest is then atomically replaced from its staged file. Existing
output directories and report files are rejected. A failed run records
`FAILED`, the error, record count, and available artifact hashes; reconciliation
accepts only `COMPLETE`.

The manifest includes run ID, schema, ordered selection, relative paths,
source hashes/sizes, Python executable/version, distribution and module
versions, repository HEAD, completion status, record count, and hashes for
`records.jsonl`. It deliberately does not hash itself. The generated Markdown
report is separate and is not included in the run artifact hash map.

The run ID is a random UUID hex string. Thus manifests and report headers
intentionally differ across otherwise identical executions; record content
and ranking order are deterministic for the same selected sources and
configuration.

## Package provenance

The approved `.venv/bin/python` is Python 3.13.0. Installed distribution
metadata reports `cgshop2027-pyutils==0.2.0`, while
`cgshop2027_pyutils.__version__` reports `0.1.0`. Neither dependency nor
environment was changed. The manifest preserves both fields and explicitly
records:

```text
distribution metadata 0.2.0; module __version__ 0.1.0
```

## Legacy-source treatment

| Historical source | Decision |
|---|---|
| `build/exact-ip/phase03/census.py` | Official geometry behavior informed the adapter; count formulas are replaced by A1 calls |
| `build/exact-ip/phase03/census.cpp` | Preserved unchanged; no parallel maintained C++ counter |
| `build/exact-ip/phase03/resume_census.py` | Not promoted; its stale implicit selection and duplicate formulas are avoided |
| `build/exact-ip/phase03/resume/fast_resume.cpp` | Preserved; its streaming idea informed staged per-record writes, not a second implementation |
| `build/exact-ip/phase03/make_outputs.py` | Replaced by a new deterministic report stage that consumes validated records |
| `build/exact-ip/phase03/resume/reconcile.py` | Replaced by strict schema/source/hash/A1 reconciliation |

The legacy artifacts remain unchanged and continue to be useful historical
evidence. The new pipeline does not repair or merge old Phase-03 data.
