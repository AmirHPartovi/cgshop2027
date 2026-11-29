# A5-03 Formulation Equivalence Review

## Result: NOT ESTABLISHED

The repository contains a mathematical rooted-flow specification and standalone A1 model-size counters, but no implementation of the general-integer or exact binary-expanded rooted-flow formulations was found.

The only existing optimization implementation is the legacy vertical-column assignment surrogate:
- Variable and constraint definitions do not model exact closed-tour route ordering or all coverage semantics.
- The code explicitly returns raw surrogate status and does not prove original-objective optimality.
- `src/main.cpp` marks exact `ip-kont` mode unavailable.
- `docs/ip-kont-formulation.md` states the exact model is not implemented and KONT LP features remain unverified.

## Required equivalence evidence
Before H6 or any formulation comparison, A5-03-P1 must establish exact implementation existence, feasible-region equivalence, objective equivalence, variable decoding, bound consistency, constraint completeness, boundary-case treatment, and independent verifier agreement.

No claim of general/binary formulation equivalence is made in this protocol.
