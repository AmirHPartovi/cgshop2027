# Balanced Greedy Recovery Summary

- Expected instances: 166
- Processed instances: 166
- Missing artifacts: 0

## Status counts

- `input_integrity_status`: INPUT_INTEGRITY_PASS=166
- `solution_integrity_status`: SOLUTION_INTEGRITY_PASS=166
- `solution_parse_status`: SOLUTION_PARSE_PASS=166
- `uid_status`: UID_MATCH=166
- `cutter_count_status`: CUTTER_COUNT_MATCH=166
- `provenance_status`: PROVENANCE_PASS=166
- `official_validation_status`: OFFICIAL_VALIDATION_PASS=166
- `trusted_balanced_greedy_status`: TRUSTED_BG_PASS=166
- `figure_status`: FIGURE_GENERATED=166

## Objective and resource distributions

Makespan and route-length distributions include trusted, officially validated outputs only. Runtime and RSS are original solver measurements; RSS is sampled process-tree RSS, not OS peak memory.

```json
{
  "official_pass_route_length_distribution": {
    "count": 288,
    "maximum": 854100.0,
    "mean": 106846.1875,
    "median": 52199.0,
    "minimum": 8174.0,
    "p90": 308559.2,
    "p95": 383665.6
  },
  "original_resource_sample_count_distribution": {
    "count": 166,
    "maximum": 101293.0,
    "mean": 2295.873493975904,
    "median": 34.5,
    "minimum": 1.0,
    "p90": 4672.0,
    "p95": 13749.0
  },
  "trusted_official_makespan_distribution": {
    "count": 166,
    "maximum": 854100.0,
    "mean": 76110.53012048193,
    "median": 31224.0,
    "minimum": 8174.0,
    "p90": 195451.0,
    "p95": 313152.0
  },
  "trusted_official_per_cutter_route_length_distribution": {
    "count": 288,
    "maximum": 854100.0,
    "mean": 106846.1875,
    "median": 52199.0,
    "minimum": 8174.0,
    "p90": 308559.2,
    "p95": 383665.6
  }
}
```

Official validation establishes feasibility only. The Balanced Greedy heuristic results are feasible-not-proven; no optimality certificate is claimed.
