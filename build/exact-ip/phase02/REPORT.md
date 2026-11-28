# Independent Mathematical Audit of the Exact MILP Formulation

**Status: BLOCKED overall.** The candidate is mathematically equivalent to the
official discrete problem under the verified semantics, and the proof
obligations A–G below are satisfied. I cannot certify obligation H: no
Prompt 04 capability-verification result is present in this checkout or the
conversation, and the current formulation document itself says that the
installed KONT parser/optimizer dialect, variable bounds, flow rows, and
solution extraction have not been verified. This is a solver-encoding gate,
not a discovered mathematical counterexample to the abstract MILP.

No model was generated or run. No correction was applied to
`docs/ip-kont-formulation.md`, and no production files were modified.

## 1. Scope and repository state

- Prompt 01 completed with final status **PASS**. Its report was inspected at
  `build/exact-ip/phase01/REPORT.md`.
- Before this audit, `git status --short --branch` was `## main...origin/main`;
  `HEAD` was `4624fe2df0f11e1dc855fe92c013f279e61a2ede`; `git diff --stat` and
  `git diff --name-only` were empty.
- The candidate read was the current `docs/ip-kont-formulation.md`.
- The report is the only file created for this phase, at
  `build/exact-ip/phase02/REPORT.md`. No source, configuration, original
  formulation, test, or dataset file was changed.

## 2. Problem and semantics being modeled

An instance consists of a finite polyomino target region (holes removed), a
finite polyomino cutter with an identified integer center, and a positive
integer number `k` of cutters. The output is exactly `k` closed rectilinear
center trajectories. Their combined swept footprints must cover the target.
Turning points have integer coordinates; trajectories can leave the target
region, overlap, and collide. The objective is the maximum of the `k` closed
tour lengths, minimized.

For the official verifier semantics, let `R` be the set of target unit-cell
indices after rasterizing the region and removing hole cells. Let `C` be the
set of cutter unit-cell indices, translated so the designated cutter center is
the origin. At integer center position `q`, the stationary footprint cells
are `q+C`. Over a continuous unit axis-parallel center move, the swept region
of these aligned unit cells is exactly the union of the two endpoint
translations. Consequently every integer anchor along a rectilinear edge
(including its implicit closing edge) suffices to represent the complete
swept-cell coverage. This is the coverage implemented by the pinned official
`pyutils27` verifier, not just coverage at the listed corner points.

Sources verified in Prompt 01:

- [Official problem description](https://cgshop.ibr.cs.tu-bs.de/competition/cg-shop-2027/problem-description)
- [Official instance and solution format](https://cgshop.ibr.cs.tu-bs.de/competition/cg-shop-2027/instance-format)
- [Official verifier at pyutils27 commit `80ce533adc3a09cd90e3bf74666f26a85a8bc367`](https://github.com/CG-SHOP/pyutils27/blob/80ce533adc3a09cd90e3bf74666f26a85a8bc367/src/cgshop2027_pyutils/verify.py)
- [Official tour schema at the same commit](https://github.com/CG-SHOP/pyutils27/blob/80ce533adc3a09cd90e3bf74666f26a85a8bc367/src/cgshop2027_pyutils/schemas/solution.py)

The formulation document's final section still says that no primary contest
statement has been reconciled and leaves collision rules unresolved. That
statement is stale relative to Prompt 01: the direct official problem
description permits arbitrary overlap/collision and imposes no extra movement
constraints. This stale caveat does not change the audited equations, but
should be reconciled in a future documentation update.

## 3. Complete candidate MILP under audit

Let

$$
r_x^-=\min_{p\in R}p_x,\quad r_x^+=\max_{p\in R}p_x,\quad
c_x^-=\min_{c\in C}c_x,\quad c_x^+=\max_{c\in C}c_x
$$

and define the y-bounds analogously. The candidate finite center domain is

$$
Q=[r_x^- - c_x^+,\,r_x^+ - c_x^-]
 \times[r_y^- - c_y^+,\,r_y^+ - c_y^-]\cap\mathbb Z^2.
$$

Let `V=Q` be its lattice vertices and let `D` contain both orientations of
each four-neighbor grid edge in `V`. Write `tail(a)` and `head(a)` for a
directed arc's endpoints, and `δ⁺(v)`, `δ⁻(v)` for outgoing and incoming arcs.
Set `N=|V|`. Let `U` be an integer feasible upper bound on the makespan (not
merely a guessed or unvalidated heuristic score).

For each robot `i=1,…,k` and vertex/arc in the relevant domain, variables are:

$$
y_{iv},r_{iv},w_{ia}\in\{0,1\},\quad
x_{ia}\in\mathbb Z_{\ge0},\quad
f_{ia}\in\mathbb R_{\ge0},\quad
s_{iv}\in\mathbb R_{\ge0}.
$$

Define `S_i=Σ_{v∈V} y_{iv}` (an expression, not a separate variable). Let
`L∈R` be the global makespan variable. The complete rows in the proposal are:

**Coverage, for every target cell `p∈R`:**

$$
\sum_{i=1}^k\sum_{\substack{v\in V\\p-v\in C}}y_{iv}\ge1.
$$

**One visited root per robot:**

$$
\sum_{v\in V}r_{iv}=1,\qquad r_{iv}\le y_{iv}\quad(v\in V).
$$

**Directed traversal balance:**

$$
\sum_{a\in\delta^+(v)}x_{ia}
-\sum_{a\in\delta^-(v)}x_{ia}=0\quad(v\in V).
$$

**Arc activation and endpoint linking:**

$$
w_{ia}\le x_{ia},\quad x_{ia}\le U w_{ia},\quad
w_{ia}\le y_{i,\operatorname{tail}(a)},\quad
w_{ia}\le y_{i,\operatorname{head}(a)}.
$$

**Visited-vertex linking (the proposal's explicit strengthening):**

$$
y_{iv}\le r_{iv}
+\sum_{a\in\delta^+(v)\cup\delta^-(v)}w_{ia}\quad(v\in V).
$$

**Root-supply product linearization:**

$$
0\le s_{iv}\le N r_{iv},\quad
s_{iv}\le S_i,\quad
s_{iv}\ge S_i-N(1-r_{iv})\quad(v\in V).
$$

**Connectivity-flow balance and capacity:**

$$
\sum_{a\in\delta^-(v)}f_{ia}
-\sum_{a\in\delta^+(v)}f_{ia}=y_{iv}-s_{iv}\quad(v\in V),
$$

$$
0\le f_{ia}\le(N-1)w_{ia}\quad(a\in D).
$$

**Makespan:**

$$
\ell_i=\sum_{a\in D}x_{ia},\quad
\ell_i\le L\quad(i=1,\ldots,k),\quad
0\le L\le U,\quad\min L.
$$

The aggregate implied bounds are `1≤S_i≤N`, `0≤s_iv≤N`,
`0≤x_ia≤U`, and `0≤f_ia≤N−1`; binary variables already have bounds `[0,1]`.
`x_ia≤U w_ia` is the stronger conditional arc bound. For `U=0`, it forces all
`x` and `w` to zero, all flows to zero, and leaves each robot with just its
root, which is the intended stationary-tour case.

## 4. Proof obligations

### A. Discrete movement model — proved

Every admissible tour is a finite closed sequence of axis-parallel segments
between integer turning points. A horizontal or vertical segment between two
integer lattice points has integer length. Subdivide it at each intervening
integer lattice point; the result is a walk on four-neighbor grid edges.
Conversely, any finite walk on those edges gives an axis-parallel polyline
with integer turning points. The walk is closed exactly when its endpoint
returns to its start. The one-point stationary trajectory is represented by a
single visited graph vertex and no traversed arcs.

Subdividing preserves length because a segment from `(x₀,y₀)` to `(x₁,y₁)`
becomes exactly `|x₁−x₀|+|y₁−y₀|` unit edges. It preserves the geometric sweep:
the original segment is the union of its unit subsegments. For a unit
translation by a grid vector `e`, each unit cutter cell sweeps the union of
its placements at the two endpoints; union over all cutter cells gives
`(q+C)∪(q+e+C)`. Thus subdivision preserves coverage as well as closedness
and admissibility.

The coverage rows do not restrict coverage to the original listed corners.
The MILP graph walk consists of unit edges and its `y` variables cover every
vertex visited by that walk. Every intermediate lattice anchor on a long
official route edge becomes one of those graph vertices. By the unit-move
identity, the union of those stationary footprints equals the complete
continuous swept footprint. A model that introduced only original corner
vertices would be wrong; this model's full lattice graph and unit-edge
multiplicities do account for intermediate coverage.

### B. Finite position domain — proved

If an integer center `q` covers target cell `p`, then `p=q+c` for some
`c∈C`, hence `q=p−c`. Taking coordinate extrema yields

$$
r_x^- - c_x^+\le q_x\le r_x^+ - c_x^-,
\quad
r_y^- - c_y^+\le q_y\le r_y^+ - c_y^-.
$$

Therefore every integer anchor that can cover a target cell lies in `Q`.
The reverse does not hold: some points in `Q` may cover no target cell. This
does not invalidate the restriction.

For a route that temporarily leaves `Q`, let `P` clamp each coordinate to
its interval in `Q`. For every integer center `q` on the subdivided route:

- if `q∈Q`, then `P(q)=q`, so every potentially covering anchor and its
  footprint are preserved;
- if `q∉Q`, it cannot cover any target cell by the bounds just proved.

Each original unit graph edge has endpoints differing by one in exactly one
coordinate. Coordinate clamping maps it either to the same point or to the
same/adjacent lattice points on that axis; it cannot increase its length.
Thus applying `P` to the whole walk and deleting zero-length consecutive
steps produces a closed walk entirely in `Q`, no longer than the original,
with every useful center position unchanged. This explicitly handles an
excursion outside `Q` that connects two useful positions: its projected
portion is a path inside the rectangle joining their projections, and is no
longer. The rectangle `Q` is convex and has integral bounds, so this
projection preserves grid admissibility.

Applying the argument to all `k` routes preserves feasibility and cannot
increase any route length. Therefore it cannot increase makespan. Since the
restricted routes are themselves admissible original routes, the unrestricted
and restricted optima are equal. Restricting **all vertices** to `Q`, rather
than merely observing that outside positions cover nothing, is justified by
this projection argument.

### C. Coverage equivalence — proved under official cell semantics

At an integer center `v`, target cell `p` lies in the stationary footprint
exactly when `p∈v+C`, equivalently `p−v∈C`. The row sums `y_iv` over all
robots and all such positions. Since `y_iv=1` precisely for visited route
vertices (established by the route constraints in D), the row says that at
least one visited position of at least one robot covers `p`.

By A, the union of these visited-position footprints over the unit grid walk
is exactly the official continuously swept coverage, including positions
between corners and along the implicit return edge. Requiring the row for
every `p∈R` is therefore equivalent to covering every target cell. Holes do
not add coverage constraints because their cells are absent from `R`.

The official utilities rasterize the orthogonal integer-coordinate region and
cutter into cell sets and test the swept cutter cells against the region;
their segment dilation uses the same unit-move identity. No boundary or cell
index discrepancy was found between the row and the verifier. This conclusion
is for the official discrete polyomino/raster semantics, not an alternative
interpretation in which touching a boundary without covering a target cell's
interior is deemed sufficient.

### D. Closed tours and Eulerian structure — proved

Fix robot `i`. Let the directed multigraph contain `x_ia` copies of every
arc `a` with `x_ia>0`.

**From a feasible MILP solution to one route.** Since `x` is a nonnegative
integer and `w` binary, `w≤x` and `x≤Uw` make `w=1` exactly when `x≥1`
(unless `U=0`, where both are zero). Every active arc has both endpoints
visited because `w≤y_tail,y_head`. The visited-link row ensures every
non-root visited vertex is incident to an active arc; as shown below, the
flow actually supplies the stronger rooted connectivity condition.

The product linearization in E makes `s_iv=S_i` at the unique root and zero
elsewhere. Thus the flow balance right side is `1−S_i` at the root, `1` at
each other visited vertex, and `0` at unvisited vertices. Summing these
demands gives zero. Every non-root visited vertex consumes one unit, and the
root supplies `S_i−1`. Flow decomposition (or repeatedly tracing positive
flow backward from each unit-demand vertex) gives a directed path from the
root to every other visited vertex. Each positive-flow arc has `w=1`, hence
`x≥1`; the flow paths therefore lie in the used-arc support.

The directed degree-balance rows make the multiplicity graph Eulerian:
indegree equals outdegree at every vertex. All visited vertices are reachable
from the root through used arcs; every used arc has visited endpoints. Hence
all nonzero-degree vertices and all used arcs are in the root-connected
support. A finite directed balanced multigraph whose nonzero support is
connected has an Euler circuit (equivalently, balanced degrees plus directed
root reachability imply the used support is strongly connected). That circuit
traverses each of the `x_ia` arc copies exactly once and is one closed route.

The explicit visited-link row cannot allow an extra isolated visited vertex:
only the root may be unincident to used arcs, and flow requires every other
visited vertex to receive one unit from the root. Conversely, all used arcs
are linked to visited endpoints, so there is no used component that the route
can omit.

**From an admissible route to a feasible multigraph.** Subdivide the route as
in A; count each directed unit edge traversal into `x`, set `y` for all
visited vertices, `r` for its starting vertex, and `w=1` exactly on used
arcs. The route is closed, so directed degrees balance. The directed support
of a single closed walk is root-reachable. Choose an out-arborescence of that
support rooted at the start; send one unit of flow to each other visited
vertex along its tree path. A tree arc carries at most `S_i−1≤N−1`, satisfying
the flow capacity. All other flow can be zero. Thus both directions of the
route/MILP correspondence hold.

**Stationary case.** For a one-point tour, set `y=1` and `r=1` only at its
single vertex; all other `y,r,w,x,f` are zero. Then `S_i=1`, `s_i=1` at
the root, each flow-balance right side is zero, and the empty multigraph is
the valid zero-edge Euler tour. No positive length or unnecessary robot
activity is forced.

### E. Linearization correctness — proved

`S_i=Σ_v y_iv` and the binary y variables give `0≤S_i≤N`; because exactly one
root is selected and `r_iv≤y_iv`, also `1≤S_i≤N`. For each vertex, the
proposed inequalities are the standard exact binary-product envelope:

- if `r_iv=1`, then `s_iv≤S_i` and
  `s_iv≥S_i`, so `s_iv=S_i`;
- if `r_iv=0`, then `s_iv≤0` together with `s_iv≥0` gives `s_iv=0`;
  the remaining lower bound `s_iv≥S_i−N` is nonpositive because `S_i≤N`.

Thus `s_iv=S_i r_iv` exactly. `N` is a valid and tight universal big-M
upper bound for `S_i`; since `S_i≥1`, the largest possible product is `N`.
No equation correction is needed. The useful explicit domains are
`y,r,w∈{0,1}`, `s∈[0,N]`, and `S∈[1,N]` (the latter two bounds are already
implied by the displayed rows and root condition).

### F. Traversal multiplicity bounds — proved with the stated U precondition

For a robot with makespan at most `U`, the sum of its nonnegative unit-arc
multiplicities is its total route length and is at most `U`. Consequently
each individual multiplicity obeys `0≤x_ia≤U`. This is a bound on each arc
derived from the bound on total length; `x≤Uw` enforces it and makes `w`
the exact used/not-used indicator. It does **not** assert that `U` is the
number of robots, a bound on total length across robots, or a guessed proxy.

Two valid ways to obtain the required integer `U` are:

1. **Verified incumbent:** independently validate a complete feasible set of
   `k` routes and use its recomputed makespan. An unvalidated heuristic
   objective or a surrogate's objective is not enough.
2. **Theoretical construction:** choose `c₀∈C`. For each target cell
   `p∈R`, visit `q_p=p−c₀∈Q` with robot 1; this placement covers `p`. Visit
   all such positions in any order, join consecutive positions by horizontal
   then vertical grid paths, and close the walk. Keep the remaining robots
   stationary. This is feasible and finite. For `M=|R|`, every one of its
   `M` cycle edges is at most `(N_x−1)+(N_y−1)`, so

   $$
   U_0=\sum_{j=1}^M\|q_{j+1}-q_j\|_1
   \le M(N_x+N_y-2),\qquad q_{M+1}=q_1.
   $$

   When `M=1`, `U₀=0` is valid.

Use an integer feasible `U` (for example `U₀`) and impose `L≤U`. Then the
restricted model contains an optimum because the exhibited solution has
makespan `U`. Arcwise `x≤U` follows from nonnegativity and the per-robot total
length bound. The proof fails if an implementation supplies an arbitrary
unvalidated incumbent value or computes the construction bound with
overflow; the formulation document correctly calls for checked arithmetic.

### G. Objective equivalence — proved

Every arc has unit length and every closed Euler tour uses each directed arc
copy counted by `x` exactly once. Therefore `ell_i=Σ_a x_ia` is exactly the
official closed Manhattan tour length; the last-to-first part is not omitted
because the Euler circuit is closed. The inequalities `ell_i≤L` for every
robot say `L≥max_i ell_i`. Minimizing `L` gives `L=max_i ell_i` at optimum.
Because each `ell_i` is an integer, a continuous `L` still has integer
optimal value.

The objective is a maximum, not a sum. There is no lower bound on each robot's
route length beyond the required root/visited point; any robot assigned no
coverage can use the valid zero-length stationary tour. Requiring one root
per robot does not force motion. The model neither forces unnecessary robot
activity nor permits an invalid zero-length shortcut: a stationary root
covers only cells in its one stationary footprint, while coverage rows still
require every target cell to be covered. The `k=1`, one-target-cell,
one-cell-cutter zero-length optimum is represented correctly.

### H. MILP representation and actual solver capability — mathematically
representable, implementation gate unresolved

Over abstract MILP domains, all listed rows are linear once `s=S r` is
linearized. An implementation with binary, nonnegative-continuous, and
bounded-integer variables can represent them directly. A binary-only
representation of the integer multiplicities is also exact: for integer
`U≥1`, let `B=ceil(log₂(U+1))`, introduce `z_iab∈{0,1}`, and impose

$$
x_{ia}=\sum_{b=0}^{B-1}2^b z_{iab},\quad
x_{ia}\le Uw_{ia},\quad w_{ia}\le x_{ia}.
$$

Every integer in `[0,U]` has such a bit expansion, and the conditional bound
excludes larger encoded values. For `U=0`, use `x=0` with no digit variables
(or a harmless one-bit encoding plus `x≤0`); this is an implementation
edge case, not a mathematical defect.

However, the required **actual KONT** capabilities are not established. The
local wrapper only shows an LP-style model with binary and continuous
variables for the legacy surrogate. `docs/ip-kont-formulation.md` explicitly
leaves native integer syntax, complete row/bound handling, numeric limits,
and `writesol` recovery unverified. No Prompt 04 evidence has been provided
that confirms the full binary-expanded model or native integer model is
accepted and solved exactly by the installed version. It would be improper to
infer those capabilities from the word “MILP,” the existence of `kont_cmd`,
or the surrogate's smaller model.

**This is the first unmet acceptance gate.** Until Prompt 04 establishes the
required parser/optimizer/output capabilities, this report cannot assert the
complete requested model is exactly representable and operational with the
actual solver. No unsupported capability is assumed here.

## 5. Defects, corrections, and unresolved assumptions

### Mathematical defects in the candidate constraints

**None found** under the official discrete cell, integer-turning-point, and
unrestricted-collision semantics. No corrected constraint equation is
required. The complete model above includes all constraints actually present
in `docs/ip-kont-formulation.md`, including the directed balance signs and
the visited-vertex linking row.

### Documentation issue (not an equation defect)

The formulation's final “Not established” and “Prompt 5 implementation gate”
sections assert that the primary official statement has not been reconciled
and leave collision/containment rules open. Prompt 01 directly verified the
official problem description and found those rules explicit: paths may leave
the region, robots may overlap/collide arbitrarily, and there are no extra
constraints. The report does not edit the source document; that stale
assumption should be reconciled separately.

### Remaining uncertainty

- **Solver gate:** Prompt 04 must verify the actual KONT LP dialect, binary or
  integer support, continuous flow rows, finite bounds and coefficient range,
  model sizes, output parsing, and exact integer recovery. This is why overall
  status is `BLOCKED`, despite the abstract mathematical proof.
- **Numerics:** mathematical equivalence presumes exact integer model
  coefficients/decisions and exact feasibility. A floating-point solver's
  tolerances and reported optimality certificate must be assessed separately;
  the model proof alone is not a computational certificate.
- **Scale:** `|Q|` can be much larger than `|R|`; mathematical finiteness is
  not a practical performance guarantee.

## 6. Final judgment and safe next action

The proposed finite-domain, unit-grid, rooted-flow Euler MILP is equivalent
to the official closed-tour makespan problem **as an abstract MILP**: A–G are
proved in this report, and no structural mathematical defect was found.
Nevertheless the requested overall audit cannot pass while H depends on
unverified actual KONT capabilities. Do not implement or advertise it as an
exact KONT backend on this evidence.

**Safe next action:** complete the Prompt 04 solver-capability verification
against the installed KONT build, without changing production code. Then
revisit H; only after those results confirm exact parsing, solving, and
solution extraction can the overall formulation audit be marked `PASS`.
