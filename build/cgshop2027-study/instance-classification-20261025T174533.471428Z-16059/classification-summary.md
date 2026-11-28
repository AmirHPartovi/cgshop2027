# Contest instance classification

- Run ID: `20261025T174533.471428Z-16059`
- Source collection: `data/instances`
- Classification complete: **true**
- Classified instances: **250**
- Malformed, duplicate, or integrity errors: **0**
- Method: `relative_workload`
- Version: `cgshop-contest-relative-workload-v1`

## Tier counts

| Tier | Instances |
| --- | ---: |
| LIGHT | 83 |
| MEDIUM | 83 |
| HEAVY | 84 |

## Ordering and cut points

Instances are ordered by estimated raster point tests, then estimated coverage candidate pairs, followed by the deterministic secondary features listed in `profile.json`; `instance_uid` is the final tie-breaker. Groups use indices `[0, floor(n/3))`, `[floor(n/3), floor(2n/3))`, and `[floor(2n/3), n)`.

These are relative workload tiers derived from geometric estimates; they do not guarantee runtime or memory behavior.

- LIGHT → MEDIUM cut: `{"first_in_upper_tier": {"boundary_vertices": 2506, "estimated_anchor_count": 61266, "estimated_coverage_candidate_pairs": 306330, "estimated_ip_kont_columns_upper_bound": 241, "estimated_ip_kont_constraints_upper_bound": 242, "estimated_ip_kont_variables_upper_bound": 241, "estimated_raster_point_tests": 200510072, "file_bytes": 23032, "instance_uid": "xua3937_61k_1l3", "number_of_cutters": 1}, "last_in_lower_tier": {"boundary_vertices": 3464, "estimated_anchor_count": 25646, "estimated_coverage_candidate_pairs": 128230, "estimated_ip_kont_columns_upper_bound": 241, "estimated_ip_kont_constraints_upper_bound": 242, "estimated_ip_kont_variables_upper_bound": 241, "estimated_raster_point_tests": 197853288, "file_bytes": 24768, "instance_uid": "srpg22373_26k_1p3", "number_of_cutters": 1}}`
- MEDIUM → HEAVY cut: `{"first_in_upper_tier": {"boundary_vertices": 4016, "estimated_anchor_count": 102780, "estimated_coverage_candidate_pairs": 16855920, "estimated_ip_kont_columns_upper_bound": 506, "estimated_ip_kont_constraints_upper_bound": 508, "estimated_ip_kont_variables_upper_bound": 1012, "estimated_raster_point_tests": 1572842304, "file_bytes": 31900, "instance_uid": "smo64431_103k_2l9", "number_of_cutters": 2}, "last_in_lower_tier": {"boundary_vertices": 4016, "estimated_anchor_count": 102780, "estimated_coverage_candidate_pairs": 8633520, "estimated_ip_kont_columns_upper_bound": 506, "estimated_ip_kont_constraints_upper_bound": 508, "estimated_ip_kont_variables_upper_bound": 1012, "estimated_raster_point_tests": 1572842304, "file_bytes": 31808, "instance_uid": "smo64431_103k_2x5", "number_of_cutters": 2}}`

## Input issues

None.

## Artifacts

- `instance-manifest.tsv`
- `profile.json`
- `tiers/LIGHT.txt`, `tiers/MEDIUM.txt`, `tiers/HEAVY.txt`
