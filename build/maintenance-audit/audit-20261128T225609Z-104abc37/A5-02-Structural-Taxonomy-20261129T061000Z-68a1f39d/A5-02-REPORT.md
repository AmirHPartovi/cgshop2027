# A5-02 Structural Taxonomy, Matched Comparisons, and Benchmark Portfolio

- Run ID: `20261129T061000Z-68a1f39d`
- Execution HEAD: `06bd8db7cd1606439c183ad10a9212fd9f1a7a83`
- A4 provenance baseline: `2c293ce87ea9141644c4346e45ec18418fc8336f`
- Status: **PASS**
- Analysis interval: `2026-11-29T02:40:03.805502+00:00` to `2026-11-29T02:40:04.006670+00:00`

## Objective and scope

This phase is analytical only. It uses the canonical A4 aggregate and independently recomputed structural features to create a taxonomy, matched-pair inventory, benchmark portfolio, and future experiment protocol. No solver or KONT execution occurred.

## Source verification

- A4 records SHA-256: `2a06776d2c83c6edb1073a1bde0a2c22db4a5635c37cecb60b77592e17ff90e6`
- A4 manifest SHA-256: `81a135a4f9665056cd9ca6b5836d7f888eb6c7ace1327fa8c9f6b58dd7d19769`
- A4 run ID: `8a3ee41422c5408680f907950cac5256`
- A5-01 run ID: `20261129T055445Z-ab488edf`
- A5-01 status: `PASS`
- Records/classified: **250**

The A4 manifest limitations remain preserved: it is self-excluded from contemporaneous integrity inventory, Batch 81 attempt 001 is represented through retry evidence with attempt 002 accepted, and pyutils reports distribution 0.2.0 while module __version__ is 0.1.0.

## Feature contract

The canonical feature definitions and source fields are documented in `A5-02-FEATURES`-equivalent source validation and in `A5-02-STRUCTURAL-TAXONOMY.tsv`. N, A, D, U, B, I_per_robot, and I_total are algebraic identities. M/N is only target-cell-to-center-vertex ratio.

## Structural taxonomy

- `B`: **121** members.
- `C`: **74** members.
- `G`: **75** members.
- `H_anisotropic`: **27** members.
- `H_moderate`: **110** members.
- `H_square`: **113** members.
- `K1`: **85** members.
- `K2`: **83** members.
- `K3`: **82** members.
- `X`: **32** members.

Threshold policy uses type-7 quartiles (linear quantiles), frozen before instance naming. G/C/B use upper-quartile thresholds; H uses aspect <=1.2, 1.2<aspect<2, and >=2; X requires at least two p90 conditions. Categories overlap and are descriptive, not natural clusters or hardness labels.

## Structural extremes

Independent maxima/minima are listed in `A5-02-STRUCTURAL-EXTREMES.tsv`. The largest general-integer nonzero and variable/row extremes remain separate dimensions.

## Matched pairs

- `MP-NI`: **407** qualifying pairs.
- `MP-IN`: **60** qualifying pairs.
- `MP-K`: **9** qualifying pairs.
- `MP-B`: **0** qualifying pairs.
- `MP-S`: **11** qualifying pairs.

Pair rules were applied to every canonical pair with no post-selection threshold relaxation. Full enumeration and the first 10 deterministic ranking candidates per family are present in the TSV.

## Benchmark portfolio

- Total: **16**
- Tier 0: **5**
- Tier 1: **7**
- Tier 2: **4**
- Robot representation k=1/2/3: **7/1/8**

Selection used deterministic coverage of structural roles plus robust log-feature Manhattan/Euclidean-style redundancy reduction. Resource labels describe structural load only and do not estimate memory or runtime.

## Pareto fronts

- Maximization (I_coverage_total, B): **2** nondominated instances.
- Maximization (N, I_coverage_total): **4** nondominated instances.
- Maximization (N, aspect): **8** nondominated instances.
- Maximization (binary_variables, binary_nonzeros): **3** nondominated instances.
- Maximization (general_variables, general_nonzeros): **4** nondominated instances.

## Experimental hypotheses

Six falsifiable hypotheses are in `A5-02-EXPERIMENT-HYPOTHESIS.tsv` or the exact output file `A5-02-EXPERIMENT-HYPOTHESES.tsv`. Algebraic formulation identities are not empirical causal findings.

## Future solver protocol

`A5-02-FUTURE-SOLVER-PROTOCOL.md` specifies A5-03 logging only; no model or solver was executed here.

## Limitations

Optional clustering was not used. No empirical memory multiplier or runtime model exists. Pair and portfolio membership does not imply solver feasibility or hardness. Correlation is not causation.

## Reproduction

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m unittest discover -s /Users/amirpartovi/Desktop/Codes/cgshop2027/build/maintenance-audit/audit-20261128T225609Z-104abc37/A5-02-Structural-Taxonomy-20261129T061000Z-68a1f39d/tests -p 'test_*.py' -v
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B /Users/amirpartovi/Desktop/Codes/cgshop2027/build/maintenance-audit/audit-20261128T225609Z-104abc37/A5-02-Structural-Taxonomy-20261129T061000Z-68a1f39d/analysis/analyze_a5_02.py --run-dir /Users/amirpartovi/Desktop/Codes/cgshop2027/build/maintenance-audit/audit-20261128T225609Z-104abc37/A5-02-Structural-Taxonomy-20261129T061000Z-68a1f39d
```

## Recommendation for A5-03

Execute the Tier 0 feasibility calibration first, then Tier 1 matched controlled comparisons, and only then Tier 2 structural stress candidates under a preregistered, identical two-formulation protocol.

