# A1 legacy model-count formula comparison

## Scope and evidence

This comparison reads the six Phase-03 scripts and the existing Phase-03 records. It does not execute, alter, or regenerate any legacy script or output. The new counter was checked against two selected existing rows (`ics39603_9468_1l5` and `octa2104_8486k_3l8`); it was not run against all official instances.

The four legacy count engines are `census.cpp`, `census.py`, `resume_census.py`, and `resume/fast_resume.cpp`. They do **not** all use identical row formulas. This source-level finding corrects the A0 report's statement that their row-count formulas were consistent. The A0 report and all other A0 artifacts remain unchanged.

Let `I=M*P` be the one-robot incidence value stored in the old TSV, `N=Nx*Ny`, `A=2*((Nx-1)*Ny+Nx*(Ny-1))`, `D=(Nx-1)+(Ny-1)`, `U=M*D`, `B=bit_length(U)`, and `E=1` iff `U>0 and (2**B)-1>U`.

## Family-by-family differences

| Family | Legacy expression | Canonical A1 expression | Effect |
|---|---|---|---|
| Coverage | All four counters add `I` to the global nonzero total. | `k*M*P = k*I` nonzeros; `M` rows. | Nonzeros are low by `(k-1)*I`; no variable or row error. The old `I` counts incidences for one robot only. |
| Root selection | `k` rows, `k*N` nonzeros. | Same. | Correct. |
| Root-to-visited linking | `k*N` rows, `2*k*N` nonzeros. | Same. | Correct. |
| Euler balance | General `k*N` rows / `2*k*A` nonzeros; binary `k*N` / `2*k*A*B`. | Same when `A>0`; omit empty Euler rows when `A=0`. | Correct on nondegenerate official instances; A1 explicitly handles the one-vertex case. |
| Arc activation | General `2*k*A` rows / `4*k*A` nonzeros; binary `2*k*A` / `2*k*A*(B+1)`. | Same. | Correct. |
| Arc endpoint linking | `2*k*A` rows, `4*k*A` nonzeros. | Same. | Correct. |
| Visited support | `k*(2*N+A)` nonzeros. | `k*(2*N+2*A)` nonzeros; `k*N` rows. | Nonzeros are low by `k*A`: every directed arc occurs in the row at both its tail and its head. |
| Root-supply product rows | `3*k*N` rows, `7*k*N` nonzeros, with no explicit `S` variable. | Keep these product rows at `3*k*N` / `7*k*N`, using explicit continuous `S[i]`. | Product-row formula is correct only when `S` is a variable; it is incomplete without the next family. |
| Root-supply definition | No variable, row, or coefficients are counted. The Phase-02 report states `S[i]=sum_v y[i,v]` as an expression; A1 adopts the requested sparse auxiliary-variable representation. | `k` continuous variables; `k` equality rows; `k*(N+1)` nonzeros. | Old totals omit `k` variables, `k` rows, and `k*(N+1)` nonzeros. |
| Flow conservation | `k*N` rows, `2*k*A+2*k*N` nonzeros. | Same. | Correct. |
| Flow capacity | `k*A` rows, `2*k*A` nonzeros. | Same. | Correct. |
| Makespan | General `k` rows / `k*(A+1)` nonzeros; binary `k` / `k*(A*B+1)`. | Same. | Correct. |
| Optional binary upper bound | When `E=1`, `k*A` rows and `k*A*B` nonzeros. | Same condition and counts. | Correct. The row contains the `B` weighted digit variables; there is no separate `x` variable. |

### Variable totals

All four old implementations omit explicit `S[i]`. Their general-integer total is `k*(3*N+3*A)+1`; canonical A1 adds `k`, giving `k*(3*N+3*A+1)+1`. Their binary-encoded total is `k*(3*N+2*A+A*B)+1`; canonical A1 adds `k`, giving `k*(3*N+2*A+A*B+1)+1`. The encoded `x` is an expression in `z`, not a separate variable; the old binary count correctly does not add a separate `x`.

### Aggregate nonzeros

The canonical explicit-`S` totals exposed by `model_counts.py` are:

```text
general = k*M*P + 15*k*N + 17*k*A + 2*k
binary  = k*M*P + 15*k*N + 12*k*A + 5*k*A*B + 2*k
          + E*k*A*B
```

For positive `U`, the old general formula simplifies to `I + 14*k*N + 16*k*A + k`; the old binary formula simplifies to `I + 14*k*N + k*A*(11+5*B) + k + E*k*A*B`. Relative to canonical A1, both miss exactly:

```text
(k-1)*I + k*A + k*(N+1)
```

The three terms are respectively the coverage multiplicity, the second endpoint's visited-support coefficients, and the explicit supply definition. This difference applies to both representations. Absolute totals change even where a ranking order happens to remain the same.

## Row-count differences between legacy engines

For the nondegenerate official instances, define the old base row count:

```text
base_rows = M + 2*k + 7*k*N + 5*k*A
```

The canonical explicit-`S` row count is `base_rows + k`, plus `E*k*A` for binary encoding. The extra `k` are the supply-definition equalities.

| Legacy engine | General rows | Binary rows (before optional upper-bound rows) | Difference from its source formula |
|---|---:|---:|---|
| `census.cpp` | `base_rows` | `base_rows` | Omits `k` supply-definition rows in both representations. |
| `census.py` | `base_rows` | `base_rows` | Omits `k` supply-definition rows in both representations. The main routine supplies the `M` coverage rows. |
| `resume_census.py` | `base_rows + k*N` | `base_rows + k*N` | Adds an unexplained extra `k*N` term to both representations and omits the `k` supply-definition rows. The net old-minus-canonical difference is `k*(N-1)` rows. |
| `fast_resume.cpp` | `base_rows` | `base_rows + k*N` | General omits the `k` supply-definition rows. Binary adds an unexplained `k*N` and omits the `k` supply-definition rows; its net old-minus-canonical difference is `k*(N-1)` rows. |

For binary encoding, each engine additionally applies the same optional `E*k*A` upper-bound rows. The extra `k*N` terms in the two resume formulas do not correspond to a distinct documented constraint family. For the one-vertex case, the canonical counter explicitly omits the empty Euler rows; all existing full official rows are nondegenerate.

## Per-implementation conclusion

| File | Formula behavior |
|---|---|
| `build/exact-ip/phase03/census.cpp` | Uses the same defective coverage, visited-support, and supply product nonzero formulas as the other positive-`U` counters. Variable totals omit `S`; both row totals use `base_rows`. |
| `build/exact-ip/phase03/census.py` | Same positive-`U` nonzero and variable defects. Its family row components sum to `base_rows`; it sets coverage rows to `M` in the caller and has no supply-definition family. Its `U==0` initialization is overwritten by the later representation branches, so it is not a working special case. |
| `build/exact-ip/phase03/resume_census.py` | Same positive-`U` nonzero and variable defects, plus an extra `k*N` in both row totals. Reads the stale `missing.txt` list and truncates its fixed resume output. |
| `build/exact-ip/phase03/resume/fast_resume.cpp` | Same positive-`U` nonzero and variable defects. General row total matches `base_rows`; binary row total has an extra `k*N`. It always writes the formula into `A_explicit`. |
| `build/exact-ip/phase03/make_outputs.py` | Does not calculate model-family formulas; it parses and ranks the already-written TSV values. It cannot repair upstream counting errors. |
| `build/exact-ip/phase03/resume/reconcile.py` | Does not calculate model-family formulas; it reconciles names and filters rows by `binary_nz` presence without strict row validation. |

Thus, the four count engines share the three nonzero-count defects and omission of explicit `S`, but their row formulas are not fully consistent. `make_outputs.py` and `reconcile.py` are not count engines.

## Selected read-only output cross-check

The selected rows were read from the existing `instances.tsv`; no old script or instance input was executed. The stored row counts match the `base_rows` expressions used by `census.cpp`/`census.py`, not the discrepant resume expressions. Corrected totals come from `count_model_sizes()`:

| Instance | Old general vars / rows / NZ | A1 general vars / rows / NZ | Old binary vars / total vars / rows / NZ | A1 binary vars / total vars / rows / NZ |
|---|---|---|---|---|
| `ics39603_9468_1l5` (`k=1`) | `198,883 / 367,652 / 1,157,077` | `198,884 / 367,653 / 1,223,372` | `1,244,286 / 1,310,581 / 420,590 / 7,880,203` | `1,244,286 / 1,310,582 / 420,591 / 7,946,498` |
| `octa2104_8486k_3l8` (`k=3`) | `1,192,354,696 / 2,154,749,205 / 18,420,100,017` | `1,192,354,699 / 2,154,749,208 / 43,257,312,225` | `12,241,063,242 / 12,638,514,808 / 2,472,698,097 / 87,415,009,581` | `12,241,063,242 / 12,638,514,811 / 2,472,698,100 / 112,252,221,789` |

The read-only selected-row check exited 0. For the first row, the source-level `resume_census.py` general formula would yield 381,008 rows and `fast_resume.cpp` binary formula 433,946 rows, while the stored values are 367,652 and 420,590. This confirms those selected values do not match those resume formulas; it does not establish producer provenance for every TSV row.

## Ranking implications

The A0 audit's derived recalculation of the 232 existing complete records found the rank order unchanged under the corrected sparse-`S` count, although every reported absolute count can change. A1 did not recalculate the full table. New outputs generated by `resume_census.py` or the binary path in `fast_resume.cpp` can also have the row-count distortion above, which may affect the row-count tie-breaker. None of these comparisons completes the missing 18 records or makes the existing Phase-03 ranking final.
