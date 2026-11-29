# A2 architecture decisions and blocker

## Intended architecture

The requested design remains the target if the dependency gate can be
resolved:

| Responsibility | Intended module |
|---|---|
| Official reader/rasterizer adapter and pure compact geometry summary | `tools/instance_census/geometry.py` |
| Closed, versioned schema and strict record serialization | `tools/instance_census/records.py` |
| Explicit-selection, new-output-directory orchestration | `tools/instance_census/census.py` |
| Read-only completeness, source hash, and model-count validation | `tools/instance_census/reconcile.py` |
| Deterministic reports over reconciled records | `tools/instance_census/build_report.py` |
| Model-size formulas | Existing A1 `tools/instance_census/model_counts.py` only |

The official adapter must use normal imports from `cgshop2027_pyutils`.
`geometry.py` was not created because the required package cannot be imported
in the designated interpreter. No second parser, alternate count engine, or
hard-coded environment path was introduced.

## Stop decision

The preflight import probe returned `None` from `find_spec` and raised
`ModuleNotFoundError: No module named 'cgshop2027_pyutils'`. A2 explicitly
requires stopping, without installing dependencies or silently switching
interpreters, when this dependency is unavailable. Implementation therefore
stopped before editing any maintained source or test file.

## Preservation decision

All legacy sources under `build/` remain historical evidence. No legacy source,
existing A0/A1 artifact, historical census output, instance, CMake file, or
production C++ source was modified. Only new A2 blocker documentation was
added.
