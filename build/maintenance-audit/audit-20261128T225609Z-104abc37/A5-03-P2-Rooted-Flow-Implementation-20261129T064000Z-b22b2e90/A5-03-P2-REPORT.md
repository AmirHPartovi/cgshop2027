# A5-03-P2 Rooted-Flow Implementation

## Final classification: PASS_WITH_LIMITATIONS

The solver-independent rooted-flow implementation is complete and tested. Live end-to-end official-instance feasibility remains an integration boundary, so P2 is not declared fully solver-experiment ready.

**P3_SOLVER_EXPERIMENT_READY = NO**

## Repository

- HEAD: `06bd8db7cd1606439c183ad10a9212fd9f1a7a83`
- Branch: `main`
- A4 provenance baseline: `2c293ce87ea9141644c4346e45ec18418fc8336f`
- P1B run: `20261129T063000Z-fee14167`
- P1B status: PASS
- P1B P2 implementation gate: YES

## Implemented production source

- `tools/rooted_flow/ir.py`
- `tools/rooted_flow/graph.py`
- `tools/rooted_flow/builder.py`
- `tools/rooted_flow/decoder.py`
- `tools/rooted_flow/verifier.py`
- `tools/rooted_flow/a1.py`
- `tools/rooted_flow/pyutils_adapter.py`
- `tools/rooted_flow/__init__.py`

Permanent focused tests:

- `tests/test_rooted_flow.py`

No production source or test was placed under `build/`.

## Architecture

The implementation separates exact graph/coverage construction, linear-model IR, general/binary builders, assignment decoding, independent route verification, and official-pyutils adaptation.

## Validation

- 9 focused tests pass.
- IR canonical serialization is deterministic.
- Zero-arc general/binary and 2x1 cycle cases pass.
- Tiny test assignments pass exact constraint, Euler, coverage, and objective checks.
- Canonical A1 reconciliation passes for zero-arc and two-vertex synthetic cases.
- The canonical 250-record A4 totals and identities are covered by a read-only count reconciliation test.

## Live official integration

The pinned pyutils 0.2.0 API is importable locally. The adapter constructs the official solution schema but reports live instance-object feasibility integration as indeterminate unless a canonical official instance object is supplied. This limitation is documented, not hidden.

## Non-goals

No solver, KONT, MILP backend, LP/MPS export, optimization, benchmark, or Tier 0 run occurred.
