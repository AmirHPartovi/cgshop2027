# Benchmark summary

- Trial records: 54
- Instances: 3
- Algorithms / policies observed: 15
- Instances with at least one valid candidate: 2

Quality ranking is lexicographic: feasible-solution rate, then geometric mean ratio to the best validated feasible result per instance, then median makespan. Invalid outputs are never scored. A timeout with a validated incumbent is feasible for quality and remains a timeout in reliability metrics. Missing measurements are omitted from that metric and reported with denominators in `report-metadata.json`.

The best feasible value is an experiment-relative reference, not an optimum. Certified-optimum comparisons are separate and are included only when the input trial record explicitly carries a valid `optimality_certified` reference.

| Rank | Algorithm ID | Feasible | Valid / attempted | Ratio instances | Median / mean / GM ratio to best feasible | Worst / p95 ratio | Median makespan | Certified optima | Exact agreements |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | balanced-greedy | 0.667 | 2 / 3 | 2 | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 | 41956.0 | 0 | 0 |
| 2 | anchor-cover | 0.667 | 2 / 3 | 2 | 1.0426 / 1.0426 / 1.0418 | 1.0853 / 1.0810 | 42474.0 | 0 | 0 |
| 3 | connected-growth | 0.667 | 2 / 3 | 2 | 1.0426 / 1.0426 / 1.0418 | 1.0853 / 1.0810 | 42474.0 | 0 | 0 |
| 4 | hybrid | 0.667 | 4 / 6 | 2 | 1.0426 / 1.0426 / 1.0418 | 1.0853 / 1.0810 | 42474.0 | 0 | 0 |
| 5 | ilp | 0.667 | 2 / 3 | 2 | 1.0426 / 1.0426 / 1.0418 | 1.0853 / 1.0810 | 42474.0 | 0 | 0 |
| 6 | local | 0.667 | 4 / 6 | 2 | 1.0426 / 1.0426 / 1.0418 | 1.0853 / 1.0810 | 42474.0 | 0 | 0 |
| 7 | partition | 0.667 | 2 / 3 | 2 | 1.0426 / 1.0426 / 1.0418 | 1.0853 / 1.0810 | 42474.0 | 0 | 0 |
| 8 | region-partition | 0.667 | 2 / 3 | 2 | 1.1179 / 1.1179 / 1.1174 | 1.1514 / 1.1481 | 45904.0 | 0 | 0 |
| 9 | frederickson | 0.667 | 2 / 3 | 2 | 1.1465 / 1.1465 / 1.1465 | 1.1514 / 1.1509 | 47958.0 | 0 | 0 |
| 10 | lns | 0.667 | 4 / 6 | 2 | 1.1465 / 1.1465 / 1.1465 | 1.1514 / 1.1509 | 47958.0 | 0 | 0 |
| 11 | mstc | 0.667 | 2 / 3 | 2 | 1.8899 / 1.8899 / 1.8899 | 1.8935 / 1.8931 | 79399.0 | 0 | 0 |
| 12 | boustrophedon | 0.667 | 2 / 3 | 2 | 2.2719 / 2.2719 / 1.9764 | 3.3924 / 3.2804 | 128717.0 | 0 | 0 |
| 13 | tsp-cov | 0.667 | 2 / 3 | 2 | 2.2719 / 2.2719 / 1.9764 | 3.3924 / 3.2804 | 128717.0 | 0 | 0 |
| 14 | strip | 0.667 | 2 / 3 | 2 | 2.0452 / 2.0452 / 2.0442 | 2.1096 / 2.1032 | 83888.0 | 0 | 0 |
| 15 | stc | 0.667 | 2 / 3 | 2 | 3.6608 / 3.6608 / 3.2020 | 5.4351 / 5.2577 | 206473.0 | 0 | 0 |

## Deterministic, randomized, and policy runs

| Run type | Valid / attempted | Feasible rate | Ratio instances | Median ratio | Mean ratio | Geometric mean ratio |
| --- | --- | --- | --- | --- | --- | --- |
| deterministic | 24 / 36 | 0.6666666666666666 | 2 | 1.0 | 1.0 | 1.0 |
| randomized | 12 / 18 | 0.6666666666666666 | 2 | 1.0426267281105992 | 1.0426267281105992 | 1.0417549885751438 |
| policy | 0 / 0 | null | 0 | null | null | null |

## Runtime and resource ranking

These are separate metrics, not a composite score. Runtime and memory rankings order only algorithms with valid solutions by their median resource use on valid trials; all-attempt resource medians and timeout rates remain visible alongside the ranks.

| Algorithm ID | Valid / attempted | Feasible rate | Median valid wall (s) | Mean valid wall (s) | Median valid CPU (s) | Median valid peak RSS (bytes) | All-attempt median wall (s) | Timeout rate | Valid / wall second |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| boustrophedon | 2 / 3 | 0.6666666666666666 | 0.45692125050027244 | 0.45692125050027244 | 0.365 | 18153472.0 | 0.8416973339999458 | 0.3333333333333333 | 0.18253062233382336 |
| region-partition | 2 / 3 | 0.6666666666666666 | 0.5417058960001668 | 0.5417058960001668 | 0.355 | 18604032.0 | 1.0104781669997465 | 0.3333333333333333 | 0.17997529478048788 |
| partition | 2 / 3 | 0.6666666666666666 | 0.6019183539997357 | 0.6019183539997357 | 0.525 | 19193856.0 | 1.130204582999795 | 0.3333333333333333 | 0.17724108912885914 |
| frederickson | 2 / 3 | 0.6666666666666666 | 0.6162476039999092 | 0.6162476039999092 | 0.45 | 26378240.0 | 1.1552897079991453 | 0.3333333333333333 | 0.17747826808713027 |
| tsp-cov | 2 / 3 | 0.6666666666666666 | 0.662317124999845 | 0.662317124999845 | 0.405 | 18522112.0 | 1.245137916999738 | 0.3333333333333333 | 0.17621774622403485 |
| ilp | 2 / 3 | 0.6666666666666666 | 0.8406839169997511 | 0.8406839169997511 | 0.6 | 23240704.0 | 0.8406839169997511 | 0.0 | 1.189507708876862 |
| mstc | 2 / 3 | 0.6666666666666666 | 0.8549054585000704 | 0.8549054585000704 | 0.66 | 25354240.0 | 0.8549054585000704 | 0.0 | 1.169719984891075 |
| strip | 2 / 3 | 0.6666666666666666 | 0.8802887500005454 | 0.8802887500005454 | 0.78 | 19251200.0 | 0.8802887500005454 | 0.0 | 1.1359908893523636 |
| stc | 2 / 3 | 0.6666666666666666 | 0.8906961039997441 | 0.8906961039997441 | 0.62 | 24182784.0 | 1.7067686669997784 | 0.3333333333333333 | 0.16874894308265698 |
| lns | 4 / 6 | 0.6666666666666666 | 0.9502492295000593 | 0.9735540524998214 | 0.68 | 26861568.0 | 1.798729479499798 | 0.3333333333333333 | 0.16661315288232173 |
| local | 4 / 6 | 0.6666666666666666 | 1.2590767500000766 | 1.3078700730000037 | 1.0899999999999999 | 21135360.0 | 2.5436163960002887 | 0.3333333333333333 | 0.1844978630218372 |
| balanced-greedy | 2 / 3 | 0.6666666666666666 | 4.816393874999903 | 4.816393874999903 | 4.085 | 19677184.0 | 9.412121999999727 | 0.6666666666666666 | 0.10142088247603144 |
| anchor-cover | 2 / 3 | 0.6666666666666666 | 8.711562104000222 | 8.711562104000222 | 7.62 | 20381696.0 | 9.346795250000469 | 1.0 | 0.07278038123309695 |
| connected-growth | 2 / 3 | 0.6666666666666666 | 8.799878083499607 | 8.799878083499607 | 7.220000000000001 | 29204480.0 | 9.495484124999166 | 1.0 | 0.072372777810771 |
| hybrid | 4 / 6 | 0.6666666666666666 | 8.836221583499992 | 8.820611030999999 | 7.234999999999999 | 34217984.0 | 9.483866125000532 | 0.8333333333333334 | 0.08824438020933888 |

## Quality versus runtime and memory

See `quality-vs-runtime.svg`, `quality-vs-memory.svg`, and `runtime-distribution.svg` (median and interquartile/range boxes). Points include only validated feasible trial records. Resource distributions include all attempts with available measurements.

## Per-tier and scalability views

Tier reports are generated for LIGHT, MEDIUM, HEAVY, and UNKNOWN. Scalability plots use recorded `estimated_anchor_count` when present; otherwise size-by-tier summaries remain the only supported view. Instance tiers are workload classifications, not quality guarantees.

## Missing and optimality data

- Certified optimum comparisons available: 0.
- Optimality-gap plot: generated only if a trial record provides a certified optimum or mathematically validated lower-bound gap.
- No invalid or missing solution is assigned a makespan of zero.
