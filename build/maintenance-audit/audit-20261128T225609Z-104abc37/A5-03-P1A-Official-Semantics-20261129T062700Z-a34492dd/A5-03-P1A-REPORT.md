# A5-03-P1A — Official Semantics and Rooted-Flow Crosswalk

## Final classification: PASS_WITH_LIMITATIONS

The official contest semantics and the official verifier behavior are now traceable to organizer-controlled sources. The existing abstract rooted-flow derivation is consistent with the integer-lattice, unit-cell, exactly-k-closed-tour formulation.

The remaining limitation is that no exact rooted-flow production implementation or KONT-backed implementation of that formulation exists. This is outside P1A's source-audit scope but remains an implementation gate for later phases.

## Provenance

- Execution HEAD: `06bd8db7cd1606439c183ad10a9212fd9f1a7a83`
- A4 provenance baseline: `2c293ce87ea9141644c4346e45ec18418fc8336f`
- A4 records SHA-256: `2a06776d2c83c6edb1073a1bde0a2c22db4a5635c37cecb60b77592e17ff90e6`
- A4 manifest SHA-256: `81a135a4f9665056cd9ca6b5836d7f888eb6c7ace1327fa8c9f6b58dd7d19769`

## Authoritative sources

- Competition problem statement: `https://cgshop.ibr.cs.tu-bs.de/competition/cg-shop-2027/problem-description`
- Instance format: `https://cgshop.ibr.cs.tu-bs.de/competition/cg-shop-2027/instance-format`
- Official pyutils repository: `https://github.com/CG-SHOP/pyutils27`
- Pinned commit: `80ce533adc3a09cd90e3bf74666f26a85a8bc367`
- Pinned README, schemas, verifier, grid implementation, and official tests are retained under `official-snapshots/`.

## Pyutils and verifier

The local distribution metadata reports `0.2.0`; the module reports `__version__ = 0.1.0`. The four key installed source files exactly match the pinned commit snapshots by SHA-256.

The verifier:

- Validates instance/solution identity and exact tour count.
- Enforces schema geometry and integer orthogonal tours.
- Includes implicit closing edges.
- Computes Manhattan tour length.
- Computes coverage by unit-edge sweep/dilation.
- Allows stationary cutters, leaving the region, overlap, and no collision constraint.
- Reports coverage feasibility but does not prove objective optimality.

## Crosswalk conclusion

The existing rooted-flow graph model explicitly or derivatively matches:

- Exactly k robots.
- One root per robot.
- Eulerian traversal balance.
- Root-connected visited support.
- Unit-arc and unit-sweep coverage.
- Maximum tour length.
- General-integer multiplicities.
- Exact binary encoding of arc multiplicities.

The principal limitation is that no production model builder currently implements the specification.
