# A3-Pilot — Independent Instance Census Validation

## Objective and scope

This bounded pilot independently validated the maintained schema-v2 census pipeline on **four** official instances. It tested source selection and identity, exact raw-geometry values, A1 general-integer and binary-expanded model sizes, reconciliation, deterministic report generation, and preservation of pre-existing A0/A1/A2 artifacts. It did **not** run the full 250-instance census, attempt any of the 18 historically unresolved instances, or execute a solver/optimization workflow.

**Outcome: PASS for the four selected instances and checks described below.** This does not claim that the full official collection has been validated.

## Local starting state and preservation

- Repository: `/Users/amirpartovi/Desktop/Codes/cgshop2027`
- Branch: `main`
- Actual preflight HEAD: `1fddbddfb799953f07d2b208d4684760e12340fe`
- The supplied expected A2-R1.1 starting HEAD, `c95351f67c2023486758f95c4f12d5ffb41636e5`, was the actual parent of local HEAD. The local commit therefore represented the expected A2-R1.1 state; it was not silently assumed to equal the supplied commit.
- Preflight had a clean index and no tracked worktree changes. The final index and tracked worktree remain clean. Only the permitted A3 verifier/test source files and this run's audit outputs are new.
- The expected A2-R1.1 implementation and audit artifacts, A0 inventory, and protected A2-R1 artifacts were present and readable.
- A frozen 3,755-path protection baseline was rehashed after execution: **0 mismatches**. It covers the A0/A2 evidence and A2-R1.1 implementation/audit paths. The A2 manifest's own documented self-excluded row was protected by the separately frozen manifest hash.
- Required A1 SHA-256 values remained byte-identical:
  - `tools/instance_census/model_counts.py`: `f408f06796951cfb59195324cdefdb65c53545ae0145f224bdfffb7cc0362da9`
  - `tests/test_instance_census_model_counts.py`: `4604f2ccee362782b51d87218e5a097a0396360deed03bbecdac4d12c8422c93`

## Environment and candidate selection

All Python execution used `.venv/bin/python`, version **3.13.0**. Installed distribution metadata reports `cgshop2027-pyutils==0.2.0`, while the imported module reports `0.1.0`. This discrepancy was recorded, not altered; no package was installed or changed.

The canonical official input root is `data/instances`, with 250 official basenames. Candidate nomination used the repository's existing official inventory and the 232 completed historical geometry rows only where each historical source hash matched the official raw-file hash. Those rows were selection metadata, never a correctness oracle. No hash-verified completed row supplied a verified `A=0` candidate. The 18 instruction-listed unresolved names were excluded; none is in the pilot list.

Selection metadata was frozen in `A3-PILOT-SELECTION.tsv` before census execution. Each selected file was verified as a regular, non-symlink file inside the canonical root; size and SHA-256 matched the official inventory. Roles were: smallest hash-matched target-cell count; lower median of 232 hash-matched candidates; largest candidate under `M,P<=250000`, `N<=500000`, `A<=2000000`; and structural diversity via a 466×78 center domain and 21 cutter offsets. The last is a shape observation, not a complexity claim.

| Role | Official basename | Bytes | Raw SHA-256 | `k` | `M` | `P` | `Nx×Ny` | `N` | `A` |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|
| Small | `iso4763_6282_1x3.instance.json` | 11,632 | `925fa87e384824abbd563df35b3c93c035c861b2b2b518f1add4c6682d3cc102` | 1 | 6,282 | 9 | 186×199 | 37,014 | 147,286 |
| Middle-scale | `iso3713_104k_2p5.instance.json` | 22,889 | `e682e725ca25768288d8f470168ae11986b15d87ab7d89b66cf43c24e23fc8` | 2 | 103,736 | 84 | 583×541 | 315,403 | 1,259,364 |
| Largest within cap | `bva2144_231k_2d5.instance.json` | 6,437 | `8cf980f736af7e318b1d84764b2ac24f15d74aa734cbeb02285af632f36fcbe6` | 2 | 231,276 | 84 | 857×413 | 353,941 | 1,413,224 |
| Structural diversity | `xqd4966_18k_1p5.instance.json` | 2,962 | `19d08dcc43f16d73d28a972958df3d432dabb41f79955eda93678cf3b1eb762c` | 1 | 18,473 | 21 | 466×78 | 36,348 | 144,304 |

### Resource guard

The largest candidate's dimensions were below the frozen cap and its 231,276 target cells were 2.31× the 100,000-region-coordinate A2-R1.1 synthetic benchmark. Linear scaling of that benchmark's **11,481,692-byte Python-traced allocation peak** gives an approximate 26.6 MB, below the conservative 100 MB private-memory planning budget. The benchmark is not complete process RSS, the scaling is an estimate, and actual peak RSS was **not measured**. Instances were processed sequentially. The largest selected input completed without a resource failure.

## Production data flow and field mapping

The maintained flow opens one explicitly selected raw JSON file, parses it with `cgshop2027_pyutils.io.read_instance`, rasterizes `region_to_cover` with `cgshop2027_pyutils.grid.rasterize`, rasterizes the cutter ring with `rasterize_ring`, and translates cutter cells by the negative `cutter_center`. The production geometry layer summarizes unique integer cells and inclusive bounds, derives the rectangular center-domain bounds and integer-grid dimensions, then calls the unchanged A1 `count_model_sizes(k, M, P, Nx, Ny)`. The schema-v2 record stores those geometry fields, source identity, and typed model totals/family rows/nonzeros. Census writes a selected-source manifest and JSONL; read-only reconciliation validates the selected roster, source hashes, record schema/consistency, and fresh A1 counts; the deterministic report builder consumes reconciled pilot records only.

| Raw input / parser result | Independent raw computation | Schema-v2 field(s) | A1 contract |
|---|---|---|---|
| `region_to_cover` polygon | Official rasterizer's unique integer cells; cardinality and inclusive `(xmin,ymin,xmax,ymax)` | `M`, `region_bounds` | `M` is target count |
| Cutter ring and `cutter_center` | Official ring rasterizer; translate every cell by `(-center_x,-center_y)`; unique offsets, cardinality, inclusive bounds | `P`, `cutter_relative_bounds` | `P` is cutter-offset count |
| Region and translated cutter extrema | `qx=[rx_min-cx_max, rx_max-cx_min]`, `qy=[ry_min-cy_max, ry_max-cy_min]`; endpoints inclusive | `center_domain_bounds`, `Nx`, `Ny` | Grid dimensions are A1 inputs |
| Integer center grid | `Nx*Ny`; enumerate right/up undirected neighbor edges, then count both directed arcs | `N`, `A_formula` | `N=Nx*Ny`; `A=2*((Nx-1)*Ny+Nx*(Ny-1))` |
| Center-grid dimensions | Manhattan diameter `D=(Nx-1)+(Ny-1)`; `U=M*D`; `B=bit_length(U)` | `D`, `U`, `B` | Derived bounds and binary digit count |
| Parser `number_of_cutters` | Positive integer robot count | `robots` | `k` |
| Target/offset pairs | Each target has one candidate per unique offset: `I=M*P` per robot; total `k*I`; extrema and target counts independently checked | `I_per_robot`, `I_coverage_total`, `coverage_min/max`, `targets_fewest/most` | `I` validates incidence; coverage rows have `k*I` coefficients |
| `U` and its `B`-bit representation | Check whether largest code `2^B-1` exceeds positive `U` | `model.binary_upper_bound_required` | A1's `E` condition; if true, add binary-encoding upper-bound rows |

`A_formula` is the number of directed arcs, not undirected grid edges. A1 does not accept `N`, `A`, `B`, or `E` as independent inputs: it derives `N`, directed `A`, `D`, `U`, and `B` from `Nx,Ny,M`, and derives `E` from `U,B`. Records preserve these redundant quantities for validation.

## Independent raw-geometry verification

The pilot-only verifier opens each original raw file itself and calls the official parser/rasterizers directly. Its expected values are computed without `load_instance_geometry`, `derive_geometry`, `_CoordinateSummary`, `build_record`, or the production census path. It independently constructs the translated cutter-cell set, region/cutter cardinalities and inclusive bounds, center-domain bounds and dimensions, grid vertex/arc quantities, incidence values, and coverage summaries; it then compares all tested record fields as exact integers/strings/lists. No floating-point geometric comparison or tolerance was used.

**Result: 80 comparisons, 0 mismatches.** For every selected input, the raw source hash and size matched pre-execution and post-execution measurements and the record's source identity. The official rasterizers yielded zero duplicate coordinate observations for region and cutter in these four inputs (eight observations total); tests also exercise set-deduplication semantics. The full field-by-field expected/recorded values and convention notes are in `A3-PILOT-RAW-REPARSE.tsv`.

| Instance | Region bounds | Translated cutter bounds | Center-domain bounds | `N` | `A` | Result |
|---|---|---|---|---:|---:|---|
| `iso4763_6282_1x3.instance.json` | `[1,0,184,196]` | `[-1,-1,1,1]` | `[0,-1,185,197]` | 37,014 | 147,286 | Exact |
| `iso3713_104k_2p5.instance.json` | `[0,2,573,533]` | `[-4,-4,5,5]` | `[-5,-3,577,537]` | 315,403 | 1,259,364 | Exact |
| `bva2144_231k_2d5.instance.json` | `[0,0,847,403]` | `[-4,-4,5,5]` | `[-5,-5,851,407]` | 353,941 | 1,413,224 | Exact |
| `xqd4966_18k_1p5.instance.json` | `[0,0,461,73]` | `[-2,-2,2,2]` | `[-2,-2,463,75]` | 36,348 | 144,304 | Exact |

Negative coordinates are preserved; bounds are `[xmin,ymin,xmax,ymax]` with both ends inclusive. Empty sets are rejected by the production geometry contract; singleton sets are valid. Independent tests cover negative coordinates, duplicate coordinates/set semantics, empty and singleton degenerate fixtures, missing fields, wrong schema/source identity, source hash/size mismatch, and a corrupted geometry field. The official pilot did not contain an `A=0` case, so that is not claimed as an official validation; the singleton synthetic fixture exercises zero arcs and the intended omission of empty Euler rows.

## Independent A1 structural model-count verification

The unchanged A1 counter consumes `k,M,P,Nx,Ny`. The verifier independently enumerates center-grid vertices and right/up edges (with two directed arcs per undirected edge), streams the actual variable-family and sparse-row contributions, and compares general-integer and binary-expanded representations. It does not construct a sparse matrix or use A1's closed-form results as its expected structural totals. Structural accounting includes coverage and visited support, both endpoint incidences, root selection/linking, Euler balance, activation, root-supply linearization and explicit `S[i]` variables/definition rows, flow conservation/capacity, makespan, and conditional binary upper-bound families. Empty Euler families are omitted for `A=0`.

**Result: 304 exact A1/structural/serialized comparisons, 0 mismatches.** The 64 family-breakdown checks also reconcile by variable type. All four selected instances completed the independent structural count; none was marked NOT RUN. Per-instance parameters, variable-family counts, each row-family row/nonzero comparison, binary-bound condition, and totals are in `A3-PILOT-MODEL-COUNTS.tsv`.

The historical symbol `E` denotes whether a binary upper-bound family is required; A1 derives it as `U>0 and 2^B-1>U`. It is not a raw parser field. The explicit root-supply aggregate adds `k` continuous variables and `k` definition rows with `k*(N+1)` nonzeros; variable bounds are not counted as rows. These were included in the independent structural counts.

## Census, reconciliation, and report outcomes

- **Census execution:** PASS, exit 0; exactly the four basenames in the frozen names file; manifest status `COMPLETE`; four records; 0.866 s measured elapsed time. The selection hash and names-file hash were recorded. Each source size/hash matched before and after processing.
- **Independent raw geometry:** PASS, 80 exact comparisons, no mismatches.
- **A1 structural model counts:** PASS, 304 exact comparisons, no mismatches.
- **Reconciliation:** PASS, exit 0; `validated 4 records` for census run `f78bc621873a43069d6f2f6c6de1b0e4`.
- **Deterministic report generation:** PASS, exit 0; `census/validated-report.md` was generated after reconciliation and contains only the four pilot records, not historical Phase-03 rows.

The reconciled report's general-integer totals are 541,958/994,432/3,386,323 for the structural-diversity case; 552,902/1,001,813/3,115,612 for the small case; 9,448,605/17,113,024/69,708,118 for the middle-scale case; and 10,602,993/19,318,696/97,522,218 for the largest case (variables/rows/nonzeros). Binary-expanded totals are respectively 3,860,950/1,138,736/23,444,579; 3,645,908/1,149,099/21,820,934; 74,935,533/19,631,752/465,148,414; and 89,743,537/22,145,144/575,191,930. The deterministic rankings are preserved in `census/validated-report.md`.

## Commands and test outcomes

The exact argument vectors, working directory, interpreter version, exit status, stdout/stderr, and elapsed durations are preserved in `logs/`. Core commands were:

```text
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m tools.instance_census.census --data-dir data/instances --names-file <this run>/selected_names.txt --output-dir <this run>/census
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m tools.instance_census.a3_pilot_audit <this run>/census --data-dir data/instances --output-dir <this run>
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m tools.instance_census.reconcile <this run>/census --data-dir data/instances
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m tools.instance_census.build_report <this run>/census --data-dir data/instances --output <this run>/census/validated-report.md
```

Placeholders above abbreviate the exact path; full commands are in the command JSON files under `logs/`. Validation used `.venv/bin/python` exclusively: the A1 counter suite passed **10 tests**, existing A2 geometry/records/pipeline suites passed **32 tests**, and the A3 independent-audit suite passed **8 tests**. In-memory syntax compilation passed for both new Python files. `ruff`, `mypy`, `pyright`, and `pyre` were unavailable; none was installed. AST inspection confirmed no prohibited production geometry/census helper imports or calls in independent expected-value computation. No dependency manifest or environment file changed, and no new third-party dependency was introduced.

## Artifacts, limitations, and final result

This run contains the frozen selection, `selected_names.txt`, the pre-run protection baseline, field-by-field raw-reparse TSV, model-count TSV, test matrix, run manifest, integrity manifest, and this report. `census/` contains the maintained `run_manifest.json`, four-record `records.jsonl`, and reconciled report. `logs/` contains exact commands, source hashes/sizes, stdout/stderr, statuses, timings, and validation results. No raw instance files were copied. The integrity manifest hashes the protection set and A3 deliverables; its own self-hash is explicitly excluded.

The pilot covers four inputs, not all 250. No verified official degenerate `A=0` candidate was identified from hash-matched historical metadata; no full-roster content scan was performed. The large-instance memory guard was an estimate based on traced allocation, not measured RSS. Static analysis was unavailable. The package/module version discrepancy remains unresolved by design. These limitations bound the conclusion to the selected inputs.

No production census code, A1 code, dependency, solver configuration, historical build artifact, tracked file, Git index entry, or commit was modified. Only the two authorized pilot verifier/test source files and new audit-run outputs were added.
