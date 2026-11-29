# A5-03-P1A Soundness Obligations

Soundness requires every feasible rooted-flow solution to decode to exactly k valid official tours.

## O1 — Unit graph walk

The Euler circuit of the per-robot selected support is a closed walk on directed unit grid arcs. Ignoring arc orientation and listing each tail/head creates a closed axis-parallel integer walk. Splitting no arc further and including the implicit return is valid.

## O2 — Root and stationary case

One root is selected per robot. If S_i=1 and no used arc exists, decode a one-point tour at the root. This has official length zero.

## O3 — Active arcs and visited vertices

w=1 implies positive x and visited tail/head. y=1 non-root vertices require incident used arcs. The rooted flow reaches every visited vertex. Together with Euler balance, every active component belongs to the root-reaching Eulerian support.

## O4 — Official coverage

Each target p is covered if a visited position v satisfies p-v in C0. The unit-edge sweep is union-equal to endpoint positions, so the model's visited endpoints cover exactly the same unit cells as the continuous unit segments.

## O5 — Closure and objective

Euler circuits are closed. The sum of x over unit arcs equals closed Manhattan tour length. The global L constraint gives L>=max_i ell_i and objective minimization gives L=max_i ell_i at optimum.

## O6 — Official feasibility

The decoded route must be checked by the pinned official pyutils verifier. This audit establishes no independent optimum proof, only sound construction under the documented integer-lattice semantics.

The remaining implementation obligation is production model construction and solution decoding. This audit does not claim those implementations exist.
