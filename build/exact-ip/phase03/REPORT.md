# CG:SHOP 2027 Official Instance Census and Exact MILP Complexity

**Status: BLOCKED — complete census not established.**

## 1. Scope and prerequisite

- **Repository:** `/Users/amirpartovi/Desktop/Codes/cgshop2027`
- **Branch / HEAD:** `main` / `4624fe2df0f11e1dc855fe92c013f279e61a2ede`
- **Initial working-tree state:** clean; `git status --short` empty.
- **Phase 01 result:** accepted. Report:
  `build/exact-ip/phase01/REPORT.md`, SHA-256
  `c759f5e6d007034520f013baa998392e9c313aed86624fffe6a8d092a01a9ce3`.
- **Phase 02 result:** `PHASE02_MATHEMATICAL_AUDIT_ACCEPTED`. The complete
  report and mathematical addendum were read:
  - `build/exact-ip/phase02/REPORT.md`, SHA-256
    `7be91d52396ff2b97d8f475daa2011ac41f2efb89b6eb4cfeb4b4e227c3d88d7`
  - `build/exact-ip/phase02/MATHEMATICAL-STATUS-ADDENDUM.md`, SHA-256
    `4aa954df3640c87e92ddaae29561616faf47e44be29426a2531808b6f6bcd262`

The addendum establishes mathematical obligations A–G as `PROVED` and
defers KONT compatibility exclusively to Prompt 04. No unresolved
mathematical defect affects the finite-grid model or model-size derivation.

## 2. Census scope

This census inspected:

- 250 official candidate files in `data/instances/`;
- 73 files in `data/test/`;
- 12 instance JSON files beneath `tests/fixtures/`;
- the tracked `cgshop2027_instances.zip` archive.

`data/instances/` contains 250 Git-tracked official candidate files.
The ZIP has 250 instance JSON members and the local candidate basenames
match the archive in size and content for the files already known to match
from earlier repository audits.

The census is complete for 232 official instances and incomplete for 18.
The 18 remaining filenames are listed in `remaining.txt`:

1. `dlb3694_192k_2d9.instance.json`
2. `dsj1000_38k_2l3.instance.json`
3. `euronight0070000_8749k_3s12.instance.json`
4. `fea5557_581k_3p4.instance.json`
5. `fht47608_34k_2p4.instance.json`
6. `fjr3672_65k_2p4.instance.json`
7. `fjs3649_17k_1x7.instance.json`
8. `fma21553_34k_2l3.instance.json`
9. `fna52057_1415k_2x6.instance.json`
10. `fnb1615_603k_3p4.instance.json`
11. `fnl4461_57k_2d5.instance.json`
12. `fqm5087_1335k_3l3.instance.json`
13. `fra1488_81k_2x4.instance.json`
14. `frh19289_14k_1p6.instance.json`
15. `fry33203_11k_1p4.instance.json`
16. `fyg28534_1137k_3d8.instance.json`
17. `dke3097_19k_1d6.instance.json`
18. `pr1002_332k_2d12.instance.json`

The last two are excluded because their TSV rows were truncated by a
partition/output defect; they are not assumed to have been processed.

## 3. Geometry and coverage reduction

For each completed instance, the local C++ `Problem::regionCells()` and
`Problem::cutterCells()` rasterizers were used to obtain actual target and
cutter cell sets. Cutter cells were translated by `-cutterCenter` to obtain
`C0`.

For each instance:

- target bounding coordinates and cutter-relative bounding coordinates were
  derived from the actual cell sets;
- `Nx`, `Ny`, `N`, and `A` were calculated with checked 64-bit C++ arithmetic;
- `Q` was independently checked against explicit formula bounds;
- directed-arc count was checked explicitly for grids with at most 100,000
  vertices and by the formula for larger grids;
- coverage incidences were computed by actual `p-v in C0` enumeration;
- candidate-center statistics were derived from the same incidence sets.

The constructive bound was calculated exactly as
`U=m*((Nx-1)+(Ny-1))`, with `m=|R|`.

## 4. Exact symbolic model-size counts

The approved MILP is counted as follows.

General-integer representation:

- `y: k*N`
- `r: k*N`
- `x: k*A`
- `w: k*A`
- `f: k*A`
- `s: k*N`
- `L: 1`
- continuous variables: `k*(A+N)+1`
- general-integer variables: `k*A`
- binary variables: `k*(2*N+A)`

Binary-encoded representation:

- `y: k*N`
- `r: k*N`
- `z: k*A*B`
- `w: k*A`
- `f: k*A`
- `s: k*N`
- `L: 1`
- `B = ceil(log2(U+1))`

Constraint families include coverage, root selection, root/visited linking,
Euler balance, arc activation, endpoint linking, visited support, three-row
supply linearization, flow conservation, flow capacity, makespan, and
binary upper-bound restrictions where `2^B-1>U`.

The TSV and JSON contain the reproducible symbolic counts and nonzero
coefficients by family.

## 5. Ranking results among completed instances

General-integer ranking criterion:

1. total variables;
2. constraint rows;
3. nonzero coefficients;
4. coverage incidences;
5. grid vertices;
6. UID.

Binary ranking criterion:

1. binary variable count;
2. total variables;
3. constraint rows;
4. nonzero coefficients;
5. coverage incidences;
6. grid vertices;
7. UID.

Smallest completed general-integer candidate:

- `ics39603_9468_1l5`
- 198,883 total variables
- 367,652 constraint rows
- 1,157,077 nonzero coefficients

Smallest completed binary-encoded candidate:

- `ics39603_9468_1l5`
- 1,244,286 binary variables
- 1,310,581 total variables
- 420,590 constraint rows
- 7,880,203 nonzero coefficients

The ranking is not a KONT-specific result because solver representation
support remains outside this phase.

## 6. Machine-readable artifacts

- TSV completed census: `build/exact-ip/phase03/instances.tsv`
- JSON census, inventory, rankings, and completed instance records:
  `build/exact-ip/phase03/census.json`
- Remaining official names: `build/exact-ip/phase03/remaining.txt`
- Completed official names: `build/exact-ip/phase03/completed.txt`
- Census helpers: `build/exact-ip/phase03/census.cpp`,
  `build/exact-ip/phase03/make_outputs.py`

Machine-output hashes:

- `instances.tsv`: `f832634f2650a2768c243b5feb2ac0fa15972897743cf4e130c254b9468bbab4`
- `census.json`: `a6b644b7c039525b856babff2362115ede7f4085fd33ac3a93d1a51ae5d16711`

## 7. Known limitation

The remaining 18-instance subset could not be completed within the local
execution budget. Sixteen of these were never processed; two additional
candidate rows were truncated by partition output and were removed rather
than guessed or repaired.

Therefore this phase does not satisfy the complete-census acceptance
criterion and is not a PASS.

**Safe next action:** complete the 18 remaining instance calculations,
independently validate their grid, coverage, and model counts, merge them
into `instances.tsv`, and rerun ranking generation before starting Prompt 04.
