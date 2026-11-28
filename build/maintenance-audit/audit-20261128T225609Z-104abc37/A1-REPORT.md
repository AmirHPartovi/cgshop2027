# A1 canonical model-size counter

**Status: PASS.** This phase adds one pure standard-library model counter and an independent sparse-row oracle test. It does not run the full census, change a legacy source or Phase-01/02/03 artifact, or invoke KONT.

## Baseline and preservation

| Baseline item | Recorded before edits |
|---|---|
| Branch | `main` |
| HEAD | `f83a30027279d33ab27488d35fd0e4c4e6ec493b` |
| Initial `git status --short --untracked-files=all` | Empty |
| Initial staged/unstaged tracked diffs | Empty |
| Python interpreter | `/usr/bin/python3`, Python 3.9.6 |
| Proposed source/test/report paths | All four absent; no collision |

The A0 audit directory is `build/maintenance-audit/audit-20261128T225609Z-104abc37/`. Before editing, every existing A0 artifact, all files under `build/exact-ip/phase01/`, `phase02/`, and `phase03/`, and `docs/ip-kont-formulation.md` were SHA-256 hashed. Their before and after hashes are equal; the complete protected-file list is in the integrity appendix below. HEAD remained unchanged, and the final Git diff has no staged or tracked changes. Only the two new Python files and these two A1 reports are new.

The A0 artifacts were preserved byte-for-byte. The legacy formula comparison identifies an additional row-count discrepancy not captured by A0; see `A1-LEGACY-FORMULA-COMPARISON.md`. That finding does not modify or replace the A0 report.

## Canonical implementation

`tools/instance_census/model_counts.py` provides `count_model_sizes(k, M, P, Nx, Ny, ...)`. It is pure Python, imports only `dataclasses` and `typing`, performs no I/O, and accepts optional `expected_*` redundant values for validation. It rejects booleans and non-integers as well as nonpositive required inputs. All arithmetic uses arbitrary-precision Python integers.

The frozen result structures expose derived dimensions and coverage incidence, variable counts by type, row and nonzero counts for every family, aggregate totals, and the binary-upper-bound decision. The canonical root-supply representation adds explicit continuous `S[i]` variables and one equality `S[i]-sum_v y[i,v]=0` per robot. `x` in the binary encoding is a weighted expression of `z`, never an additional variable.

Let `N=Nx*Ny`, `A=2*((Nx-1)*Ny+Nx*(Ny-1))`, `D=(Nx-1)+(Ny-1)`, `U=M*D`, `B=bit_length(U)` for positive `U` and zero otherwise. The incidence fields are distinct:

```text
I_per_robot      = M*P
I_coverage_total = k*M*P
coverage bounds  = min=max=P candidate centers per target
```

### Variable counts

| Representation | Binary | General integer | Continuous | Total |
|---|---:|---:|---:|---:|
| General-integer arc multiplicities | `k*(2*N+A)` | `k*A` | `k*(A+N+1)+1` | `k*(3*N+3*A+1)+1` |
| Binary-encoded multiplicities | `k*(2*N+A+A*B)` | `0` | `k*(A+N+1)+1` | `k*(3*N+2*A+A*B+1)+1` |

### Rows and nonzeros by family

The Euler family has `k*N` rows only when `A>0`; when `N=1,A=0`, those empty `0=0` rows are omitted. Other listed row families are counted as written, including the `k` makespan rows whose only coefficient in this case is `L`.

| Constraint family | Rows | General-integer nonzeros | Binary-encoded nonzeros |
|---|---:|---:|---:|
| Coverage | `M` | `k*M*P` | `k*M*P` |
| Root selection | `k` | `k*N` | `k*N` |
| Root-to-visited linking | `k*N` | `2*k*N` | `2*k*N` |
| Directed Euler balance | `k*N` if `A>0`, else `0` | `2*k*A` | `2*k*A*B` |
| Arc activation | `2*k*A` | `4*k*A` | `2*k*A*(B+1)` |
| Arc endpoint linking | `2*k*A` | `4*k*A` | `4*k*A` |
| Visited-vertex support | `k*N` | `2*k*N+2*k*A` | `2*k*N+2*k*A` |
| Root-supply linearization | `3*k*N` | `7*k*N` | `7*k*N` |
| Root-supply definition | `k` | `k*(N+1)` | `k*(N+1)` |
| Flow conservation | `k*N` | `2*k*A+2*k*N` | `2*k*A+2*k*N` |
| Flow capacity | `k*A` | `2*k*A` | `2*k*A` |
| Makespan | `k` | `k*(A+1)` | `k*(A*B+1)` |
| Optional binary upper bound | `0` | `0` | `k*A*B` iff `U>0 and ((1<<B)-1>U)`, else `0` |

For `A>0`, rows total `M+3*k+7*k*N+5*k*A`, plus `k*A` optional binary upper-bound rows. For the degenerate `N=1,A=0`, Euler rows are omitted, so rows total `M+3*k+6*k*N`; no fake arc or digit is introduced.

Summing the exposed families gives:

```text
general_nz = k*M*P + 15*k*N + 17*k*A + 2*k
binary_nz  = k*M*P + 15*k*N + 12*k*A + 5*k*A*B + 2*k
             + k*A*B when the optional upper-bound rows are required
```

The module calculates the aggregate by summing the family counts; it does not hard-code either aggregate. The same nonzero expressions remain valid for `A=0,B=0`, with the Euler family at zero.

## Independent test oracle

`tests/test_instance_census_model_counts.py` is test-only and uses only `unittest` and the standard library. Its sparse-row oracle independently enumerates the rectangular vertices and directed four-neighbor arcs, enumerates unique target/cutter offsets, and constructs symbolic variables and every row as a coefficient dictionary. Duplicate variable coefficients are combined before counting dictionary entries. It independently counts binary digits by expanding the representable range and builds weighted digit expressions for Euler, activation, makespan, and optional upper-bound rows. It does not reuse the counter's family formulas.

The fixtures cover `1x1`, `1x2`, `2x2`, and `2x3`, plus small domains exercising `U=0,1,2,3,7,8`, exact code maxima, and unused binary codes. They use `k=1,2,3`, multiple target/cutter cardinalities, and both multiplicity encodings. Focused regressions check robot-scaled coverage, both-endpoint arc incidence, explicit `S` variables and rows, no separate binary `x`, the degenerate Euler omission, input validation, and all aggregate totals against the sparse rows.

## Validation and selected legacy cross-check

Interpreter used for every Python command: `/usr/bin/python3` (Python 3.9.6).

| Command/check | Result |
|---|---|
| `PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -B tests/test_instance_census_model_counts.py` | Exit 0; 10 tests passed. This includes the independent sparse-row oracle for both representations and all fixtures. |
| `PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -B - <<'PY'` (snippet below) | Exit 0; both files passed syntax/bytecode compilation without writing `.pyc` files. |
| Local type-checker availability | `mypy`, `pyright`, and `pyre` are unavailable; no type-checker was installed. |
| Read-only comparison of selected rows `ics39603_9468_1l5` and `octa2104_8486k_3l8` with `count_model_sizes()` | Exit 0. Existing files were read only; corrected counts and legacy row-formula differences are recorded in `A1-LEGACY-FORMULA-COMPARISON.md`. |

No project build, CMake command, full census, official-instance rasterization, legacy census script, or solver was run. The existing Phase-03 files remain byte-for-byte unchanged. The selected rows show how the corrected totals change, but do not complete the 18 missing records. The A0 audit's derived 232-row comparison found the sparse-`S` correction did not change that recorded rank order; A1 does not recalculate the full table.

The syntax check command body was:

```python
import ast
from pathlib import Path

for name in (
    "tools/instance_census/model_counts.py",
    "tests/test_instance_census_model_counts.py",
):
    source = Path(name).read_text(encoding="utf-8")
    tree = ast.parse(source, filename=name)
    compile(tree, name, "exec")
    print("syntax-ok:", name)
```

## New source and test hashes

These are SHA-256 values after validation; they are new files and therefore have no pre-edit hash:

| File | SHA-256 |
|---|---|
| `tools/instance_census/model_counts.py` | `f408f06796951cfb59195324cdefdb65c53545ae0145f224bdfffb7cc0362da9` |
| `tests/test_instance_census_model_counts.py` | `4604f2ccee362782b51d87218e5a097a0396360deed03bbecdac4d12c8422c93` |

## Protected-file SHA-256 integrity appendix

For each path below, the listed SHA-256 is both its pre-edit and post-validation hash. The initial working tree was clean at the recorded HEAD, and those same paths were rehashed after implementation. No pre-existing file in this list changed.

### A0 audit artifacts

| Path | SHA-256 before = after |
|---|---|
| `build/maintenance-audit/audit-20261128T225609Z-104abc37/REPORT.md` | `f63b81de07fd3415631a1bb70f511ca798d53047a48551993a87814fdccf1957` |
| `build/maintenance-audit/audit-20261128T225609Z-104abc37/BUILD-INVENTORY.tsv` | `96b4412bfeafad96ccb6e4227ad9be94f6c06f36dbbf865997d94bb397d80201` |
| `build/maintenance-audit/audit-20261128T225609Z-104abc37/SOURCE-PROMOTION-MAP.tsv` | `16c0bc156d2b58f8ff77eb1dcb1089ffa6c16d015916ba60267e108872d5c719` |
| `build/maintenance-audit/audit-20261128T225609Z-104abc37/RESEARCH-ARTIFACT-MAP.tsv` | `70bd41296c21ccbacded632584540e5cf6997066da401853fc46a08d1bdbd5cc` |
| `build/maintenance-audit/audit-20261128T225609Z-104abc37/CENSUS-CORRECTNESS-AUDIT.md` | `0ae8998f70fb9da6b2faa1e371ce3604dc0123ea992841934bce431aa74cb88c` |
| `build/maintenance-audit/audit-20261128T225609Z-104abc37/CLEAN-CODE-FINDINGS.md` | `98b90657d4184becb13005693b2321f26d4327526e46d481117fb1c08f83a6da` |
| `build/maintenance-audit/audit-20261128T225609Z-104abc37/PROPOSED-REPOSITORY-LAYOUT.md` | `94d18740edefa8110308a5faf3ba990d4848fc7932b4ab538d97690acef4a529` |

### Pre-existing Phase-01/02/03 files and formulation

| Path | SHA-256 before = after |
|---|---|
| `build/exact-ip/phase01/REPORT.md` | `c759f5e6d007034520f013baa998392e9c313aed86624fffe6a8d092a01a9ce3` |
| `build/exact-ip/phase02/MATHEMATICAL-STATUS-ADDENDUM.md` | `4aa954df3640c87e92ddaae29561616faf47e44be29426a2531808b6f6bcd262` |
| `build/exact-ip/phase02/REPORT.md` | `7be91d52396ff2b97d8f475daa2011ac41f2efb89b6eb4cfeb4b4e227c3d88d7` |
| `build/exact-ip/phase03/REPORT.md` | `86a79f97aff9b8649b09871b4319632f48c5cbcbb3cb3d4ee223dfe1f0d785b3` |
| `build/exact-ip/phase03/census` | `0b7de75f57970ff90f6c56efb95f992345bea8297d3b2b4a116f84b9889506b6` |
| `build/exact-ip/phase03/census.cpp` | `dad96765b952a7646e7c66303f8f2c7dc8ff2c432a32c1e14ab72dd4542083c3` |
| `build/exact-ip/phase03/census.json` | `a6b644b7c039525b856babff2362115ede7f4085fd33ac3a93d1a51ae5d16711` |
| `build/exact-ip/phase03/census.py` | `adb7ebd8cf898909d053c5d32eafd3d012335cea747879860c97ff8de429bf2e` |
| `build/exact-ip/phase03/completed.txt` | `a09d543c06b96e68a60c0d5d47bbfd9681081f15546de870557df4194df04dca` |
| `build/exact-ip/phase03/instances-part0.tsv` | `1902a707791c7e7485ed58c7e27a71c803b8c84aa636061e229d9a274864e91f` |
| `build/exact-ip/phase03/instances-part1.tsv` | `e72424c287ef4f8da3c8352ad2fbd515ca66bdd00caa885b37971ca437811646` |
| `build/exact-ip/phase03/instances-part2.tsv` | `76abe43cdeb1dc20263189cb104052603146c2b0282944f433dc5b2ad7ab9f55` |
| `build/exact-ip/phase03/instances-part3.tsv` | `3a177439c10c0386593e023e7fc0613a297bfa6112e4ad495893a2245505ca41` |
| `build/exact-ip/phase03/instances-resume.tsv` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `build/exact-ip/phase03/instances-resume0.tsv` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `build/exact-ip/phase03/instances-resume1.tsv` | `a41a9079c5e8731db31d952610e794944259193f12a6751f138b75019fb41a8e` |
| `build/exact-ip/phase03/instances-resume2.tsv` | `ef99a61be68ff31bc2dc34e3a617656517dbd658f71c15d04c00ae4335842793` |
| `build/exact-ip/phase03/instances-resume3.tsv` | `dbf53420eacec5dfd902ea0c8f62da9d3489881931b302ad7ef9690d4b1df576` |
| `build/exact-ip/phase03/instances.tsv` | `f832634f2650a2768c243b5feb2ac0fa15972897743cf4e130c254b9468bbab4` |
| `build/exact-ip/phase03/make_outputs.py` | `23681e00a9c8a670a808150be9607e92008343f55c099be7e46cc2b4fae59f98` |
| `build/exact-ip/phase03/missing-0.txt` | `1e6974c78d91da4301e08ebe1761f11f1a60bb687cabf2a704fbc8295140d992` |
| `build/exact-ip/phase03/missing-1.txt` | `7057790e473c63bb056008fc566eaab81774ff5b0b03dbd7f14ec21f91a5e303` |
| `build/exact-ip/phase03/missing-2.txt` | `b2967b483843481208626a5fead8aab0d621abb38f7e9cde3ffaed02f18c20eb` |
| `build/exact-ip/phase03/missing-3.txt` | `21a920cd1596c8365f33eab6afbcb387650f204d0249aa7bebecaaae1b56612f` |
| `build/exact-ip/phase03/missing.txt` | `bc2a9785173da2e77aeef4365e286fc65f69e7fa92c5fbac845368a3d2c05f19` |
| `build/exact-ip/phase03/remaining.txt` | `4725fc572d6d4427799d34a4712956d91b09cdd125ead3c663600e2ee5d99da2` |
| `build/exact-ip/phase03/resume/COMPLETED-NEW.tsv.tmp` | `7956b3f1f56462260c6c8733556c5028ebdb2eebed82f88599acc5fb56edf626` |
| `build/exact-ip/phase03/resume/INCOMPLETE.tsv` | `d76dcb0b1e5e4967dbc86a48bf56c416b2a7cd2561df6679239d0b9c112b98ce` |
| `build/exact-ip/phase03/resume/PART0-PRESERVED.tsv` | `1902a707791c7e7485ed58c7e27a71c803b8c84aa636061e229d9a274864e91f` |
| `build/exact-ip/phase03/resume/PART2-PRESERVED.tsv` | `76abe43cdeb1dc20263189cb104052603146c2b0282944f433dc5b2ad7ab9f55` |
| `build/exact-ip/phase03/resume/RECONCILIATION.md` | `5582f427b613c8549b7dc27e74907778d1b156505dea7fa6538e0ce28243fad9` |
| `build/exact-ip/phase03/resume/RESUME-RESULTS.json` | `0dd90de2d75680ef3bf5e7d2e8037723b9d2945845bab39315dede8ddd7c7346` |
| `build/exact-ip/phase03/resume/fast_resume` | `41227cf1bb9a5c484fad39155296300052590a417aac7afa269b61f874f49cf1` |
| `build/exact-ip/phase03/resume/fast_resume.cpp` | `64c69683c00f9a92975720333d536335c8d9ec5b092854f28f3a0c190333482f` |
| `build/exact-ip/phase03/resume/reconcile.py` | `f480c1223819f93b91b822a1c419aa572c7573392b5c996a65af5f6aa8a03394` |
| `build/exact-ip/phase03/resume_census.py` | `1e5704954519c4c16ec9082a3c62483a29f06e3a65911d564876ce0efd130a1e` |
| `docs/ip-kont-formulation.md` | `2e3317334ce776d8c21cccdd99f81d0b99726159fffcf3b4b0896c5cb3414c75` |

The other pre-existing tracked repository files are unchanged: the initial index/worktree was clean, the final tracked diff remains empty, and HEAD remains the recorded commit. The four A1 deliverable files are the only new repository files.
