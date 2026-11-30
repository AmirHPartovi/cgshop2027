# Independent P2-R2 Audit

## Verdict: PASS_WITH_LIMITATIONS

P2-R2 correctness and integrity gates pass. The already-documented `MEMORY_FIT_UNDETERMINED` classification for official Tier 0 model construction remains an explicit limitation, not a P2-R2 correctness failure. P2-R3 is authorized to proceed under the combined task's gate.

## Repository and preserved state

- Repository root: `/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling`.
- Branch: `work/p2-r2-scaling`.
- HEAD: `5385d94e285148b9dd28543946703342f5c55fda`.
- The existing P2-R2 changes are uncommitted; audit did not stage, commit, push, switch branches, or alter the historical P2-R2 evidence.
- The expected P2-R2 evidence directory contains six top-level entries: the report, measurement environment JSON, manifest TSV and manifest digest, plus the `analysis/` and `results/` directories containing the measurement script and synthetic matrix.

## Integrity and reported evidence

The original P2-R2 manifest has eight payload entries: the four modified P2-R2 source/test files plus the measurement script, 21-record measurement matrix, environment JSON, and final report. All eight recorded file hashes match. The manifest's separate SHA-256 digest also matches. The evidence directory contains no unmanifested payload files; the manifest and its digest are the two expected integrity-control files.

P2-R3 subsequently added its separate CTest target to `tests/CMakeLists.txt`. In this independent recheck, the seven historical payloads other than CMake matched the current files byte-for-byte; removing only the exact P2-R3 CTest block from the current CMake file reproduced the historical P2-R2 CMake hash. The original P2-R2 evidence directory itself was not changed. The recheck log is `logs/p2r2-integrity-audit.log`; the new combined-run manifest covers the final current source.

The run records identify baseline `5385d94e285148b9dd28543946703342f5c55fda`, branch `work/p2-r2-scaling`, and uncommitted P2-R2 source changes. The records contain 21/21 successful graph/general/binary synthetic stages, with maximum child RSS exactly 1,343,799,296 bytes and no RSS-stop events. This matches the report's stated matrix count, success count, and maximum. The measurement record count is historical evidence verified from the JSONL; no synthetic matrix rerun was used to replace it.

The exact focused test file ran 21 tests successfully. `reconcile_with_canonical()` is asserted in the four pinned fixtures for both model forms; all eight pinned model hashes and all four graph fingerprints are asserted by the test. The complete test run passed, including the 250-record A4 reconciliation test. A fresh isolated CMake configure registered exactly one `rooted_flow` CTest, and that test passed.

Audit logs:

- `logs/p2r2-focused.log`
- `logs/p2r2-ctest.log`
- `logs/p2r2-ctest-configure.log`
- `logs/p2r2-integrity-audit.log`
- `logs/p2r2-independent-oracles.log` (failed script syntax; preserved transparently)
- `logs/p2r2-independent-oracles-retry.log` (corrected check, exit 0)

Independent bounded checks additionally compared 250 deterministic randomized target/cutter fixtures against full-scan coverage and adjacency oracles, recomputed useful-center rectangle boundaries, and checked a branching Eulerian graph with repeated directed arcs plus an isolated root. Coverage and adjacency matched; traversal closed and consumed every occurrence exactly once; the empty route remained `[root]`. The initial attempt to persist this check had a syntax error in the audit script; it was retained as `logs/p2r2-independent-oracles.log`, corrected and rerun successfully as `logs/p2r2-independent-oracles-retry.log`. These extra audit checks do not alter the original P2-R2 evidence.

## Source-level findings

The P2-R2 portion of the diff against the pinned baseline touches only `graph.py`, `decoder.py`, `tests/test_rooted_flow.py`, and `tests/CMakeLists.txt`. The later P2-R3 adapter and its test are covered by the separate report. No changes exist in `builder.py`, `ir.py`, `a1.py`, or `verifier.py`; P1B specification version and model semantics are unchanged.

### Adjacency

`UnitGraph.__post_init__` makes one pass over the arc tuple and constructs per-vertex outgoing/incoming tuples. Mapping proxies prevent mutation of the stored maps; tuple values are immutable. Insertion order preserves the original graph arc order. Lookups return only the incident tuple, O(degree), rather than scanning all arcs. Independent checks found no missing, duplicated, stale, or reversed incidence.

### Coverage

The original predicate is `(p - v) in cutter_offsets`, exactly equivalent to `v = p - c` for each cutter offset `c`. The useful-center bounds derived from target/cutter coordinate extrema contain every such candidate, including the boundary extrema. Set generation preserves duplicate-free behavior, and final sorting preserves `(y, x)`. The existing exhaustive fixture oracle and 250 independent bounded cases agree. Given nonempty target and cutter sets, each target has at least one candidate; no infeasible-candidate fallback is needed.

### Euler traversal

Replacing front-removal from sorted lists with `deque.popleft()` preserves the exact deterministic neighbor sequence and provides O(1)-amortized consumption per occurrence. Existing regression tests check repeated multiplicity, deterministic output, and closure. Independent branching/repeated-arc checks confirmed full occurrence accounting; route output remains proportional to tour length as required.

### Model and test registration

The four pinned graph fingerprints and eight canonical model hashes match baseline expectations. A1 family/domain/row/nonzero mismatches are empty. No model builder or IR source changed. CMake registers the exact `tests/test_rooted_flow.py` file only when Python is available, with repository-root working directory and `PYTHONDONTWRITEBYTECODE=1`; the fresh CTest invocation executed it.

## Validation commands and environment

- `PYTHONDONTWRITEBYTECODE=1 python3 tests/test_rooted_flow.py -v` — exit 0, 21 tests.
- `cmake -S <repository> -B /tmp/cgshop2027-p2-r2-audit-zv3ZSK -DPython3_EXECUTABLE=/usr/bin/python3` — exit 0.
- `ctest --test-dir /tmp/cgshop2027-p2-r2-audit-zv3ZSK -N -R '^rooted_flow$'` — exit 0, one test listed.
- `ctest --test-dir /tmp/cgshop2027-p2-r2-audit-zv3ZSK -R '^rooted_flow$' --output-on-failure` — exit 0, 1/1 passed.
- Independent randomized coverage/adjacency and Euler multiplicity checks — exit 0.

The available system Python was 3.9.6 for this audit. The original evidence reports Python 3.13.0 for its measurement run. This environment difference does not invalidate the P2-R2 focused tests or frozen model hash checks.

No solver, KONT, COPT, Gurobi, official Tier 0/1/2 model, full census, or optimization experiment was invoked.
