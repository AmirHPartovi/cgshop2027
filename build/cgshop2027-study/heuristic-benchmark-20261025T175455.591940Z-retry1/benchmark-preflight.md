# Heuristic benchmark preflight

- Run ID: `20261025T175455.591940Z-retry1`
- Branch: `main`
- HEAD: `f43b30f986f5ac1e87e6b561aa2f7c60f3d3f665`
- Machine: macOS, 8 logical CPUs, 16 GiB physical memory.
- Build: Release; C++ compiler `/usr/bin/c++`; KONT is configured but excluded.
- Python: `.venv/bin/python` 3.13.0; `cgshop2027-pyutils` 0.2.0.
- Manifest: `build/cgshop2027-study/instance-classification-20261025T174630.291637Z-21537/instance-manifest.tsv`; 250 unique UIDs, LIGHT 83 / MEDIUM 83 / HEAVY 84; all recorded hashes match.
- Algorithms: strip, partition, local, anchor-cover, balanced-greedy, boustrophedon, stc, tsp-cov, frederickson, mstc, region-partition, connected-growth, lns, hybrid.
- Repetitions: 1 for 11 deterministic IDs; 2 for local, lns, hybrid (seeds 2027 and 2028).
- Planned trials: 4,250.
- Solver limits: 10 seconds/trial, 2,048 MiB process-tree RSS, 2 jobs, 1 thread per solver.
- C++ input preflight: up to 300 seconds per input, independently bounded at 2,048 MiB. The initial 30-second default preflight was insufficient for one valid 708k-cell input; no trials started in that attempt.
- Hybrid portfolio excludes ilp; exact solving disabled. Official verifier disabled for this broad sweep; the C++ solver validates its produced candidates internally.
- Output overwrite disabled; run-specific config and unique output path.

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

