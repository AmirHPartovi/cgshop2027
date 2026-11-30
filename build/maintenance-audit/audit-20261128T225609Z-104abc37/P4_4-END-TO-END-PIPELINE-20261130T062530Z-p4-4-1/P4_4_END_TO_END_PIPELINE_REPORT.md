# P4.4 — End-to-End Native Rooted-Flow Pipeline

## 1. Executive summary

**Final status: PASS**

P4.4 adds one opt-in end-to-end entry point that starts from an original official
input, solves the native General-Integer P1B model with native SCIP, sends the
complete assignment through the mandatory Python `normalize_assignment` gate,
creates the P4.3 accepted-assignment handoff, invokes native C++ decoding and
official serialization, validates staged and final solutions with the existing
`scripts/validate.py` official-verifier bridge, and publishes the final solution
with the P4.3 native no-overwrite primitive.

The designated tiny-square fixture completed the complete path. SCIP proved
optimality, normalization returned `ACCEPTED`, the native handoff and decoder
accepted the result, and both staged and final solutions were accepted by the
official verifier. No P1B coefficients or solver defaults were changed.

## 2. Initial Git state

- Repository: `/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling`
- Branch: `work/p2-r2-scaling`
- HEAD: `5385d94e285148b9dd28543946703342f5c55fda`
- P2/P3/P4.3 changes were already present and dirty.
- No reset, clean, stash, branch switch, rebase, commit, push, remote/ref
  mutation, historical-evidence edit, or integration-worktree edit occurred.

## 3. Evidence reviewed

P4.1, P4.2, P4.3, P3 P1B, and P3 SCIP evidence manifests and implementation
reports were inspected. P4.1, P4.2, P4.3 and both P3 SHA-256 manifests verified
successfully before use.

The P4.3 evidence directory available in the current worktree contains
`P4_3_NATIVE_DECODER_REPORT.md` plus the implementation report artifacts
captured in this worktree. The P4.3 directory does not contain the
additional filenames described in P4.4's prompt, so P4.4 treated the live
report and executable/test/source behavior as authoritative and did not modify
or reconstruct historical P4.3 evidence.

Key source conclusions:

- Native solver JSON exposes complete `raw_values`, status, incumbent,
  objective, bounds/gap/node metrics, model fingerprint and variable counts.
- Python `normalize_assignment` is the acceptance gate.
- The P4.3 envelope is the only accepted handoff format.
- Native finalization independently validates model fingerprint, UID,
  source SHA-256, complete assignment, model rows and objective.
- `scripts/validate.py` is the repository official-verifier bridge.
- The native serializer refuses existing output files.

## 4. Architecture

```text
Official input
  -> native official parser
  -> native canonical instance
  -> native P1bGraph / P1B General-Integer model
  -> native SCIP solve
  -> complete raw assignment JSON
  -> Python normalize_assignment
  -> P4.3 accepted-assignment handoff
  -> native handoff validation / decoder
  -> native official serializer staged file
  -> scripts/validate.py official verifier
  -> native no-overwrite final publication
  -> scripts/validate.py final-file verification
```

P4.4 uses a thin Python coordinator. Python owns only official-input
compatibility construction, normalization, handoff production and process
orchestration. P1B construction, SCIP solving, handoff validation, decoding,
serialization and no-overwrite publication remain in native C++.

## 5. Exact CLI

```sh
/private/tmp/cgshop2027-p2r3-venv-eff4c65a/bin/python \
  scripts/native_rooted_flow_pipeline.py \
  --instance tests/fixtures/instances/tiny-square.instance.json \
  --output NATIVE_SOLUTION.json \
  --work-dir WORK_DIRECTORY \
  --native-solver /tmp/cgshop2027-p4-4-native-pipeline-build-20261130/bin/scip_p1b_solver \
  --threads 1 \
  --verify
```

Official verification is enabled by default. `--no-verify` is available for a
caller that explicitly opts out, but the P4.4 acceptance run used `--verify`.

## 6. Actual tiny-square run

- Run ID: `p4-4-20261130T030107Z-f6b5b593`
- Input: `tiny-square.instance.json`
- Raw input SHA-256: `f929eeea170d6b7200d6d71c389e4681d951611c2734348893197033beb03163`
- Canonical instance identity: `tiny-square`
- P1B formulation: General-Integer
- P1B specification: `A5-03-P1B-v1`
- Model fingerprint: `707f1c1f1c35dc9dc412dd62825ff9035fa8c2313224e929b59e5eeff53ba216`
- Variables: `38`
- Constraints: `75`
- Nonzero coefficients: `202`
- SCIP: `10.1.0`
- Threads: `1`
- Solver status: `optimal`
- Incumbent objective: `4.0`
- Dual bound: `4.0`
- Relative/absolute gap: `0.0`
- Node count: `1`
- Normalization: `ACCEPTED`
- Accepted handoff: `PASS`
- Native decoder: `DECODED`
- Native objective: `4`
- Serializer: `PASS`
- Staged SHA-256: `b32c4eadb34a71f68b3e1d21d9a3685065f9c0bb71cea38cc8206c429226100d`
- Staged official verifier: `VALID`
- Final publication: `PASS`
- Final official verifier: `VALID`
- Final SHA-256: `b32c4eadb34a71f68b3e1d21d9a3685065f9c0bb71cea38cc8206c429226100d`

The official verifier returned no checker errors and exit status `0` for both
the staged and final solution.

## 7. Stage results

The machine-readable stage table is `pipeline_stage_results.csv`. It records:
input acquisition, native solving, Python normalization, accepted handoff,
native decode/serialization, staged official verification, no-overwrite final
publication, and final-file verification. Solver-to-solution artifacts and
their SHA-256 values are preserved in `run-work/`.

## 8. Provenance continuity

`provenance_chain.json` documents separate domains:

- Original input SHA-256.
- Official UID/canonical instance identity.
- P1B model fingerprint.
- Raw SCIP assignment artifact.
- Accepted normalized handoff.
- Native decoded result.
- Staged and final solution SHA-256 values.
- Official-verifier status.

No raw-input hash, model fingerprint or solution digest is substituted for
another identity domain.

## 9. Regression and build results

A fresh isolated SCIP build directory was configured with
`CGSHOP_ENABLE_ROOTED_FLOW_SCIP=ON`, the P4.2 SDK path and the pyutils
0.2.0 virtual environment as the CMake Python interpreter. The complete
suite built all ordinary and SCIP test executables.

Fresh complete CTest result: **28/28 passed**, `0` failed, `0` not run.
The P4.4 test itself passed in CTest and directly verified the no-overwrite
collision behavior.

An isolated ordinary non-SCIP build also completed successfully. The
default CMake option remains `CGSHOP_ENABLE_ROOTED_FLOW_SCIP=OFF`.

## 10. Changed files

- `scripts/native_rooted_flow_pipeline.py`: thin opt-in pipeline coordinator.
- `tests/test_native_pipeline.py`: tiny-square end-to-end and output-collision test.
- `tests/CMakeLists.txt`: registration of `rooted_flow_native_p4_4_pipeline`.

No P3, P4.1, P4.2 or P4.3 source file was modified by P4.4.

## 11. Known limitations

- The path is opt-in and is not the default competition path.
- No competition instance or Tier0/census run was performed.
- The native P4.4 path currently consumes the native General-Integer builder;
  native Binary-Expanded orchestration remains outside scope.
- A successfully published solution is byte-identical to the staged solution
  and was verified with the existing official checker in this fixture.
- Broader performance, medium-instance validation and P4.5 benchmarking remain
  intentionally outside P4.4.

## 12. Recommendation

The opt-in P4.4 pipeline is reliable for the designated tiny-square fixture:
native solve, authoritative Python normalization, P4.3 handoff validation,
native decoding/serialization, staged and final official verification, and
safe no-overwrite publication all completed in one run. Its evidence and
regression coverage support opt-in use of this tiny-fixture path, not broader
competition activation.
