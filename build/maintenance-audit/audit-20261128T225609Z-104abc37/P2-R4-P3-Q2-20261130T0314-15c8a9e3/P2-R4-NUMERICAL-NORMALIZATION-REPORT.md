# P2-R4 Numerical Normalization Report

## Verdict: `PASS_WITH_LIMITATIONS`

The solver-independent normalization layer is implemented and passes the
focused synthetic tests and the local/official verifier bridge. No solver
backend was available or qualified in this milestone, so no backend-specific
feasibility or integrality tolerance was assumed. A future adapter must pass
its actual row-feasibility tolerance explicitly; otherwise a nonzero row
residual is returned as `INDETERMINATE`.

## Contract and implementation

`tools/rooted_flow/NUMERICAL_NORMALIZATION.md` defines separate absolute
tolerances for discrete integrality (`1e-6`), variable bounds (`1e-8`),
optional solver-row feasibility (no assumed default), and solver-objective
comparison (`1e-7`). These are adapter-boundary policy values, not claims
about KONT or another solver's defaults.

`tools/rooted_flow/normalization.py` provides deterministic normalization
with three outcomes: `ACCEPTED`, `REJECTED`, and `INDETERMINATE`. It rejects
non-finite and ambiguous discrete values, handles bounds independently from
integrality, preserves continuous variables as floats, checks every IR row,
recomputes the objective from the normalized assignment, and returns a
read-only, sorted assignment only when accepted. Diagnostics are bounded.
`decode_assignment` now separately accepts the configured row-feasibility
and objective-comparison tolerances while retaining exact discrete domains,
route lengths, multiplicities, and closure checks.

Tests establish general-integer/binary-expanded multiplicity equivalence,
determinism under reordered mappings, objective recomputation, tolerance
separation, invalid-value rejection, normalized decoding and local
verification, and successful checking against the original canonical
`tiny-square.instance.json`. A rejected normalization has no assignment to
decode and its raw invalid assignment is rejected by the decoder.

The frozen P1B formulation and specification version were not changed:
no changes were made to the IR, model builder, A1 formulation, or
specification. No coefficients, domains, RHS values, objective, model family,
or constraint semantics were altered.

## Validation evidence

| Validation | Command / evidence | Result |
|---|---|---:|
| Rooted-flow suite, after final changes | `cd /Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling && PYTHONDONTWRITEBYTECODE=1 python3 tests/test_rooted_flow.py -v` (`logs/p2r4-rooted-flow-final.log`) | 33/33; exit 0 |
| Official verifier bridge, after final changes | `cd /Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling /tmp/cgshop2027-p2r3-venv-eff4c65a/bin/python tests/test_rooted_flow_official.py -v` (`logs/p2r4-official-verifier-final.log`) | 9/9; exit 0 |
| Isolated CTest configure | `cmake -S /Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling -B /tmp/cgshop2027-p2r4-ctest-20261130-0314-15c8a9e3 -DPython3_EXECUTABLE=/tmp/cgshop2027-p2r3-venv-eff4c65a/bin/python` (`logs/p2r4-ctest-configure.log`) | exit 0 |
| Focused isolated CTest | `PYTHONPATH=/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling ctest --test-dir /tmp/cgshop2027-p2r4-ctest-20261130-0314-15c8a9e3 --output-on-failure -R '^(rooted_flow|rooted_flow_official_verifier)$'` (`logs/p2r4-ctest-focused.log`) | 2/2; exit 0 |

The final test logs are authoritative. An earlier official-bridge test run
found a missing test import; it was corrected and the complete bridge suite
then passed (the original run and successful rerun are both retained).

## Limitations

- No solver values were collected from a running solver. The normalization
  contract is exercised with synthetic assignments, as required.
- Solver-specific tolerance configuration and production extraction remain
  unqualified. The caller must not substitute a guessed solver tolerance.
- This result does not qualify KONT, establish LP/MIP capability, implement a
  native adapter, or authorize solving official contest instances.
