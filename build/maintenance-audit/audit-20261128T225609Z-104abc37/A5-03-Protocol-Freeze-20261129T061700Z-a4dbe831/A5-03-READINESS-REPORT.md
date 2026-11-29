# A5-03-P0 Readiness Report

## Final classification: BLOCKED

The A5-02 structural results and upstream provenance pass integrity, but the controlled experiment prerequisites are not established:

1. The exact general-integer and binary-expanded rooted-flow implementations are absent.
2. The existing `ilp`/IP-KONT path is explicitly a vertical-column assignment surrogate, not an exact formulation.
3. KONT executable initialization fails and license usability is not established.
4. No exact second solver implementation is installed or licensed.
5. Memory monitoring/termination has not been validated.
6. Independent solution verification and exported model support are not established for both formulations.

## Tier 0 freeze
Five Tier 0 instances are frozen:
- fry33203_11k_1p4.instance.json
- ics39603_9468_1l5.instance.json
- pjh17845_13k_1s4.instance.json
- xia16928_10k_1p4.instance.json
- xib32892_14k_1s4.instance.json

The matrix contains ten instance/formulation cells and separately labels construction and solver stages. Both formulations are marked NOT_IMPLEMENTED and NOT_AUTHORIZED.

## H3/H6
H3 is resolved into algebraic Layer A over 250 instances and within-instance Layer B only after implementation. MP-B remains zero and is not relaxed. H6 remains identical-instance, paired-by-formulation, and blocked until equivalence and independent solution verification are established.

## Authorization gate
Do not run Tier 0 until exact implementations, KONT/license usability or another usable solver, process RSS enforcement, and independent verification exist.
