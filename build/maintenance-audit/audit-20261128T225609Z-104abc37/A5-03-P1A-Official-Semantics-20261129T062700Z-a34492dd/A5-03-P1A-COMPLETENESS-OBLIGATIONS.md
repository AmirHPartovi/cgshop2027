# A5-03-P1A Completeness Obligations

## Integer-lattice competition solutions

The existing derivation appears complete for every feasible official solution restricted to integer turning points:

1. The finite center domain Q contains every position that can cover at least one target cell.
2. Every official integer rectilinear edge can be subdivided into unit grid arcs.
3. Subdivision preserves length and swept coverage.
4. The Euler balance and rooted flow variables can represent the traversed multigraph.
5. The coverage row is exactly the incidence of target cells and visited center positions.
6. The theoretical upper bound U=mD bounds all arc multiplicities.

## Restriction

The official problem notes that arbitrary rational turning points could improve the optimum for multiple cutters. The competition imposes integer-coordinate turning points. The rooted-flow graph is complete for that restriction, not for an unrestricted rational-coordinate problem.

## Completeness proof status

The existing phase02 addendum proves the projection and route representation obligations A-G for the verified official semantics. It is therefore a bounded abstract completeness proof under the integer-lattice restriction.

## Remaining implementation checks

Completeness does not prove that a future model builder emitted all rows correctly or that a solver decoded x/w/f/y/r/S exactly. Independent exhaustive and official-verifier tests are required after implementation.
