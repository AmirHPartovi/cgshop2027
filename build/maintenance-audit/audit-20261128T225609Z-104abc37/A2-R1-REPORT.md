# A2-R1 canonical instance-census pipeline

**STATUS: PASS.** The maintained preprocessing pipeline, strict schema,
read-only reconciliation, deterministic reporting, and focused tests are
implemented. No production census was run.

## Baseline

| Item | Verified value |
|---|---|
| Branch | `main` |
| HEAD | `99b5a115d8facc3336077cefc05934fe7e24e277` |
| Initial working-tree/index state | No tracked, staged, or unstaged changes; the four pre-existing A2 blocker reports were the only untracked files |
| Pre-existing A2 blocker reports | All four remain byte-identical; their baseline and final SHA-256 values are in `A2-R1-INTEGRITY-MANIFEST.tsv` |
| A1 source SHA-256 | `f408f06796951cfb59195324cdefdb65c53545ae0145f224bdfffb7cc0362da9` |
| A1 test SHA-256 | `4604f2ccee362782b51d87218e5a097a0396360deed03bbecdac4d12c8422c93` |

The A1 source/test hashes match the required pre-edit values. The previous
A2 reports were verified against their recorded pre-edit hashes. All 3,723
files in the A0 build inventory match their recorded SHA-256 values. Tracked
and staged diffs remained empty; the complete current new-file list is recorded
in the integrity manifest. `.gitignore`, dependency declarations, historical
artifacts, and the index were not changed.

## Environment

- Python executable: `.venv/bin/python`
- Python version: `3.13.0`
- Distribution metadata: `cgshop2027-pyutils==0.2.0`
- `cgshop2027_pyutils.__version__`: `0.1.0`
- **Version discrepancy:** distribution metadata says `0.2.0`; module
  `__version__` says `0.1.0`. Both values and the explicit discrepancy string
  are preserved in each run manifest.
- The official `read_instance`, `rasterize`, and `rasterize_ring` APIs import
  successfully. A bounded integration test reads only the checked-in
  `tiny-single` fixture and verifies rasterization, center translation, and
  geometry adaptation.

## Architecture

The implementation adds the requested modules under `tools/instance_census/`:

| Module | Responsibility |
|---|---|
| `geometry.py` | Official reader/rasterizer adapter and pure immutable geometry summary derivation |
| `model_counts.py` | Existing A1 canonical counter, unchanged byte-for-byte |
| `records.py` | Closed schema-v2 records, strict JSONL, hashes, and A1 count validation |
| `census.py` | Explicit selection, source hashing, safe run creation, and CLI |
| `reconcile.py` | Read-only record/source/manifest validation and fresh A1 recomputation |
| `build_report.py` | Deterministic rankings from a successfully reconciled run |
| `README.md` | Responsibilities, semantics, contracts, usage, failure handling, and preservation notes |

The geometry adapter translates the official rasterized cutter cells by the
negative cutter center, validates nonempty unique integer coordinates, and
derives inclusive bounds and the center domain without traversing the
region-by-cutter Cartesian product. Coverage extrema and target counts follow
from the center-domain definition; no covered-center set is computed.

The orchestration calls A1's `count_model_sizes(k, M, P, Nx, Ny)` as the sole
MILP-size implementation. Records keep `I_per_robot=M*P` distinct from
`I_coverage_total=k*M*P`, preserve both integer and binary-expanded results,
and record every constraint family's rows and nonzeros.

Records use one canonical JSONL format at schema version `2`. Validation
rejects missing/unknown fields, malformed types and hashes, duplicate names,
inconsistent geometry, model counts that differ from fresh A1 results, and
aggregate/family inconsistencies.

The census CLI requires `--names-file` and `--output-dir`. It validates the
entire explicit selection and source containment/hashes before creating a new
output directory. A `RUNNING` manifest is written first; records are staged,
flushed, and atomically finalized without replacing an existing target.
Successful runs become `COMPLETE`; ordinary failures become `FAILED` with
partial evidence and a nonzero CLI result. Interrupted runs remain `RUNNING`
and cannot pass reconciliation. Source size and SHA-256 are checked again
after processing.

Reconciliation is read-only and requires exact agreement among selection,
records, source metadata, fresh A1 values, family/aggregate totals, completion
state, and the manifest's `records.jsonl` hash. Report generation invokes
reconciliation before writing, refuses an existing output, and uses stable
ranking keys with filename tie-breaking. Historical Phase-03 rows are never
mixed into this schema or rankings.

The legacy programs under `build/` remain preserved as historical evidence;
none were copied into the maintained pipeline, run, moved, or overwritten.
The A0/A1 analyses of prior Phase-03 results remain applicable; this
implementation does not validate or repair those historical rows.

## Tests

| Command | Result |
|---|---|
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B tests/test_instance_census_model_counts.py` | Exit 0; 10 A1 independent sparse-row regression tests passed |
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m unittest tests.test_instance_census_geometry tests.test_instance_census_records tests.test_instance_census_pipeline` | Exit 0; 24 new tests passed |
| In-memory `ast.parse`/`compile` of all five maintained modules and three new test modules using `.venv/bin/python -B` | Exit 0; 8 files passed; bytecode generation disabled |

The new tests cover pure geometry and negative coordinates, bounds and
translation, the official synthetic fixture, A1 integration, strict record
round-trips and rejection cases, explicit-selection safety, symlink escape,
non-overwrite behavior, mutation detection, successful and failed runs,
reconciliation tampering, and report refusal. No static analyzer is installed
in the approved virtual environment. Ruff, Black, Flake8, mypy, pyright, and
pyre were unavailable there; no tool was installed. A `pylint` executable
outside the approved environment was not used.

## Integrity and scope

See `A2-R1-INTEGRITY-MANIFEST.tsv` for the SHA-256 baseline/final comparison
of all 3,723 A0-inventoried build files, the A1 files, all four prior A2
blocker reports, protected environment/configuration files, and new A2-R1
deliverables. The manifest does not recursively hash itself.

No full census was run; no official 250-instance set, existing 232 rows, or
18 incomplete inputs were processed. No legacy census program, solver, or
KONT was run. No dependency was installed or changed. There was no commit,
push, branch switch, CMake operation, or modification to historical
`build/exact-ip/phase03/` outputs.

## Remaining issues

No implementation blocker remains for A2-R1. The verified dependency's
distribution/module version discrepancy is documented and recorded. A
production census and A3 remain intentionally outside this task and require
their own authorization.
