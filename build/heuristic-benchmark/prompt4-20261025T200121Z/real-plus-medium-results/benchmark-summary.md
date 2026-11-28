# Benchmark summary

- Trial records: 4
- Instances: 4
- Algorithms / policies observed: 1
- Instances with at least one valid candidate: 3

Quality ranking is lexicographic: feasible-solution rate, then geometric mean ratio to the best validated feasible result per instance, then median makespan. Invalid outputs are never scored. A timeout with a validated incumbent is feasible for quality and remains a timeout in reliability metrics. Missing measurements are omitted from that metric and reported with denominators in `report-metadata.json`.

The best feasible value is an experiment-relative reference, not an optimum. Certified-optimum comparisons are separate and are included only when the input trial record explicitly carries a valid `optimality_certified` reference.

| Rank | Algorithm ID | Feasible | Valid / attempted | Ratio instances | Median / mean / GM ratio to best feasible | Worst / p95 ratio | Median makespan | Certified optima | Exact agreements |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | hybrid | 0.750 | 3 / 4 | 3 | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 | 61484.0 | 0 | 0 |

## Deterministic, randomized, and policy runs

| Run type | Valid / attempted | Feasible rate | Ratio instances | Median ratio | Mean ratio | Geometric mean ratio |
| --- | --- | --- | --- | --- | --- | --- |
| deterministic | 0 / 0 | null | 0 | null | null | null |
| randomized | 3 / 4 | 0.75 | 3 | 1.0 | 1.0 | 1.0 |
| policy | 0 / 0 | null | 0 | null | null | null |

## Runtime and resource ranking

These are separate metrics, not a composite score. Runtime and memory rankings order only algorithms with valid solutions by their median resource use on valid trials; all-attempt resource medians and timeout rates remain visible alongside the ranks.

| Algorithm ID | Valid / attempted | Feasible rate | Median valid wall (s) | Mean valid wall (s) | Median valid CPU (s) | Median valid peak RSS (bytes) | All-attempt median wall (s) | Timeout rate | Valid / wall second |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hybrid | 3 / 4 | 0.75 | 2.6887257500002306 | 2.1395121666664636 | 2.4 | 32161792.0 | 3.1330928335000863 | 0.25 | 0.18221164071229287 |

## Quality versus runtime and memory

See `quality-vs-runtime.svg`, `quality-vs-memory.svg`, and `runtime-distribution.svg` (median and interquartile/range boxes). Points include only validated feasible trial records. Resource distributions include all attempts with available measurements.

## Per-tier and scalability views

Tier reports are generated for LIGHT, MEDIUM, HEAVY, and UNKNOWN. Scalability plots use recorded `estimated_anchor_count` when present; otherwise size-by-tier summaries remain the only supported view. Instance tiers are workload classifications, not quality guarantees.

## Missing and optimality data

- Certified optimum comparisons available: 0.
- Optimality-gap plot: generated only if a trial record provides a certified optimum or mathematically validated lower-bound gap.
- No invalid or missing solution is assigned a makespan of zero.
