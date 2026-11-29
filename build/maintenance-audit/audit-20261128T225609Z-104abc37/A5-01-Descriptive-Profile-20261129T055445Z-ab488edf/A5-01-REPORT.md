# A5-01 Reproducible Descriptive and Structural Profile

- Run ID: `20261129T055445Z-ab488edf`
- Status: **PASS**
- Repository baseline: branch `main`, HEAD `2c293ce87ea9141644c4346e45ec18418fc8336f`
- Canonical source: `/Users/amirpartovi/Desktop/Codes/cgshop2027/build/maintenance-audit/audit-20261128T225609Z-104abc37/A4-Controlled-Full-Census-20261129T012646Z-411e8632/aggregate/records.jsonl`
- Source SHA-256: `2a06776d2c83c6edb1073a1bde0a2c22db4a5635c37cecb60b77592e17ff90e6`
- A4 aggregate run ID: `8a3ee41422c5408680f907950cac5256`
- Analysis interval: `2026-11-29T02:29:49.645819+00:00` to `2026-11-29T02:29:52.487674+00:00`

## 1. Objective and scope

This report is a census-only structural analysis of the 250 validated A4 schema-v2 records. It does not build or execute MILPs, run a solver or KONT, or estimate solver hardness or runtime.

## 2. Canonical source and provenance

The source is the aggregate records JSONL and its aggregate manifest. The manifest is COMPLETE, schema version 2, and declares 250 unique selected files. Source identities and A4 scope were validated without reparsing official instances. A4 limitations are preserved: the aggregate manifest is self-excluded from its own contemporaneous integrity inventory; Batch 81 attempt 001 is absent from its primary ledger but attempt 002 is accepted with retry evidence; and `cgshop2027-pyutils` reports distribution `0.2.0` while module `__version__` is `0.1.0`.

## 3. Feature dictionary and identities

The exact field dictionary is `A5-01-DATA-DICTIONARY.tsv`. Quantities use exact integer values for counts. N is Nx*Ny, A=2*((Nx-1)*Ny+Nx*(Ny-1)), D=(Nx-1)+(Ny-1), U=M*D, B=U.bit_length(), I_per_robot=M*P, and I_total=k*M*P. These are derived identities, not empirical findings.

## 4. Dataset-level descriptive statistics

- Records: **250**; robots k=1/2/3: **85/83/82**.
- Median M: **103422**; maximum M: **8748612**.
- Median P: **84**; maximum P: **5184**.
- Median N: **309217**; maximum N: **33720835**.
- Maximum A: **134860004**.
- Median I_total: **15738688**; maximum I_total: **136058413824**.
- B range: **21-37**.
- Square grids: **2**; non-square grids: **248**; aspect ratio at least 2: **27**.

The distributions are strongly heavy-tailed on M, P, N, coverage incidence, and formulation counts. Descriptive TSV rows include median, MAD, type-7 quartiles, p90, coefficient of variation, and skewness.

## 5. Geometric structure

Nearly all center grids are non-square. Aspect ratio is derived from grid width and height and should not be interpreted as physical occupancy density. N and A are tightly coupled by rectangular-grid geometry.

## 6. Formulation comparison

- General aggregate variables/rows/nonzeros: **19,380,773,346 / 35,063,975,850 / 781,818,860,274**.
- Binary aggregate variables/rows/nonzeros: **190,340,686,858 / 40,231,693,406 / 1,812,746,058,902**.
- Aggregate binary/general ratios: variables **9.8211**, rows **1.1474**, nonzeros **2.3186**.
- Binary expansion exceeds general in variables/rows/nonzeros for **250 / 250 / 250** instances.

These are model-size aggregates and ratios, not memory measurements or measured runtime behavior.

## 7. Constraint-family decomposition

- General coverage rows/fraction: 177,606,740 / 0.005065.
- General coverage nonzeros/fraction: 674,579,561,173 / 0.862834.
- Binary coverage nonzeros/fraction: 674,579,561,173 / 0.372131.

Full family totals and maxima are in `A5-01-CONSTRAINT-FAMILY-AGGREGATES.tsv`. Coverage dominates general nonzeros by construction and high incidence; binary-expanded arc, Euler, upper-bound, and multiplicity-dependent families create additional nonzeros.

## 8. Correlation and dependencies

- N vs A_formula: Spearman 1.000000; log10 Pearson 1.000000.
- general_rows vs binary_rows: Spearman 0.999997; log10 Pearson 1.000000.
- general_variables vs binary_rows: Spearman 0.999987; log10 Pearson 0.999998.
- general_variables vs general_rows: Spearman 0.999982; log10 Pearson 0.999998.
- general_rows vs binary_variables: Spearman 0.999866; log10 Pearson 0.999956.
- binary_variables vs binary_rows: Spearman 0.999856; log10 Pearson 0.999954.
- general_variables vs binary_variables: Spearman 0.999829; log10 Pearson 0.999938.
- I_per_robot vs I_coverage_total: Spearman 0.997949; log10 Pearson 0.997791.

Correlations involving N/A, kMP, and model counts are partly determined by formulas. Spearman used average ranks for ties; Pearson used log10 strictly positive values. No causal interpretation is asserted.

## 9. Structural outliers

15 log-IQR metric/instance outliers were emitted. Outlier names and thresholds are in `A5-01-OUTLIERS.tsv`; they are structural extremes, not hardness labels.

## 10. Pareto fronts

- (N, I_coverage_total): **4** nondominated instances; examples: iso14835_5525k_3d5.instance.json, octa2104_8486k_3l8.instance.json, srpg133_3600k_3d12.instance.json, euronight0070000_8749k_3s12.instance.json.
- (general_variables, general_nonzeros): **4** nondominated instances; examples: iso14835_5525k_3d5.instance.json, octa2104_8486k_3l8.instance.json, srpg133_3600k_3d12.instance.json, euronight0070000_8749k_3s12.instance.json.
- (binary_variables, binary_nonzeros): **3** nondominated instances; examples: iso14835_5525k_3d5.instance.json, octa2104_8486k_3l8.instance.json, euronight0070000_8749k_3s12.instance.json.
- (general_variables, general_rows): **1** nondominated instances; examples: iso14835_5525k_3d5.instance.json.
- (binary_variables, binary_rows): **1** nondominated instances; examples: iso14835_5525k_3d5.instance.json.

The Pareto direction is maximization in both objectives. Ties and duplicate coordinates are retained.

## 11. Preliminary cohorts

Six separate reproducible axes are provided in `A5-01-PRELIMINARY-COHORTS.tsv`: grid/flow dominated, coverage-incidence dominated, binary-expansion sensitive, mixed high-scale, moderate controls, and geometric-shape diversity. Cohorts may overlap.

## 12. Matched-pair candidates

24 top candidate pairs across five axes are listed in `A5-01-PRELIMINARY-COHORTS.tsv`. Only pairs satisfying the stated thresholds are included; remaining confounders are preserved explicitly.

## 13. Candidate experimental questions

A later A5-02 or solver phase could test whether a controlled change in I_total is associated with behavior for matched N, whether grid shape matters for similar model size, or whether B changes correlate with binary expansion for otherwise similar N and I_total. Any such experiment requires measured solver evidence.

## 14. Distinct structural extremes

- Maximum general nonzeros: `euronight0070000_8749k_3s12.instance.json`.
- Maximum general variables: `iso14835_5525k_3d5.instance.json`.
- Maximum general rows: `iso14835_5525k_3d5.instance.json`.
These are separate maxima and are not merged into a single ranking.

## 15. Limitations and interpretation boundaries

No runtime, memory, or difficulty inference is made. Aggregate and per-instance ratios differ and are kept separate. Mathematical identities are not empirical discoveries. Correlation is not causation. Cohort thresholds are exploratory and not benchmark-selection claims.

## 16. Reproduction

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m unittest discover -s build/maintenance-audit/audit-20261128T225609Z-104abc37/A5-01-Descriptive-Profile-20261129T055445Z-ab488edf/tests -p 'test_analysis.py' -v
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B /Users/amirpartovi/Desktop/Codes/cgshop2027/build/maintenance-audit/audit-20261128T225609Z-104abc37/A5-01-Descriptive-Profile-20261129T055445Z-ab488edf/analysis/analyze_census.py --run-dir /Users/amirpartovi/Desktop/Codes/cgshop2027/build/maintenance-audit/audit-20261128T225609Z-104abc37/A5-01-Descriptive-Profile-20261129T055445Z-ab488edf
```

## 17. Integrity and tests

- New-analysis test exit status: **0**.
- Figures generated: **15**.
- The aggregate JSONL, manifest, A4 reports, roster, and protected A1/A2/A3/A4 inputs were not rewritten.
- Final Git cleanliness and diff checks are performed after output hashing.

