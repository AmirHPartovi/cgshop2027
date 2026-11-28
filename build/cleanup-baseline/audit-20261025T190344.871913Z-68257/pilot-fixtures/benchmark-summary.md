# Benchmark summary

- Trial records: 90
- Instances: 5
- Algorithms / policies observed: 15
- Instances with at least one valid candidate: 5

Quality ranking is lexicographic: feasible-solution rate, then geometric mean ratio to the best validated feasible result per instance, then median makespan. Invalid outputs are never scored. A timeout with a validated incumbent is feasible for quality and remains a timeout in reliability metrics. Missing measurements are omitted from that metric and reported with denominators in `report-metadata.json`.

The best feasible value is an experiment-relative reference, not an optimum. Certified-optimum comparisons are separate and are included only when the input trial record explicitly carries a valid `optimality_certified` reference.

| Rank | Algorithm ID | Feasible | Valid / attempted | Ratio instances | Median / mean / GM ratio to best feasible | Worst / p95 ratio | Median makespan | Certified optima | Exact agreements |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | hybrid | 1.000 | 10 / 10 | 4 | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 | 6.0 | 0 | 0 |
| 2 | lns | 1.000 | 10 / 10 | 4 | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 | 6.0 | 0 | 0 |
| 3 | local | 1.000 | 10 / 10 | 4 | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 | 6.0 | 0 | 0 |
| 4 | ilp | 1.000 | 5 / 5 | 4 | 1.0000 / 1.0132 / 1.0129 | 1.0526 / 1.0447 | 6.0 | 0 | 0 |
| 5 | partition | 1.000 | 5 / 5 | 4 | 1.0000 / 1.0132 / 1.0129 | 1.0526 / 1.0447 | 6.0 | 0 | 0 |
| 6 | connected-growth | 1.000 | 5 / 5 | 4 | 1.0000 / 1.0179 / 1.0174 | 1.0714 / 1.0607 | 6.0 | 0 | 0 |
| 7 | region-partition | 1.000 | 5 / 5 | 4 | 1.0000 / 1.0263 / 1.0253 | 1.1053 / 1.0895 | 6.0 | 0 | 0 |
| 8 | frederickson | 1.000 | 5 / 5 | 4 | 1.0357 / 1.1012 / 1.0933 | 1.3333 / 1.2940 | 8.0 | 0 | 0 |
| 9 | balanced-greedy | 1.000 | 5 / 5 | 4 | 1.1767 / 1.1717 / 1.1654 | 1.3333 / 1.3149 | 8.0 | 0 | 0 |
| 10 | mstc | 1.000 | 5 / 5 | 4 | 1.5000 / 1.4079 / 1.3842 | 1.6316 / 1.6118 | 6.0 | 0 | 0 |
| 11 | strip | 1.000 | 5 / 5 | 4 | 1.5357 / 1.4126 / 1.3890 | 1.5789 / 1.5778 | 6.0 | 0 | 0 |
| 12 | tsp-cov | 1.000 | 5 / 5 | 4 | 1.4881 / 1.4414 / 1.4071 | 1.7895 / 1.7675 | 8.0 | 0 | 0 |
| 13 | boustrophedon | 1.000 | 5 / 5 | 4 | 1.7162 / 1.6081 / 1.5572 | 2.0000 / 1.9684 | 12.0 | 0 | 0 |
| 14 | anchor-cover | 1.000 | 5 / 5 | 4 | 1.9762 / 2.0210 / 1.9692 | 2.6316 / 2.5797 | 10.0 | 0 | 0 |
| 15 | stc | 1.000 | 5 / 5 | 4 | 2.5595 / 2.4311 / 2.3457 | 3.1053 / 3.0573 | 14.0 | 0 | 0 |

## Deterministic, randomized, and policy runs

| Run type | Valid / attempted | Feasible rate | Ratio instances | Median ratio | Mean ratio | Geometric mean ratio |
| --- | --- | --- | --- | --- | --- | --- |
| deterministic | 60 / 60 | 1.0 | 4 | 1.0 | 1.0 | 1.0 |
| randomized | 30 / 30 | 1.0 | 4 | 1.0 | 1.0 | 1.0 |
| policy | 0 / 0 | null | 0 | null | null | null |

## Runtime and resource ranking

These are separate metrics, not a composite score. Runtime and memory rankings order only algorithms with valid solutions by their median resource use on valid trials; all-attempt resource medians and timeout rates remain visible alongside the ranks.

| Algorithm ID | Valid / attempted | Feasible rate | Median valid wall (s) | Mean valid wall (s) | Median valid CPU (s) | Median valid peak RSS (bytes) | All-attempt median wall (s) | Timeout rate | Valid / wall second |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| balanced-greedy | 5 / 5 | 1.0 | 0.07202624999990803 | 0.07652690000031726 | 0.0 | 2293760.0 | 0.07202624999990803 | 0.0 | 13.067300517802947 |
| hybrid | 10 / 10 | 1.0 | 0.07271881250017032 | 0.07380770010004198 | 0.0 | 2760704.0 | 0.07271881250017032 | 0.0 | 13.548721862956832 |
| local | 10 / 10 | 1.0 | 0.07299827099996037 | 0.07417405849992065 | 0.0 | 2646016.0 | 0.07299827099996037 | 0.0 | 13.481802401321612 |
| partition | 5 / 5 | 1.0 | 0.07312608299980639 | 0.07346328340008768 | 0.0 | null | 0.07312608299980639 | 0.0 | 13.61224211221148 |
| anchor-cover | 5 / 5 | 1.0 | 0.07320954199985863 | 0.07248980839995056 | 0.0 | null | 0.07320954199985863 | 0.0 | 13.79504266975938 |
| frederickson | 5 / 5 | 1.0 | 0.07341620799979864 | 0.07336539979987719 | 0.0 | 2359296.0 | 0.07341620799979864 | 0.0 | 13.630403469861196 |
| connected-growth | 5 / 5 | 1.0 | 0.07349100000010367 | 0.07488719160010078 | 0.0 | 2523136.0 | 0.07349100000010367 | 0.0 | 13.353418370126919 |
| region-partition | 5 / 5 | 1.0 | 0.0741994589998285 | 0.07637183340011688 | 0.0 | null | 0.0741994589998285 | 0.0 | 13.093832575171222 |
| boustrophedon | 5 / 5 | 1.0 | 0.07425291700019443 | 0.07490774999987479 | 0.0 | 2179072.0 | 0.07425291700019443 | 0.0 | 13.349753530197763 |
| ilp | 5 / 5 | 1.0 | 0.07496791699941241 | 0.07668240839993815 | 0.01 | 2899968.0 | 0.07496791699941241 | 0.0 | 13.040800632975511 |
| strip | 5 / 5 | 1.0 | 0.07524204200035456 | 0.07679419159994723 | 0.0 | 2244608.0 | 0.07524204200035456 | 0.0 | 13.021818176163823 |
| tsp-cov | 5 / 5 | 1.0 | 0.07547220900050888 | 0.07458931660021335 | 0.0 | null | 0.07547220900050888 | 0.0 | 13.40674570541835 |
| lns | 10 / 10 | 1.0 | 0.07624431249996633 | 0.08006823730001997 | 0.0 | 2760704.0 | 0.07624431249996633 | 0.0 | 12.48934700851408 |
| stc | 5 / 5 | 1.0 | 0.07775620800020988 | 0.0765570495999782 | 0.0 | 2285568.0 | 0.07775620800020988 | 0.0 | 13.062154370174223 |
| mstc | 5 / 5 | 1.0 | 0.08022179100044013 | 0.0787314162005714 | 0.0 | 2375680.0 | 0.08022179100044013 | 0.0 | 12.701410037544102 |

## Quality versus runtime and memory

See `quality-vs-runtime.svg`, `quality-vs-memory.svg`, and `runtime-distribution.svg` (median and interquartile/range boxes). Points include only validated feasible trial records. Resource distributions include all attempts with available measurements.

## Per-tier and scalability views

Tier reports are generated for LIGHT, MEDIUM, HEAVY, and UNKNOWN. Scalability plots use recorded `estimated_anchor_count` when present; otherwise size-by-tier summaries remain the only supported view. Instance tiers are workload classifications, not quality guarantees.

## Missing and optimality data

- Certified optimum comparisons available: 0.
- Optimality-gap plot: generated only if a trial record provides a certified optimum or mathematically validated lower-bound gap.
- No invalid or missing solution is assigned a makespan of zero.
