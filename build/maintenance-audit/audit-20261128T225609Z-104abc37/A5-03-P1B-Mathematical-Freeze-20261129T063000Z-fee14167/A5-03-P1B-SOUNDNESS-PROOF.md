# A5-03-P1B Soundness Theorem

## Theorem

Every feasible solution of the frozen rooted-flow model can be transformed into exactly k official integer-lattice CG:SHOP 2027 tours with the same objective value.

## Lemma L1 — Root and assignment

RF-C2 selects one root and requires it visited. Thus exactly k robot indices receive exactly one root and one independent Euler reconstruction domain.

## Lemma L2 — Connectivity

RF-C7-C10 imply S_i visited vertices and s_iv=S_i r_iv. At the root the supply equation has net outgoing flow S_i-1; every non-root visited vertex has unit demand. Positive flow can exist only on used arcs. Flow decomposition gives a directed used-arc path from the root to every visited vertex.

## Lemma L3 — Euler reconstruction

RF-C3 makes indegree equal outdegree for every vertex with positive support. Root reachability makes the used support connected. A finite directed Eulerian multigraph has an Euler circuit containing x_ia copies of every arc. The circuit is closed and includes arc multiplicity copies.

## Lemma L4 — Movement and closure

Each directed arc is a unit grid move, and the Euler circuit returns to the root. Subdividing the circuit produces only integer axis-parallel points and includes the implicit closing edge.

## Lemma L5 — Coverage

RF-C1 plus exact incidence gives at least one visited placement covering every target cell p. Lemma C proves movement sweep is the union of endpoint footprints.

## Lemma L6 — Length and objective

Every arc copy has unit length, so ell_i=sum_a x_ia equals decoded closed-tour length. Ell_i<=L, and minimize L gives L=max_i ell_i.

## Conclusion

Every x/w/y/r/f/s assignment satisfying the model yields k legal decoded tours with coverage and objective equality.
