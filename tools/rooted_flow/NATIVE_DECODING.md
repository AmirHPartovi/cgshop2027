# Native Rooted-Flow decoding

The opt-in native finalization mode consumes only the versioned accepted
assignment document; it does not read raw SCIP result JSON and does not invoke
SCIP. The Python caller must first run the unchanged `normalize_assignment`
gate, then pass its `AssignmentNormalizationResult` to
`accepted_assignment_document`. The native mode rebuilds the General-Integer
P1B model from the original official input and checks the document's model
fingerprint, instance UID, original-byte SHA-256, full variable set, domains,
bounds, every model row, and recomputed objective before decoding.

The document carries the normalization status, objective, diagnostics, and
all `NormalizationPolicy` tolerances. It is an application handoff format, not
a cryptographic attestation; the caller must not construct it from raw solver
values or from a status flag. The native decoder is currently scoped to the
existing native General-Integer P1B builder; the separate Python
Binary-Expanded formulation has no native builder in this repository.

Example handoff after the existing Python normalizer returns `ACCEPTED`:

```python
document = accepted_assignment_document(
    model,
    normalized,
    policy,
    solver_result["model_fingerprint"],
)
```

Write that document to a caller-selected JSON file, then run:

```sh
scip_p1b_solver \
  --official-input INSTANCE \
  --accepted-assignment ACCEPTED.json \
  --output SOLUTION.json
```

The solution file contains only `content_type`, `instance_uid`, `tours`, and
empty `meta`. Tour arrays are ordered by robot index and implicitly closed;
the repeated terminal root is removed only for multi-point routes. The output
path is required, is never overwritten, and is published only after full
decoded-route validation. Deterministic decoder metadata, including the
explicitly closed routes, is written separately to standard output. The
normalizer and the native decoder are separate stages; this mode is not the
full solver orchestration or the default competition path.
