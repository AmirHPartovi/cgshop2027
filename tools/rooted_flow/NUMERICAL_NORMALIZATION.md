# Solver Assignment Numerical Contract

This contract is an adapter-boundary policy; it does not change the frozen
P1B variables, domains, coefficients, constraints, or objective.

## Separate tolerances

| Quantity | Default | Use |
|---|---:|---|
| Integrality tolerance | `1e-6` absolute | Snap a binary or general-integer solver value to its nearest integer only when the distance is at most this value. This is the normalizer's acceptance threshold, not a solver parameter. |
| Variable-bound tolerance | `1e-8` absolute | Permit only this much numerical drift beyond a declared bound, then clamp to that bound. Bounds are rechecked after normalization. |
| Solver feasibility tolerance | No assumed default (`None`) | The caller may supply the actual configured solver primal-feasibility tolerance. It is used only for IR row residuals, never for integrality, bounds, or objectives. With no supplied value, rows must be exact; any nonzero residual is `INDETERMINATE`. |
| Objective comparison tolerance | `1e-7` absolute | Compare an optional solver-reported objective with the objective recomputed from normalized values. It is not used for row feasibility, bounds, or integrality. |

These are explicit normalization policy values, not claims about KONT's
defaults. A future adapter must record the solver's actual feasibility and
integrality settings separately; the normalizer never infers them.

## Normalization rules

1. Missing variable values are `INDETERMINATE`; unknown variables, non-numeric
   or non-finite values, values outside bounds by more than the bound tolerance,
   and discrete values farther than the integrality tolerance from an integer
   are `REJECTED`.
2. Bounds are checked before discrete rounding. A value only slightly beyond a
   bound is clamped to that exact bound; the resulting assignment must still
   satisfy all IR rows.
3. Binary and general-integer variables are normalized to exact Python
   integers. Binary values must then be exactly 0 or 1. No generic threshold
   such as `value > 0.5` is used.
4. Continuous variables remain continuous finite numeric values; they are not
   rounded. Their bounds and model rows are checked independently.
5. IR rows are evaluated after discrete normalization. A residual beyond a
   supplied solver feasibility tolerance is `REJECTED`; a nonzero residual
   with no known solver tolerance is `INDETERMINATE`. Exact discrete domains
   and rooted-flow multiplicity semantics are never relaxed.
6. The objective is independently recomputed from the normalized IR
   assignment. If a solver objective is supplied, only the separate objective
   comparison tolerance applies.

The local decoder performs the same domain and row checks before reconstructing
routes. It accepts a configured row-feasibility tolerance for floating-point
continuous auxiliaries and a separately configured objective-comparison
tolerance for the makespan variable. The route-level verifier recomputes
integer tour lengths exactly. The official verifier is called only after
successful decoding and continues to receive the original canonical instance.
