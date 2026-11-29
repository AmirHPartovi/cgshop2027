# A5-03-P1A Official Problem Semantics

## Authoritative problem statement

The official competition statement is:
`https://cgshop.ibr.cs.tu-bs.de/competition/cg-shop-2027/problem-description`

It defines:

- An integer-coordinate polyomino lawn region \(R\).
- A polyomino cutter \(C\) with an identified integer cutter center \(c\).
- A positive integer cutter count \(k\).
- Exactly \(k\) closed rectilinear trajectories.
- Integer-coordinate turning points for the competition restriction.
- Unit-cell coverage while the cutter center follows the trajectories.
- No route-containment, cutter-collision, synchronization, or overlap restriction.
- Objective: minimize the longest individual trajectory length.

The challenge objective is therefore
\[
\min_T \max_{1\le i\le k} \operatorname{length}(T_i),
\]
not sum length, swept area, visited-cell count, or an unrelated coverage score.

## Length and closure

A tour is a sequence of integer-coordinate points. Consecutive listed points, including the closing pair from the last point to the first, must differ in exactly one coordinate. A tour of one point is stationary and has length zero.

For two points \(p=(p_x,p_y)\) and \(q=(q_x,q_y)\), the listed-edge length is
\[
\lVert p-q\rVert_1=|p_x-q_x|+|p_y-q_y|.
\]
The implicit closing edge is included.

## Official instance and solution schemas

The instance-format source is
`https://cgshop.ibr.cs.tu-bs.de/competition/cg-shop-2027/instance-format`.

An instance contains:

- `content_type = "CGSHOP2027_Instance"`
- `instance_uid`
- `region_to_cover`
- `cutter`
- `cutter_center`
- `number_of_cutters`

A solution contains exactly `number_of_cutters` tours, with `x` and `y` coordinate lists and implicit closure.

## Unit-cell sweep

Let \(C_0=C-c\) be cutter coordinates relative to the cutter center. At cutter-center position \(v\), the center-relative footprint is \(v+C_0\). At adjacent integer centers \(v\) and \(v+e\), where \(e\) is one unit axis direction, continuous sweep is exactly
\[
(v+C_0)\cup((v+e)+C_0).
\]
Thus coverage can be checked at integer lattice positions after replacing every listed tour edge by unit lattice moves.
