# P4.3 — Native Rooted-Flow Decoding and Official Serialization

## Result

Implemented an opt-in native C++ finalization path for accepted General-Integer
P1B assignments. It rebuilds the native model from the original official input,
checks the accepted-assignment envelope and its provenance, validates the full
assignment against the model, decodes deterministic closed tours, validates
the decoded result, and atomically publishes the official solution without
overwriting an existing file.

The existing Python `normalize_assignment` remains the mandatory acceptance
gate. The new JSON envelope is an explicit application handoff, not a
cryptographic attestation. The CLI does not invoke SCIP and does not change the
default competition path or existing solver modes. Native decoding currently
supports the native General-Integer builder; Binary-Expanded native decoding
and complete solver orchestration remain out of scope.

## Evidence reviewed

The complete P4.1 official I/O audit was read. Its `SHA256SUMS.txt` and every
listed file verified successfully. The manifest digest was:

```text
a8e2c95de5acdaf86be8f92012586340103a47a803b7f2696713763c47c765b8
```

The complete P4.2 native parser report and supporting artifacts were read.
Its `SHA256SUMS.txt`, listed files, and manifest-digest sidecar verified
successfully. The manifest digest was:

```text
2c68e7e9273a08faa43205e92a0f0cad5e658c05f9ef87f11e04999e6017cffe
```

The current Python normalizer and decoder, result/schema types, official
serializer adapter, native parser, canonical instance, P1B builder, SCIP
assignment extraction, local verifier, and official verification bridge were
also inspected. No discrepancy affecting the implementation was found.

The established official output is the Python schema's solution object:
`content_type`, `instance_uid`, `tours`, and `meta`. Tour arrays preserve
robot-index order, carry integer coordinates, and represent closed tours
implicitly. The native serializer emits empty `meta`, omits internal
objectives and diagnostics, and removes only the repeated terminal root for
multi-point tours.

## Implementation

- Added typed accepted-assignment, decoded-tour, and decoded-result structures,
  explicit decode error categories, deterministic route reconstruction, and
  structural and assignment consistency validation.
- Reused the native P1B graph and shared variable-ID mapping; no model
  coefficients, domains, constraints, objective, specification version, or
  solver settings were changed for this phase.
- The native assignment checker preserves integer arithmetic for all-integer
  rows and mirrors the Python `math.fsum` evaluation path for mixed numeric
  rows. Continuous values in the handoff must retain the floating-point type
  produced by normalization.
- Added the official serializer with decoded-result validation, JSON escaping,
  temporary-file output, and no-overwrite atomic publication.
- Added the opt-in CLI form:

  ```text
  scip_p1b_solver --official-input INSTANCE \
      --accepted-assignment ACCEPTED.json --output SOLUTION.json
  ```

- Added the Python handoff helper. It accepts only a complete `ACCEPTED`
  normalization result and carries the native model fingerprint, instance
  identity, raw-input SHA-256, assignment, objective, status, and policy.
- Added decoder/serializer unit and differential coverage, including invalid
  provenance, incomplete or rejected assignments, no-overwrite behavior,
  deterministic repeated output, and official-verifier checks for both
  Python and native solutions.

## Validation

The native decoder and serializer targets built successfully. The registered
focused selection passed **9/9**:

```text
geometry
execution_control
rooted_flow
rooted_flow_official_verifier
official_pyutils_compat
rooted_flow_native_serializer
rooted_flow_native_p1b_parity
rooted_flow_native_official_input
rooted_flow_native_decode
```

Differential fixtures cover stationary, cyclic, and multicutter tours. The
test compares each decoded route field and the parsed official JSON structure,
checks repeat-run byte determinism, runs the local checker, and invokes the
existing official verification bridge on both the Python and native
solutions. The preserved tiny-square sample was separately accepted by the
existing verifier for both implementations; both exit statuses are zero.

An unfiltered CTest run was also attempted from the focused build directory.
The relevant tests passed, but nine unrelated tests were `Not Run` because
their executables were not built in that focused directory. This is recorded
in `commands_and_results.txt`; the targeted registered selection above is the
applicable test result. A direct `python -m pytest` probe was unavailable
because `pytest` is not installed in the selected environment; the registered
native differential test runs through Python's `unittest` and passed.

Linking emitted existing deployment-target warnings because installed SCIP
and TBB dylibs target macOS 27 while this build targets macOS 26.2. The build
and tests succeeded.

No SCIP solve, KONT, Gurobi, Tier 0/1/2 instance model, commit, or push was run.
The original `main` and the separate dirty integration worktree were not
modified. Existing P2/P3 work in this worktree was preserved.

## Evidence files

- `native-solution.json`, `python-solution.json`: semantically identical
  tiny-square official outputs.
- `accepted-assignment.json`: accepted, normalized test handoff for that
  fixture.
- `logs/`: build, test, native diagnostic, verifier output, exit statuses, and
  repository-state records.
- `commands_and_results.txt`: commands, statuses, and the unfiltered CTest
  limitation.
- `SHA256SUMS.txt` and `SHA256SUMS.txt.sha256`: integrity manifests for this
  evidence directory.
