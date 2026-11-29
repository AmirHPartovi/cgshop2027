# A5-03 Experimental Protocol Freeze

## Scope
This is a protocol only. No optimization model is constructed and no solver is invoked.

## Baseline
- Execution HEAD: 06bd8db7cd1606439c183ad10a9212fd9f1a7a83
- A4 provenance baseline: 2c293ce87ea9141644c4346e45ec18418fc8336f
- A5-02 run: 20261129T061000Z-68a1f39d

## Numerical repetition
Model construction: 3 fresh-process repetitions per authorized cell. Extend to exactly 5 if CV>10% or max/min>1.20. After 5, if CV>15% or max/min>1.30, label UNSTABLE.

Solver: deterministic configuration uses one thread, fixed seed 20261129, 3 fresh-process runs. Stochastic configuration uses 5 fresh-process runs with seeds 101,211,307,401,503 and applies the same seed set to both formulations. Seed-uncontrolled configurations must be labeled as such.

## Stability reporting
For each cell retain raw observations and report median, min, max, MAD, CV when meaningful, valid/failed/timed-out/resource-terminated counts. CV=std(sample)/absolute(mean); for near-zero measurements report ratio caveats. Never remove outliers.

## Resource policy
Use 300 seconds external wall-clock limit per solver invocation. Memory cap = min(0.50*physical_memory,0.75*available_memory_at_experiment_start). Process-RSS monitoring must be validated before pilot execution. Infrastructure failures may be retried once with original failure retained.

## H3
Layer A: all 250 canonical instances, algebraic ratios and B relationships. Layer B: within-instance general/binary paired comparison only after both exact implementations exist.

## H6
Compare identical instances and settings only after formulation equivalence, independent verification, solver availability/license, and resource controls are established.

## Blocking conditions
Tier 0 must not execute until exact formulations are implemented and validated, KONT/license availability is usable, resource monitoring is proven, and independent solution verification is defined.
