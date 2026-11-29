# A5-03-P1B Completeness Theorem

## Theorem

Every feasible official CG:SHOP 2027 solution restricted to integer-coordinate turning points is representable by the frozen general-integer rooted-flow model with the same objective value.

## Lemma C1 — Unit expansion

Subdivide every listed edge at every integer lattice position. The resulting unit walk has the same Manhattan length and union sweep coverage.

## Lemma C2 — Finite domain

Every cutter position that covers at least one target lies in Q. Coordinate-wise clamp each integer tour position to Q. The map is 1-Lipschitz in each coordinate and preserves unit adjacency, closure, coverage, and target incidence. It cannot increase route length.

## Lemma C3 — Variables

Set y_iv=1 at every unit endpoint reached by robot i. Set r at the first position of each unit-expanded tour. Set x_ia to the traversal multiplicity. Set w=1 on positive x. Set endpoint links and Euler balance. Set ell_i to official closed-tour length.

## Lemma C4 — Root flow

Set S_i=sum y. Set s_i=Sr at the selected root and zero elsewhere. The unit-expanded Euler circuit provides a directed spanning route/flow from the root to every visited vertex. Capacity N-1 is sufficient because at most N-1 unit flow is needed on a spanning arborescence.

## Lemma C5 — Coverage and objective

At each target p, the official tour has an endpoint position v with p-v in C0, so coverage y exists. Every x copy is a unit arc, so ell_i exactly equals official tour length. Since L>=all ell_i and minimization is unconstrained below max, the represented objective is preserved.

## Restriction

The proof is complete for integer-coordinate official solutions, which is the contest's modeled solution class. It does not claim completeness for unrestricted rational turning points. The problem statement permits rational trajectories to be better in principle but imposes integer turning points for the challenge.
