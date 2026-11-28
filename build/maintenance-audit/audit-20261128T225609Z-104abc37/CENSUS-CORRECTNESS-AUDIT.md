# Phase-03 census correctness audit

## Result and data integrity

This is an independent, read-only audit. It parses local tables, compares sets and hashes, and derives equations; it does not rerun the census or alter any census artifact.

**Verified local scope**

- `data/instances/`: 250 local `*.instance.json` files; all 250 are tracked.
- `cgshop2027_instances.zip`: 250 instance members. Every member SHA-256 matches the same-basename local candidate file.
- `census.json`: 250 official inventory entries and 232 census instance entries. All 250 source paths/basenames and SHA-256 values in its inventory match the local files.
- The Phase-03 report's referenced Phase-01 report hash is `c759f5e6d007034520f013baa998392e9c313aed86624fffe6a8d092a01a9ce3`, matching local. Its Phase-02 report hash is `7be91d52396ff2b97d8f475daa2011ac41f2efb89b6eb4cfeb4b4e227c3d88d7`, matching local. The addendum hash is `4aa954df3640c87e92ddaae29561616faf47e44be29426a2531808b6f6bcd262`, matching local.
- `resume/INCOMPLETE.tsv` contains 18 rows. For every row, `source_path == data/instances/<file>`, the recorded SHA-256 matches the source, and the recorded byte size matches.

**Verified final table shape**

`instances.tsv` has 233 physical lines: one header and 232 data rows. All rows have exactly 56 tab-separated fields, all 232 filenames are unique and exist in the expected local source set, no fields are empty, and every non-identity field parses as an integer. The 232 completed names and the 18 incomplete names are disjoint and union to exactly the 250 expected basenames. `remaining.txt`, `INCOMPLETE.tsv`, `RESUME-RESULTS.json`, and `census.json` agree on the final 18-name incomplete set. The JSON status fields were not accepted as proof; the underlying names, rows, paths, and hashes were checked directly.

For each completed row, these independently recomputed invariants hold:

- `N == Nx * Ny`;
- `A_formula == 2*((Nx-1)*Ny + Nx*(Ny-1))`;
- `I == m * crel`;
- `coverage_min == coverage_max == crel`;
- `targets_fewest == targets_most == m`;
- `covered_centers + uncovered_centers == N`.

These are geometric/table invariants, not a validation of the model-count columns.

## Partition and resume reconciliation

| Evidence | Independent observation |
|---|---|
| `instances-part0.tsv` | 31 data rows; one truncated row has 37 fields: `dke3097_19k_1d6.instance.json`. |
| `instances-part1.tsv` | 63 full-width rows. |
| `instances-part2.tsv` | 30 data rows; one truncated row has 21 fields: `pr1002_332k_2d12.instance.json`. |
| `instances-part3.tsv` | 62 full-width rows. |
| Three resumed files | `instances-resume1/2/3.tsv` each contain 16 full-width rows, corresponding to `missing-1/2/3.txt` (48 rows total). |
| Empty/temporary outputs | `instances-resume.tsv` and `instances-resume0.tsv` are zero bytes. `resume/COMPLETED-NEW.tsv.tmp` has a header and three full rows. |
| `completed.txt` | 234 unique names: final 232 plus the two truncated names. |
| `instances.tsv` | 232 complete unique rows; neither truncated row was accepted. |

The original partitions therefore supplied 184 valid full rows and two malformed rows; resumed partitions supplied 48 full rows. `remaining.txt` is precisely the 16 names in `missing-0.txt` plus the two malformed names. `missing.txt` is a stale 64-name list: 48 names intersect the completed TSV and 16 are still incomplete. `resume_census.py` reads `missing.txt`; using it would reprocess those 48 completed names and would not include the two malformed rows. The current reconciled source is `resume/INCOMPLETE.tsv` / `remaining.txt`, not `missing.txt`.

The two malformed rows remain in the original partition evidence. No repair or rewriting was attempted.

## `A_explicit` is not independently enumerated for every row

`census.cpp` and `census.py` enumerate every grid vertex and its four neighbors only when `N<=100000`; if the enumeration yields zero or is skipped, both assign the formula value to `A_explicit`. In the final table, 67 rows have `N<=100000`, but 12 of those are among the 48 resumed rows, whose Python/C++ implementations write `A` directly to `A_explicit`. The remaining 55 low-`N` rows came from the original partition files and are eligible for the bounded enumeration; all 165 larger rows use the formula. The final field therefore has at most 55 independently enumerated values, and the TSV has no producer/provenance marker to distinguish them. Its numeric equality with `A_formula` is not an independent check for all instances. Rename or explicitly qualify this field in a future schema.

## Independently derived nonzero counts

Let:

- `m = |R|` target cells;
- `P = |C0|` center-relative cutter cells;
- `I = m*P`, the candidate-position incidences for **one** robot;
- `N = Nx*Ny` vertices in rectangular `Q`;
- `A = 2*((Nx-1)*Ny + Nx*(Ny-1))` directed arcs;
- `k` robots;
- `B = ceil(log2(U+1))` for `U>0`;
- `E=1` if `U>0` and `2^B-1>U`, otherwise `E=0`.

The approved coverage row for each target cell is

`sum_i sum_{v : p-v in C0} y[i,v] >= 1`.

For each `p`, all `P` differences `p-c` lie in `Q` by its extrema, and they are distinct. There is a separate `y[i,v]` for each of the `k` robots. Thus each target row has `kP` coefficients and the family has **`kI` nonzeros**, not `I`. The code correctly uses `I` as the per-robot incidence count but adds only `I` to each reported total.

### Visited-support row

The row is

`y[i,v] <= r[i,v] + sum_{a in delta+(v) union delta-(v)} w[i,a]`.

Each directed arc belongs to the outgoing set of its tail and the incoming set of its head. With no self-loops, each directed arc contributes once to each of two distinct vertex rows. Summed over all vertices and robots, the `w` coefficients are `2kA`, not `kA`. Including `y` and `r`, this family has **`kN` rows and `k(2N+2A)` nonzeros**, not `k(2N+A)`.

### Root-supply alternatives

The Phase-02 report explicitly says `S_i = sum_v y[i,v]` is an expression, not a separate variable. The three product rows per `i,v` are:

`0 <= s[i,v] <= N*r[i,v]`,
`s[i,v] <= S_i`,
`s[i,v] >= S_i - N*(1-r[i,v])`.

**Alternative 1 — expand the expression exactly as documented.** The first upper row has 2 matrix coefficients; the `s<=S` row has `N+1`; and the lower row has `N+2` (one `s`, all `N` `y` terms, one `r`). Thus this family has `3kN` rows and **`kN(2N+5)` nonzeros**. It adds no variables and no defining rows. Its root-supply matrix is dense, with quadratic `N` dependence.

**Alternative 2 — sparse explicit aggregate, recommended.** Add a continuous variable `S_i` for each robot and the equality

`S_i - sum_v y[i,v] = 0`.

This adds `k` variables, `k` rows, and `k(N+1)` nonzeros. Each of the original three per-vertex rows then has respectively 2, 2, and 3 matrix coefficients, so the product rows contribute `7kN` nonzeros. Including the aggregate definition, the root-supply construction has **`3kN+k` rows and `7kN+k(N+1)` nonzeros**. This is mathematically equivalent and sparse.

The current `7kN` term matches only the product rows in Alternative 2; every implementation omits the `S_i` variables and defining equalities. It therefore agrees with neither the explicitly expanded expression nor a complete auxiliary-variable formulation.

### Total variables and rows for the recommended sparse form

The existing general-integer model has `y=kN`, `r=kN`, `x=kA`, `w=kA`, `f=kA`, `s=kN`, `L=1`. Add `S=k` continuous variables:

- general-integer: `kA`;
- binary: `k(2N+A)`;
- continuous: `k(A+N+1)+1`;
- total: `k(3N+3A+1)+1`.

For binary-expanded multiplicity, substitute `z=kAB` binary digits for `x`:

- binary: `k(2N+A+AB)`;
- continuous: `k(A+N+1)+1`;
- total: `k(3N+2A+AB+1)+1`.

Rows for either multiplicity representation are:

`m + 3k + 7kN + 5kA + E*kA`.

The `3k` is root selection, makespan, and explicit `S_i` definitions. The `5kA` comprises activation, endpoint linking, and flow capacity. The optional `E*kA` are binary upper-bound rows.

For the recommended sparse `S_i` form, corrected nonzeros are:

- General-integer: **`kI + 15kN + 17kA + 2k`**.
- Binary-expanded: **`kI + 15kN + kA(5B+12) + 2k + E*kAB`**.

For comparison, if `S_i` stays expanded as the Phase-02 report states, the corrected totals are:

- General-integer: **`kI + 2kN^2 + 12kN + 17kA + k`**.
- Binary-expanded: **`kI + 2kN^2 + 12kN + kA(5B+12) + k + E*kAB`**.

The coverage multiplier is in `kI` in all four expressions. These formulas count nonzero coefficients after expressing the constraints as sparse linear rows; variable bounds such as `s>=0` are not counted as separate rows.

## Formula comparison across implementations

| Implementation | Coverage nonzeros | Visited-support nonzeros | Supply count | A independent? |
|---|---|---|---|---|
| `census.cpp` | Adds `I`, missing factor `k` | `k(2N+A)`, missing `kA` | `3kN` rows, `7kN` nz; no `S` variable/equality | Enumerates only `N<=100000`; formula fallback otherwise |
| `census.py` | Adds `I`, missing factor `k` | `k(2N+A)` | `3kN`, `7kN`; returns `S_explicit: 0` | Same threshold/fallback |
| `resume_census.py` | Adds `I`, missing factor `k` | `k(2N+A)` | Same incomplete count | Writes `A` to both fields |
| `resume/fast_resume.cpp` | Adds `I`, missing factor `k` | `k(2N+A)` | Same incomplete count | Writes `A` to both fields |

For positive `U`, the four implementations use the same aggregate row-count expressions; the row counts are consistent with one another but omit `k` rows if the sparse `S_i` equality is added. The general and binary nonzero formulas duplicate all three defects. `census.py` has a nominal `U==0` initialization block followed by unconditional representation branches that replace those values; this edge branch is not a reliable separate implementation. The complete official rows currently have positive `U`; that branch requires a dedicated future test, not a census rerun.

Other families derive as follows and are consistent across the positive-`U` formulas aside from the three defects above:

| Family | Rows | General-integer nonzeros | Binary-expanded nonzeros |
|---|---:|---:|---:|
| Coverage | `m` | `kI` | `kI` |
| Root selection | `k` | `kN` | `kN` |
| Root/visited link | `kN` | `2kN` | `2kN` |
| Euler balance | `kN` | `2kA` | `2kAB` |
| Arc activation | `2kA` | `4kA` | `2kA(B+1)` |
| Endpoint link | `2kA` | `4kA` | `4kA` |
| Visited support | `kN` | `k(2N+2A)` | `k(2N+2A)` |
| Supply product rows | `3kN` | `7kN` with explicit `S` | `7kN` with explicit `S` |
| Explicit `S_i` definition | `k` | `k(N+1)` | `k(N+1)` |
| Flow conservation | `kN` | `2kA+2kN` | `2kA+2kN` |
| Flow capacity | `kA` | `2kA` | `2kA` |
| Makespan | `k` | `k(A+1)` | `k(AB+1)` |
| Optional binary upper bound | `E*kA` | — | `E*kAB` |

## Effect on the 232-row results

For each existing row, the recommended sparse correction is:

`delta_total_variables = k`,
`delta_rows = k`,
`delta_nonzeros = (k-1)I + kA + k(N+1)`.

This is applied only to the existing tabulated values as a derived check; no census geometry or instance processing was rerun. Across the 232 complete rows, this means +460 variables, +460 rows, and +357,344,469,053 nonzeros under the recommended representation. The nonzero delta decomposes into +351,236,596,064 for the missing robot multiplier in coverage, +4,885,842,296 for the second endpoint in visited support, and +1,222,030,693 for the explicit `S_i` defining equalities. The largest single-row correction is 29,299,439,100 nonzeros (`srpg133_3600k_3d12.instance.json`).

The current reported smallest completed candidate remains `ics39603_9468_1l5.instance.json` under both ranking criteria, and the full rank order among these 232 rows is unchanged when recalculated with the recommended sparse correction. Its reported general count changes from 198,883 variables / 367,652 rows / 1,157,077 nonzeros to **198,884 / 367,653 / 1,223,372**. Its binary-expanded count changes from 1,310,581 variables / 420,590 rows / 7,880,203 nonzeros to **1,310,582 / 420,591 / 7,946,498**. Stable rank order does not make the old absolute counts correct; the 18 incomplete inputs still prevent a full 250-instance ranking.

If the expression form were expanded rather than represented by an explicit `S_i`, the root-supply count would be quadratic. Its ranking effect was not used for the recommendation and would need a separate recalculation from the corrected equations.

## Performance and exact simplifications

**Derived exact simplifications under the Phase-02 predicate `p-v in C0` and its full rectangular `Q`:**

1. Every pair `(p,c)` produces a center `v=p-c` within `Q`, so one-robot incidence `I=mP`; across robots, coverage-row nonzeros are `kI`.
2. Each target has exactly `P` candidate centers. Therefore `coverage_min=coverage_max=P` and both extremal-target counts equal `m`.
3. `N=Nx*Ny`, `A=2*((Nx-1)*Ny+Nx*(Ny-1))`, `D=(Nx-1)+(Ny-1)`, `U=mD`, and `B=bit_length(U)` do not require explicit grid/arc construction.
4. `covered_centers` is the distinct set `R-C0`; its cardinality is not determined by `m`, `P`, or the two bounding boxes. It is an optional diagnostic, not used by the report's ranking keys.

The existing loops perform `sum(m*P)=177,889,784,236` pair iterations over the 232 completed instances. The maximum is 14,513,893,632 per instance; 81 rows exceed `10^8`, 38 exceed `10^9`. Maximum completed `N` is 33,720,835 and maximum `A` is 134,860,004. These are counts derived from rows and loops, not runtime observations. The 18 unprocessed instances are not included.

Additional bounded costs:

- `Problem::raster` scans rows in the polygon's y-range and inserts every filled cell into an unordered set; it may fall back to per-cell point-in-polygon testing on an odd crossing count.
- `readInstance()` validates by rasterizing region and cutter, logs `regionArea()` by rasterizing the region again, and the census asks for region/cutter sets again.
- C++ census keeps the target set, absolute and center-relative cutter sets, per-target coverage counts, and `covered_centers`; the covered-center set can reach millions of entries. Python census additionally materializes a set per target for incidence.
- `resume_census.py` repeats the `R x C0` loops for min/max and extremal-target counts. `fast_resume.cpp` builds a difference set and makes separate min/max and target-count passes.
- Only `census.cpp`/`census.py` enumerate arcs for `N<=100,000`; larger outputs set `A_explicit=A_formula`. Other resume implementations do no independent arc enumeration.
- `census.cpp` has no per-row output flush/checkpoint. Python resume truncates one output and does not flush rows. The C++ fast resume flushes each row to a `.tmp` file and renames at completion, but its output/log paths are fixed and it can replace an existing target.
- The center set is optional for model-size ranking. The number of target incidence extrema is mathematically constant under this Q definition. Those computations and the full covered-center set can be excluded from a minimal ranking census after focused equivalence tests.

The existing candidate reports are not rewritten. A future corrected census should use an explicit output directory, retain source hashes, validate the row schema and source set, and make the independent arc enumeration an explicitly limited diagnostic rather than a misleading field.
