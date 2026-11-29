# A5-03-P1A Pyutils Verifier Audit

Pinned source: pyutils27 commit `80ce533adc3a09cd90e3bf74666f26a85a8bc367`.

## Input/schema validity

Instance and solution Pydantic schemas validate:

- Content types.
- Instance UID.
- Positive cutter count.
- Matching coordinate arrays.
- Polyomino and cutter geometry.
- Cutter center inside/at the cutter.
- Axis-parallel and non-repeated tour points.
- Implicit closing edge.
- Exactly one tour entry requirement is checked against an instance after parsing.

## Tour validity

The solution schema treats one-point tours as stationary and includes the closing edge in `CutterTour.length`. It rejects diagonal edges and immediately repeated points, but permits revisiting a point later and permits self-crossing tours.

## Coverage feasibility

`SolutionValidator` rasterizes the region and center-relative cutter, marks all lattice positions visited by each unit segment, dilates the cutter, and reports uncovered region cells. It allows trajectories outside the region and does not enforce collision or synchronization.

## Objective

`CGSHOP2027Solution.max_tour_length` is the maximum Manhattan tour length. The verifier does not prove that a feasible solution is globally optimal.

## Future integration contract

A future rooted-flow decoder should emit exactly k tours with integer corner coordinates and implicit closure, then call `check_for_errors(instance, solution)` or `SolutionValidator.check_for_errors(solution)` and recompute `max_tour_length` independently. The verifier determines feasibility only, not optimality.
