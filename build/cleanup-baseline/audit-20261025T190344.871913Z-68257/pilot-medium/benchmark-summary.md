# Benchmark summary

- Trial records: 18
- Instances: 1
- Algorithms / policies observed: 15
- Instances with at least one valid candidate: 1

Quality ranking is lexicographic: feasible-solution rate, then geometric mean ratio to the best validated feasible result per instance, then median makespan. Invalid outputs are never scored. A timeout with a validated incumbent is feasible for quality and remains a timeout in reliability metrics. Missing measurements are omitted from that metric and reported with denominators in `report-metadata.json`.

The best feasible value is an experiment-relative reference, not an optimum. Certified-optimum comparisons are separate and are included only when the input trial record explicitly carries a valid `optimality_certified` reference.

| Rank | Algorithm ID | Feasible | Valid / attempted | Ratio instances | Median / mean / GM ratio to best feasible | Worst / p95 ratio | Median makespan | Certified optima | Exact agreements |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | frederickson | 1.000 | 1 / 1 | 1 | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 | 61484.0 | 0 | 0 |
| 2 | lns | 1.000 | 2 / 2 | 1 | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 | 61484.0 | 0 | 0 |
| 3 | region-partition | 1.000 | 1 / 1 | 1 | 1.0030 / 1.0030 / 1.0030 | 1.0030 / 1.0030 | 61670.0 | 0 | 0 |
| 4 | anchor-cover | 1.000 | 1 / 1 | 1 | 1.0223 / 1.0223 / 1.0223 | 1.0223 / 1.0223 | 62854.0 | 0 | 0 |
| 5 | balanced-greedy | 1.000 | 1 / 1 | 1 | 1.0223 / 1.0223 / 1.0223 | 1.0223 / 1.0223 | 62854.0 | 0 | 0 |
| 6 | connected-growth | 1.000 | 1 / 1 | 1 | 1.0223 / 1.0223 / 1.0223 | 1.0223 / 1.0223 | 62854.0 | 0 | 0 |
| 7 | hybrid | 1.000 | 2 / 2 | 1 | 1.0223 / 1.0223 / 1.0223 | 1.0223 / 1.0223 | 62854.0 | 0 | 0 |
| 8 | ilp | 1.000 | 1 / 1 | 1 | 1.0223 / 1.0223 / 1.0223 | 1.0223 / 1.0223 | 62854.0 | 0 | 0 |
| 9 | local | 1.000 | 2 / 2 | 1 | 1.0223 / 1.0223 / 1.0223 | 1.0223 / 1.0223 | 62854.0 | 0 | 0 |
| 10 | partition | 1.000 | 1 / 1 | 1 | 1.0223 / 1.0223 / 1.0223 | 1.0223 / 1.0223 | 62854.0 | 0 | 0 |
| 11 | mstc | 1.000 | 1 / 1 | 1 | 1.5076 / 1.5076 / 1.5076 | 1.5076 / 1.5076 | 92694.0 | 0 | 0 |
| 12 | boustrophedon | 1.000 | 1 / 1 | 1 | 1.9921 / 1.9921 / 1.9921 | 1.9921 / 1.9921 | 122480.0 | 0 | 0 |
| 13 | tsp-cov | 1.000 | 1 / 1 | 1 | 1.9921 / 1.9921 / 1.9921 | 1.9921 / 1.9921 | 122480.0 | 0 | 0 |
| 14 | strip | 1.000 | 1 / 1 | 1 | 2.0244 / 2.0244 / 2.0244 | 2.0244 / 2.0244 | 124470.0 | 0 | 0 |
| 15 | stc | 1.000 | 1 / 1 | 1 | 2.9421 / 2.9421 / 2.9421 | 2.9421 / 2.9421 | 180894.0 | 0 | 0 |

## Deterministic, randomized, and policy runs

| Run type | Valid / attempted | Feasible rate | Ratio instances | Median ratio | Mean ratio | Geometric mean ratio |
| --- | --- | --- | --- | --- | --- | --- |
| deterministic | 12 / 12 | 1.0 | 1 | 1.0 | 1.0 | 1.0 |
| randomized | 6 / 6 | 1.0 | 1 | 1.0 | 1.0 | 1.0 |
| policy | 0 / 0 | null | 0 | null | null | null |

## Runtime and resource ranking

These are separate metrics, not a composite score. Runtime and memory rankings order only algorithms with valid solutions by their median resource use on valid trials; all-attempt resource medians and timeout rates remain visible alongside the ranks.

| Algorithm ID | Valid / attempted | Feasible rate | Median valid wall (s) | Mean valid wall (s) | Median valid CPU (s) | Median valid peak RSS (bytes) | All-attempt median wall (s) | Timeout rate | Valid / wall second |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| partition | 1 / 1 | 1.0 | 0.9372618329998659 | 0.9372618329998659 | 0.82 | 20611072.0 | 0.9372618329998659 | 0.0 | 1.066937716645657 |
| strip | 1 / 1 | 1.0 | 1.026033458000711 | 1.026033458000711 | 0.89 | 21495808.0 | 1.026033458000711 | 0.0 | 0.9746270866727496 |
| region-partition | 1 / 1 | 1.0 | 1.0273980840001968 | 1.0273980840001968 | 0.82 | 17924096.0 | 1.0273980840001968 | 0.0 | 0.9733325529540392 |
| ilp | 1 / 1 | 1.0 | 1.0631482079998023 | 1.0631482079998023 | 0.88 | 22773760.0 | 1.0631482079998023 | 0.0 | 0.940602629506747 |
| boustrophedon | 1 / 1 | 1.0 | 1.1399692499999219 | 1.1399692499999219 | 0.84 | 17760256.0 | 1.1399692499999219 | 0.0 | 0.8772166442209459 |
| mstc | 1 / 1 | 1.0 | 1.2219015420005235 | 1.2219015420005235 | 0.9 | 27443200.0 | 1.2219015420005235 | 0.0 | 0.8183965447516979 |
| stc | 1 / 1 | 1.0 | 1.3694440419994862 | 1.3694440419994862 | 0.91 | 24510464.0 | 1.3694440419994862 | 0.0 | 0.7302233383263536 |
| lns | 2 / 2 | 1.0 | 1.375337916999797 | 1.375337916999797 | 1.23 | 28164096.0 | 1.375337916999797 | 0.0 | 0.7270940382283866 |
| tsp-cov | 1 / 1 | 1.0 | 1.5571170420007547 | 1.5571170420007547 | 0.9 | 20709376.0 | 1.5571170420007547 | 0.0 | 0.6422124818023252 |
| local | 2 / 2 | 1.0 | 1.5698249370002486 | 1.5698249370002486 | 1.46 | 21135360.0 | 1.5698249370002486 | 0.0 | 0.6370137054332203 |
| frederickson | 1 / 1 | 1.0 | 1.6867922499995984 | 1.6867922499995984 | 0.95 | 26968064.0 | 1.6867922499995984 | 0.0 | 0.5928412345979406 |
| connected-growth | 1 / 1 | 1.0 | 8.717227957999967 | 8.717227957999967 | 8.05 | 32555008.0 | 8.717227957999967 | 1.0 | 0.11471536649242732 |
| balanced-greedy | 1 / 1 | 1.0 | 8.741984082999807 | 8.741984082999807 | 8.08 | 20512768.0 | 8.741984082999807 | 1.0 | 0.11439050797915096 |
| hybrid | 2 / 2 | 1.0 | 8.756579063000117 | 8.756579063000117 | 8.205 | 33619968.0 | 8.756579063000117 | 1.0 | 0.11419984822901685 |
| anchor-cover | 1 / 1 | 1.0 | 8.795719958000518 | 8.795719958000518 | 8.14 | 20774912.0 | 8.795719958000518 | 1.0 | 0.11369165966799658 |

## Quality versus runtime and memory

See `quality-vs-runtime.svg`, `quality-vs-memory.svg`, and `runtime-distribution.svg` (median and interquartile/range boxes). Points include only validated feasible trial records. Resource distributions include all attempts with available measurements.

## Per-tier and scalability views

Tier reports are generated for LIGHT, MEDIUM, HEAVY, and UNKNOWN. Scalability plots use recorded `estimated_anchor_count` when present; otherwise size-by-tier summaries remain the only supported view. Instance tiers are workload classifications, not quality guarantees.

## Missing and optimality data

- Certified optimum comparisons available: 0.
- Optimality-gap plot: generated only if a trial record provides a certified optimum or mathematically validated lower-bound gap.
- No invalid or missing solution is assigned a makespan of zero.
