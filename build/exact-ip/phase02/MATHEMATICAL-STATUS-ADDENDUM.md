# Mathematical Status Addendum

**MATHEMATICAL AUDIT: PASS**

**KONT COMPATIBILITY: DEFERRED TO PROMPT 04**

## Reconciliation with existing reports

The existing Phase-01 report and the existing Phase-02 report were read in full.
Their SHA-256 hashes at the start of this audit were:

- `build/exact-ip/phase01/REPORT.md`
- `c759f5e6d007034520f013baa998392e9c313aed86624fffe6a8d092a01a9ce3`
- `build/exact-ip/phase02/REPORT.md`
- `7be91d52396ff2b97d8f475daa2011ac41f2efb89b6eb4cfeb4b4e227c3d88d7`

The hashes above are reproduced exactly as initially recorded. The existing
Phase-02 report's KONT discussion is outside the scope of this prompt. It
does not invalidate the abstract mathematical proofs for obligations A–G.
The original report is preserved unchanged.

This addendum independently verifies the abstract finite-grid MILP. It makes
no claim about LP/MILP syntax, native or binary variable support, executable
discovery, solver options, or solution extraction.

## 1. Official semantics and center-relative cutter

For each target cell `p` and cutter center position `v`, the official
semantics are cell-overlap semantics:

1. The target is represented by a set `R` of unit grid cells.
2. The cutter is represented by a set `C` of unit grid cells.
3. The identified cutter center is a coordinate point in or on the cutter
   shape.
4. Translate the cutter by vector `v` after translating its identified center
   to `v`. Equivalently, define the center-relative cutter

   `C0 = {c - cutter_center : c is a cutter cell}`.

At center position `v`, the cutter covers target cell `p` exactly when

`p in v + C0`, equivalently `p-v in C0`.

No point-containment predicate is substituted for this unit-cell predicate.
The first equality is only valid after center-relative offsets have been
constructed. The local verifier confirms this convention:

- `.venv/lib/python3.13/site-packages/cgshop2027_pyutils/schemas/instance.py`
  defines `cutter_center` and requires it to lie in or on the cutter.
- `.venv/lib/python3.13/site-packages/cgshop2027_pyutils/verify.py` translates
  the rasterized cutter by `-cutter_center`, then verifies `q+C0`.
- `.venv/lib/python3.13/site-packages/cgshop2027_pyutils/grid.py` explicitly
  represents a cell `(x,y)` as the closed unit square
  `[x,x+1]×[y,y+1]`.

The official and local semantics use exactly `k` tours. A single-point tour
is stationary and has length zero. Trajectories may leave the lawn and robots
may overlap or collide. The verifier imposes no collision or synchronization
constraint. The objective is `min max_i(length(T_i))`.

## 2. Segment sweep equivalence

Let `C0` be a union of closed unit squares and let `v` move to `v+e` for
`e=(1,0)` or `(0,1)` or their negatives. Define the continuous sweep

`Sweep(C0,v,v+e) = union of v+C0 at every center position along [v,v+e]`.

For a unit square `s=[a,a+1]×[b,b+1]`, translate and sweep it by a unit
horizontal or vertical vector. Every point reached is in

`(v+s) ∪ ((v+e)+s)`.

Conversely, each point in either endpoint translation is reached at an
endpoint. Therefore

`(v+s)+[0,e] = (v+s) ∪ ((v+e)+s)`.

Taking unions over all unit squares in `C0` gives

`Sweep(v,v+e) = (v+C0) ∪ ((v+e)+C0)`.

It follows that coverage during a unit segment is entirely determined by
coverage at its two integer endpoint positions. Subdividing an integer
axis-parallel segment into unit grid moves preserves coverage by induction:
all endpoint positions in the subdivision are included, and no continuous
interior point adds a unit-cell coverage not already added by a neighboring
endpoint.

The verifier's `dilate_segments` function implements the same conclusion.
Its route evaluator includes the closing edge by rolling the listed points
to the first point. Boundary contact conventions are uniform: a cell is
represented by `[x,x+1]×[y,y+1]`, and endpoint unions are computed by unit
cell placement. This proves equivalence for the official discrete semantics.

Thus:

- A vertex-only coverage model is sufficient if and only if every route edge
  is expanded into unit grid edges and every endpoint visited vertex is
  represented by `y`.
- It is not sufficient to retain only the original corner list while
  pretending the edge contributes no intermediate coverage.
- The candidate MILP uses `y` on unit-edge endpoints and `x` on all unit
  arcs, so it is in the sufficient formulation.

For every target cell `p`, the exact incidence set is

`Cover(p) = {v in Z^2 : p-v in C0}`.

The coverage row

`sum_{i=1..k} sum_{v in Q, p-v in C0} y_iv >= 1`

is exactly:

`there exists a robot i and a visited grid position v for i such that p in v+C0`.

It is neither weaker nor stronger than the official sweep predicate.

## 3. Finite center domain

Let:

- `rx-, rx+`, `ry-, ry+` be the target-cell coordinate minima and maxima;
- `cx-, cx+`, `cy-, cy+` be the center-relative cutter-cell coordinate minima
  and maxima.

If `p=v+c` with `p in R` and `c in C0`, then coordinate-wise

`rx- - cx+ <= v_x <= rx+ - cx-`

and

`ry- - cy+ <= v_y <= ry+ - cy-`.

Therefore every center position that can cover at least one target cell
belongs to

`Q = ([rx- - cx+, rx+ - cx-] × [ry- - cy+, ry+ - cy-]) ∩ Z^2`.

Conversely, every point outside `Q` may not cover a target cell, but the
first inclusion already proves one required direction.

For the converse reduction, take a feasible official route and represent all
of its edges as walks on unit grid arcs. Coordinate-wise clamp every vertex
to `Q`. If a unit position is in `Q`, it remains unchanged. If it is outside
`Q`, it cannot cover a target cell.

For a unit horizontal edge, the x coordinates of its two endpoints differ by
at most one and y is constant. Clamping x independently gives two x values
whose difference is at most one. The same argument holds vertically. Thus
every projected unit edge is another unit edge, a stationary edge, or an
edge on a boundary of `Q`. It cannot create a non-axis-parallel segment.

For each original edge length, the Manhattan distance between projected
endpoints is no greater than the original distance, because coordinate-wise
clamping is monotone and 1-Lipschitz. Total route length and makespan do not
increase.

Coverage of useful positions is unchanged: no center position in `Q` that
can cover a target cell is altered. Positions outside `Q` cover no target
cell and are removed only after decomposition. The projected sequence is
closed because clamping every vertex preserves the closed adjacency relation.
Immediate duplicates introduced by clamping are removed. Removing such
duplicates neither disconnects the route nor changes coverage. If the whole
walk collapses to one point, that is exactly a stationary tour.

Therefore the optimum over unrestricted integer center trajectories equals
the optimum over center trajectories restricted to `Q`:

- restriction cannot exclude a feasible optimum;
- projection gives a restricted feasible route no longer than the original;
- therefore no unrestricted route can have a smaller maximum length.

The finite dimensions and arc count are:

`Nx = (rx+ - rx-) + (cx+ - cx-) + 1`,

`Ny = (ry+ - ry-) + (cy+ - cy-) + 1`,

`N = Nx Ny`,

`A = 2((Nx-1)Ny + Nx(Ny-1))`.

## 4. Eulerian route reconstruction

### 4.1 Root and Euler balance

For each robot, `sum_v r_iv=1` selects one root and `r_iv<=y_iv` makes it
visited. Thus every robot, including a stationary robot, has a valid root.

The balance

`sum(out x) - sum(in x)=0`

means a directed multigraph with indegree equal to outdegree at every vertex.
At every vertex, a closed directed walk can be continued whenever it arrives.

The sign convention is consistent with a directed Euler circuit:

- flow conservation is not confused with arc balance;
- multiplicity balance counts traversals at a vertex;
- endpoint incidence uses `tail` and `head` consistently.

### 4.2 Active-arc and visited-vertex constraints

For `U>0`,

`w<=x` and `x<=Uw`

give:

- `x=0 => w=0`;
- `x>=1 => w=1`.

Because `x` is integral, `w=1` is exact for positive multiplicity. The endpoint
constraints link every active arc to visited tail/head vertices.

The row

`y_iv <= r_iv + sum incident w_ia`

gives exactly two cases:

- if `v` is the root, it may be visited with no incident active arc;
- if `v` is a non-root visited vertex, at least one incident active arc must
  exist.

This prevents unsupported visited vertices while allowing the one-vertex,
zero-arc stationary tour.

### 4.3 Root-supply linearization

Let `S_i=sum_v y_iv`. Since y is binary and one root is visited, `1<=S_i<=N`.

For fixed root binary `r_iv`:

- `r_iv=1` forces `s_iv<=S_i` and `s_iv>=S_i`, hence `s_iv=S_i`;
- `r_iv=0` gives `s_iv<=0`, so nonnegativity forces `s_iv=0`.

The third row is redundant in the second case because `S_i-N<=0`. It is still
needed to make the exact product envelope. All other lower bounds are
automatic. `s_iv` may be continuous because the exact values are integers
forced by these constraints.

### 4.4 Rooted flow and strong connectivity

The conservation equation is

`sum_in f - sum_out f = y - s`.

At the root:

`y-s=1-S<=0`.

This means net outgoing flow is `S-1`; in the convention `sum_in-sum_out`,
the root therefore supplies `S-1` units. At each non-root visited vertex:

`y-s=1`.

This vertex consumes one unit. Unvisited vertices consume and supply zero.

With `0<=f<= (N-1)w`, positive flow only occurs on active arcs. A unit-flow
decomposition of the feasible flow gives a directed path in the active-arc
support from the root to every non-root visited vertex. Thus every visited
vertex is reachable from the root.

At every vertex with positive multiplicity, directed Euler balance holds.
All active arcs have visited endpoints. Consider the active support. Its
edges belong to balance components. Every visited vertex is root-reachable
through active edges. If an active balanced component were not reached from
the root, it would contain a visited vertex outside the root component, and
the flow demand of that vertex would need a positive directed path from the
root to it, a contradiction. Therefore the support is a single root-reaching
Eulerian component and all used arcs belong to it.

A finite directed balanced strongly connected component has an Euler circuit.
The Euler theorem applies to the multigraph with `x_ia` copies of arc `a`.
Following this circuit gives one closed route, traversing every multiplicity
and only active arcs. Repeated arcs are allowed and repeated traversal of the
same vertex is allowed.

The converse is direct:

- subdivide a legal closed route;
- set `y=1` at every visited vertex;
- set `r=1` at the start vertex;
- set `x` to traversal multiplicities;
- set `w=1` on positive arcs;
- set flow on a directed spanning arborescence from the root to every other
  visited vertex.

The arborescence has at most `N-1` flow units on an arc, satisfying the
capacity. The unit walk's directed support is closed and balanced.

For one visited vertex and no arcs:

- `S=1`, `s_root=1`;
- all flow and balance demands are zero;
- the one-point tour is valid and has length zero.

No extra constraint can turn this stationary case into an active tour.

## 5. Makespan equivalence

Every directed unit grid arc has length one. Every traversal copy in `x_ia`
contributes one unit of length:

`ell_i = sum_a x_ia`.

The Euler circuit reconstructed above is closed, so it includes the closing
edge and repeated traversals. It has exactly length `ell_i`.

Conversely, every legal integer-coordinate rectilinear closed tour subdivides
into unit grid arcs. Setting `x` to the traversal multiplicity reconstructs
the same route and `ell_i` equals its official Manhattan length.

For `k` robots,

`ell_i<=L` for every robot implies `L>=max_i ell_i`. Minimizing `L` gives
`L=max_i ell_i` at an optimum. It is not a sum-objective. All `ell_i` are
integers, so a continuous `L` still has integer optimal value.

Exactly `k` roots are selected. A robot with no coverage duties may remain
stationary and contributes length zero. A stationary robot is not disallowed;
it is a valid one-point root tour. No coverage constraint forces robot
activity beyond target coverage.

## 6. Finite multiplicity bound

Let `m=|R|`. Choose a fixed cutter offset `c0 in C0`. For each target cell
`p`, set `q_p=p-c0`. Then `q_p+C0` contains `p`.

Assign these anchors to robot one in an arbitrary order. Connect consecutive
anchors horizontally and then vertically, and connect the last anchor back
to the first. Every horizontal and vertical leg lies in the rectangular
domain `Q`, because the rectangle is convex and contains both endpoints.
The remaining `k-1` robots use stationary one-point tours.

For `m>=1`, each individual leg is bounded by

`D=(Nx-1)+(Ny-1)=Nx+Ny-2`.

There are `m` legs in the cyclic route, so

`U_safe=mD`

is a legal upper bound on the constructed tour's length. This construction
visits the listed `q_p` anchor positions and their connecting grid walks,
so it covers every target cell under the exact offset predicate.

Edge cases:

- `m=1`: one robot may visit `q_p` and use the one-point stationary tour;
  the closing leg has length zero and `U_safe=D`, but the actual route
  bound can be zero. The general bound `U_safe=D` is still valid. It is not
  mandatory that a safe bound equal the constructed optimum.
- `D=0`: `Nx=Ny=1`, so `Q` has one position and `m` target cells must all
  share that same relative placement. The construction is stationary and
  route length is zero. Set `U_safe=0`.

For any solution constrained to makespan at most `U_safe`, total unit-arc
traversals for robot i are at most `U_safe`. Each individual directed arc
multiplicity is therefore at most `U_safe`:

`0<=x_ia<=ell_i<=U_safe`.

This bound is theoretical and independent of heuristics or incumbents. The
bound is also independent of actual instance size in a way that may be loose,
but it is valid. An independently verified incumbent may replace it with a
smaller value only if that incumbent is already official-feasible and its
recomputed makespan is valid.

## 7. Binary multiplicity encoding

For `U>0`, define

`B=ceil(log2(U+1))`.

Since `2^B>=U+1`,

`2^B-1 >= U`.

Introduce `z_iab in {0,1}` and encode

`x_ia=sum_{b=0}^{B-1} 2^b z_iab`.

The bits represent every integer from zero through `2^B-1`. Enforce

`x_ia<=U`,

and keep

`w_ia<=x_ia`,

`x_ia<=Uw_ia`.

The upper bound `x<=U` is required if `2^B-1>U`; it ensures no encoded value
between `U+1` and `2^B-1` is accepted. The activation row links `w=1` exactly
to positive encoded multiplicity and `w=0` exactly to zero.

For `U=0`, set

`x_ia=0`,

`w_ia=0`

for every directed arc. No bit variables are needed.

## 8. Required proof matrix

| Obligation | Formal statement | Proof/counterexample | Assumptions/dependencies | Conclusion | Report section |
|---|---|---|---|---|---|
| A. Official semantics and coverage predicate | `p` is covered at center `v` iff `p-v in C0`; exactly `k` closed tours; objective is maximum length | Unit-cell rasterization and cutter-center-relative translation verified from the official instance/schema/verifier; no collisions | Official verifier semantics and nonempty valid instance | **PROVED** | Sections 1–2 |
| B. Continuous segment to discrete vertex coverage | Every target cell swept by an axis-parallel segment is covered at an integer visited endpoint/position | Unit square moves satisfy `(v+C0)∪((v+e)+C0)`; subdivision and union preserves coverage | Integer lattice and unit-cell representation | **PROVED** | Section 2 |
| C. Finite center-domain equivalence | Every covering center is in `Q`; coordinate projection preserves coverage and cannot increase length | Coordinate extrema prove inclusion; coordinate-wise clamping maps unit routes into `Q` and is 1-Lipschitz per coordinate | Closed integer rectilinear route; no extra movement constraint | **PROVED** | Section 3 |
| D. Euler multigraph of closed tours | Directed balance plus integral multiplicity encodes closed Euler circuits | Degree balance is Euler balance; unit-edge multiplicity reconstructs a circuit; legal route yields multiplicities and vice versa | Four-neighbor directed arcs only; integer multiplicities | **PROVED** | Section 4 |
| E. Rooted connectivity and Euler connectedness | Root flow reaches every visited vertex; balance plus reachability makes all used arcs one Euler component | Flow decomposition supplies a root-to-demand path; all visited endpoints are linked; no separate demand-free active component can exist | Exact `s=S r` linearization; `N-1` flow capacity | **PROVED** | Sections 4.2–4.4 |
| F. Makespan objective equivalence | `ell_i=sum_a x_ia` equals closed tour length and minimizing `L` minimizes the maximum | Unit arcs have unit length; Euler circuit is closed; `ell_i<=L` gives `L>=max ell_i` | Exactly `k` robots; no sum objective | **PROVED** | Section 5 |
| G. Finite upper bound and variable encoding | `U_safe=mD` is feasible and bounds all arcs; binary bits encode `[0,U]` exactly | Candidate route construction covers all target anchors; every individual arc is at most total tour length; bit upper bound restricts unused encodings | `m=|R|`, valid target/cutter, integer arithmetic exact | **PROVED** | Sections 6–7 |

## 9. Final mathematical judgment

No actual mathematical contradiction or counterexample invalidates the
finite-grid rooted-flow MILP under the verified official discrete semantics.
The previous Phase-02 report proves the same core conclusions A–G; this
addendum supplies the explicit reconciliation and proof matrix requested in
this prompt.

**MATHEMATICAL AUDIT: PASS**

**KONT COMPATIBILITY: DEFERRED TO PROMPT 04**
