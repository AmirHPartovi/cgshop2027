# Heuristic benchmark preflight

- Run ID: `20261025T175150.001814Z`
- Branch: `main`
- HEAD: `f43b30f986f5ac1e87e6b561aa2f7c60f3d3f665`
- Working tree at start: see the preserved status output below.
- Machine: macOS, 8 logical CPUs, 16 GiB physical memory.
- Build: Release; C++ compiler path `/usr/bin/c++`; configured KONT executable is not selected by this heuristic-only run.
- Python: `.venv/bin/python` 3.13.0; `cgshop2027-pyutils` 0.2.0.
- Manifest: `build/cgshop2027-study/instance-classification-20261025T174630.291637Z-21537/instance-manifest.tsv` (250 unique UIDs; LIGHT 83, MEDIUM 83, HEAVY 84; all 250 hashes match).
- Algorithms: strip, partition, local, anchor-cover, balanced-greedy, boustrophedon, stc, tsp-cov, frederickson, mstc, region-partition, connected-growth, lns, hybrid.
- Randomized repetitions: 2 for local, lns, hybrid; seeds 2027 and 2028.
- Deterministic repetitions: 1 each.
- Planned trials: 4,250 (250 × (11 deterministic + 3 randomized × 2)).
- Bounds: 10 seconds per trial, 2,048 MiB per process tree, 2 concurrent benchmark jobs, 1 solver thread each.
- Hybrid exact portfolio: `ilp` removed; exact solving disabled; no IP-KONT trials are selected.
- Official validation: disabled per the existing benchmark config; C++ internal solution validation is retained.
- Output overwrite: disabled; source instances are read-only.

## Initial `git status --short`

```
 M README.md
 M docs/architecture/repository-map.md
 M scripts/benchmark.py
 M scripts/summarize_benchmark.py
 M tests/CMakeLists.txt
 M tests/test_benchmark_cli.py
 M tests/test_benchmark_reports.py
?? docs/cgshop-pyutils-dependency.md
?? requirements-cgshop.txt
?? scripts/classify_contest_instances.py
?? tests/test_contest_instance_classification.py
?? tests/test_pyutils_compat.py
```

