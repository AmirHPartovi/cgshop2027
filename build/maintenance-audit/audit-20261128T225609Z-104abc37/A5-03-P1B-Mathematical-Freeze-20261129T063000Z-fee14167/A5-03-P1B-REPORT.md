# A5-03-P1B Mathematical Freeze

## Final classification: PASS

The project-proposed rooted-flow formulation is frozen for the official integer-lattice CG:SHOP 2027 semantics. The graph/lattice representation, unit-edge coverage, finite domain, Eulerian reconstruction, objective, and binary encoding are mathematically reconciled.

**P2_IMPLEMENTATION_READY = YES**

This YES means the abstract formulation is precise enough for an independent implementation. It does not authorize implementation or solver execution; P2 remains a separate future phase.

## Repository and provenance

- Execution HEAD: `06bd8db7cd1606439c183ad10a9212fd9f1a7a83`
- A4 provenance baseline: `2c293ce87ea9141644c4346e45ec18418fc8336f`
- A4 records SHA-256: `2a06776d2c83c6edb1073a1bde0a2c22db4a5635c37cecb60b77592e17ff90e6`
- A4 manifest SHA-256: `81a135a4f9665056cd9ca6b5836d7f888eb6c7ace1327fa8c9f6b58dd7d19769`

## P1A provenance

- P1A directory: `A5-03-P1A-Official-Semantics-20261129T062700Z-a34492dd`
- P1A final status: `PASS_WITH_LIMITATIONS`
- P1A integrity entries: 24
- Official pyutils commit: `80ce533adc3a09cd90e3bf74666f26a85a8bc367`

## Frozen result

- Graph vertices: finite useful-position rectangle Q on the integer lattice.
- Arcs: both orientations of every four-neighbor unit edge in Q.
- Coverage: each target is covered by a visited center position at which p-v belongs to center-relative cutter C0.
- Unit-edge coverage: exact endpoint union property proves continuous sweep coverage.
- Finite domain: coordinate clipping cannot exclude an optimum or a legal integer-lattice tour.
- Rooted flow: one root per robot, Euler balance, visited support, single-commodity root flow, flow capacities.
- Objective: sum of unit arc multiplicities per robot; minimize maximum.
- Binary encoding: exact unsigned weighted sum over B=U.bit_length() bits; x<=U rejects unused codes.
- A1 accounting: reconciled for arbitrary valid symbolic parameters.
- Official verifier: pinned pyutils is feasibility-only and not an optimality certificate.
