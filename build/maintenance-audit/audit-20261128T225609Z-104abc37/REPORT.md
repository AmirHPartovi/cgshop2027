# Local repository and census forensic audit

**Audit status: PASS — audit completed.** This does not mean the existing Phase-03 census is complete or mathematically correct: it is incomplete, and its reported model nonzero counts are wrong. This audit completed the requested local inventory and recorded those limitations without changing the existing files.

Audit directory: `build/maintenance-audit/audit-20261128T225609Z-104abc37/`

## Evidence labels and scope

- **Verified** means directly read or counted from the local checkout, build artifacts, or local Git metadata.
- **Derived** means independently calculated from those local inputs or from the displayed formulation equations.
- **Reported** means a prior report or run artifact states the result; this audit did not rerun or independently validate every benchmark solution.
- **Not verified** means the available local evidence does not establish the claim.

This audit was local-only. No remote was accessed; no CMake configure/build, census, KONT, cleanup, test command, or solver command was run. Existing source and results were not edited, renamed, moved, removed, or overwritten. The only new files are these seven audit artifacts.

## Exact local baseline

| Item | Verified local value |
|---|---|
| Repository root | `/Users/amirpartovi/Desktop/Codes/cgshop2027` |
| Branch | `main` |
| `HEAD` | `3e380441a8acbd83b23a9f49eb8c74ce6e0e9ec7` |
| Compared with supplied public snapshot | Exact match |
| Initial working tree / index | Clean; no staged, unstaged, or untracked entries |
| Tracked files | 4,321 |
| Tracked files under `build/` | 3,723 |
| Tracked files under `.cache/` | 110 |
| Tracked official candidates | 250 under `data/instances/` |
| Tracked `data/test/` files | 75: 73 instance JSON files plus README and legacy table |

The initial `git status --short --untracked-files=all`, staged diff, and unstaged tracked diff were empty. The full current `.gitignore` is:

```text
# /build/
**/__pycache__/
/.venv/
/.cache/
```

The build ignore line is commented out. All 3,723 existing `build/` files are tracked; none is ignored. The `.cache/` rule is active, but 110 existing cache files are tracked and these five additional clangd index files are ignored: `.cache/clangd/index/RuntimeConfig.cpp.8031AFEB5C850748.idx`, `.cache/clangd/index/RuntimeConfig.h.0BAFA229E6D68C64.idx`, `.cache/clangd/index/SolutionReader.cpp.9CF558DA03D4CADF.idx`, `.cache/clangd/index/SolutionReader.h.883FF1C16D8DAD60.idx`, and `.cache/clangd/index/internal_solution_check.cpp.A4BB1B8AD4B02016.idx`. The tracked data inputs are not ignored. The file-level evidence, including SHA-256, is in `BUILD-INVENTORY.tsv`.

The inventory is a baseline snapshot of the 3,723 files that existed before this audit package was written; by design it excludes the audit package itself. Those existing files total 193,703,384 bytes. All 3,723 were tracked. The mutually exclusive primary classifications are:

| Classification | Files |
|---|---:|
| A. Reusable source code | 6 |
| B. Canonical research results | 1,604 |
| C. Raw experimental evidence | 1,904 |
| D. Reproducible build products | 198 |
| E. Temporary, duplicate, stale, or incomplete artifacts | 11 |

## Build artifacts and preservation

`RESEARCH-ARTIFACT-MAP.tsv` records the report anchors, run configurations, source sets, validation level, and dependency links. The safe disposition for every group is preservation pending a separate reviewed migration:

| Existing group | Value and verified limitation | Recommendation |
|---|---|---|
| `build/exact-ip/phase01/` and `phase02/` | Canonical phase reports. Phase-02 abstract mathematical obligations are marked proved; actual KONT compatibility is explicitly blocked/deferred. The Phase-03 report's recorded Phase-01/02 SHA-256 values match the local files. | Preserve as canonical research history. |
| `build/exact-ip/phase03/` | 232 complete-width rows, source inventory, reports, partition/resume evidence, and a reconciled 18-name incomplete list. Model nonzero counts contain three defects documented below. | Preserve all files; do not use the reported counts as final. Keep partitions and partial outputs as raw forensic evidence. |
| `build/cgshop2027-study/` | Two 250-instance workload classifications and a dated heuristic preflight/retry. Preflight records that official verification was disabled and the broad benchmark used internal C++ checking only. Historical run HEADs differ from current `HEAD`. | Preserve manifests, reports, configs, per-trial JSON, and logs. They are not official-feasibility or exactness evidence. |
| `build/cleanup-baseline/` | A large bounded architecture/pilot audit with source/input manifests, trial records, charts, logs, build/test records, and before/after integrity files. Its report records 17/17 tests and validation outcomes at historical HEAD `f57bf22a...`; these are reported results, not rerun here. | Preserve the complete dependency bundle; do not detach its reports from raw evidence. |
| `build/heuristic-benchmark/` | Earlier Prompt-4 run and final comparison, with manifests, comparison tables, reproduction commands, configs, trial reports/logs, and solutions. The final report says 8/9 new candidates and 7/9 baselines were officially feasible; the heavy instance had no solution. | Preserve both versions and their raw evidence. Final comparison is a feasible-value report, not an optimality claim. |
| `build/ip-kont-prompt5-blocked-evidence/` | Config, selection metadata, and result report show `candidate_exists=false` and mode `unavailable`; no candidate solution was produced. | Preserve as negative/blocked capability evidence. |
| `build/pyutils-differential/` | 63 JSON candidate/instance/config artifacts. No top-level result report here establishes an aggregate validation outcome. | Preserve until its matching comparison/result record is located. |
| `build/bin/`, `CMakeFiles/`, root CMake files, `libcgshop_core.a`, `build/tests/`, `Testing/` | Local Mach-O executables, static library, cache, generated sources/dependencies, compilation database, and CTest temporary output. They are machine/toolchain-specific build products despite being tracked. Existing CTest metadata lists 20 tests; `LastTest.log` records 20/20 passed on Oct 25. | Regenerate only in a separately authorized, fresh location after source/result provenance is secured. No build was run here. |

The historical experiment reports generally contain commit IDs, configurations, source input hashes, and/or command records. An exact executable SHA is not consistently linked to each historic trial. This inventory therefore hashes current build executables, but does not claim that a current binary produced a past run.

## Preprocessing source recovery

All six source-like project tools under `build/` are captured in `SOURCE-PROMOTION-MAP.tsv`, with their own SHA-256, responsibilities, CLI, input/output paths, external dependencies, hard-coded paths, overwrite/error behavior, tests, and overlap:

- Promote the C++ census engine only after correcting the formulas and making output paths explicit and non-destructive.
- Retain the Python/official-pyutils census as a tested differential reference, not a second default writer.
- Promote the JSON/report serializer and reconciliation utility only with a schema contract, strict validation, and versioned outputs.
- Consolidate resume behavior rather than promoting `resume_census.py` and `fast_resume.cpp` as competing formula implementations.

No maintained source outside `build/` currently computes the exact Phase-03 census. `src/io/InstanceReader.cpp` and `src/core/Problem.cpp` provide local parsing/rasterization; `scripts/profile_instances.py` estimates workload from JSON geometry and `scripts/classify_contest_instances.py` classifies workload tiers. Neither computes the Phase-03 MILP census.

## Phase-03 independent findings

**Verified:** local `data/instances/` contains 250 `*.instance.json` files, all tracked. The ZIP has 250 instance members, and all 250 member hashes match the local file of the same basename. The census JSON inventory contains the exact 250 basenames and all recorded SHA-256 values match local sources. The 18 rows of `resume/INCOMPLETE.tsv` point to the matching local source path, hash, and byte size.

**Verified and independently reconciled:** `instances.tsv` has one header plus 232 unique rows; every row is 56 fields, has no empty fields, and all numeric cells parse as integers. Its names are a subset of the 250 expected names. The remaining set is 18 and is disjoint from the 232 completed names; their union is exactly the expected set. The per-row geometry invariants `N=Nx*Ny`, the directed-arc formula, coverage cardinality, and covered/uncovered-center sum all hold for those 232 rows.

The two malformed partition rows are `dke3097_19k_1d6.instance.json` (37 fields) and `pr1002_332k_2d12.instance.json` (21 fields). The four original partition files have 186 data rows total; those two are truncated. The three nonempty resume partition files contribute 48 full rows. Thus 184 full partition rows plus 48 full resumed rows produce the final 232 rows, while `completed.txt` records 234 unique names because it includes the two truncated rows.

`remaining.txt`, the incomplete TSV, and the resume result JSON agree on 18 names. The 18 are the 16 names in `missing-0.txt` plus the two truncated names above. In contrast, `missing.txt` and `missing-0.txt` through `missing-3.txt` are a stale 64-name resume partition: 48 names already occur in the final TSV and only 16 are genuinely incomplete. `resume_census.py` reads that stale `missing.txt`, not the current 18-name reconciliation. The zero-byte `instances-resume.tsv` and `instances-resume0.tsv` and the three-row `COMPLETED-NEW.tsv.tmp` are incomplete outputs. They are preserved, not repaired.

**Derived model-count defects:** coverage nonzeros omit the multiplicity across robots; visited-support nonzeros count only one endpoint per directed arc; and the root-supply count treats the expression `S_i` as though it were an explicit auxiliary variable without counting its defining row or variable. The exact derivation and corrected totals are in `CENSUS-CORRECTNESS-AUDIT.md`.

## Performance and maintainability summary

The 232 rows imply exactly 177,889,784,236 target-cell/cutter-cell pair iterations in the existing exhaustive coverage loops. The maximum row has 14,513,893,632 pairs; 81 rows exceed 100 million and 38 exceed one billion. These are operation counts from the existing rows, not wall-clock measurements. `N` reaches 33,720,835 and `A` reaches 134,860,004. Sixty-seven rows have `N<=100,000`; 12 of those are from resume outputs that write the formula directly, while 55 original-partition rows are eligible for the source's bounded enumeration. The other 165 larger rows use the formula. Thus the final `A_explicit` column has at most 55 independently enumerated values, not 67; the value itself carries no producer/provenance marker.

The exact coverage predicate and rectangular domain also make the expensive pair-loop coverage summaries unnecessary for ranking: for nonempty `R` and center-relative cutter `C0`, every `p-c` lies in `Q`; each target has exactly `|C0|` candidate centers; and one-robot incidence is `|R|*|C0|`. Distinct covered-center cardinality still depends on the set difference `R-C0`, but it is an optional diagnostic not used in the published rank keys.

`Problem::regionCells()` and `cutterCells()` rematerialize unordered sets on every call. `InstanceReader::readInstance()` validates both and its success log asks for `regionArea()`, which rasterizes the region again; the census then rasterizes both again. The C++ census additionally keeps `R`, `Cabs`, `C0`, target incidence counts, and all covered centers alive. The Python census stores per-target incidence sets. `fast_resume.cpp` flushes each row to a temporary output; the other census writers overwrite fixed outputs and do not provide equivalent checkpoint safety.

Clean-code, test/tooling, and documentation evidence is in `CLEAN-CODE-FINDINGS.md`. The most severe maintainability issue is copied model-count logic with copied errors and inconsistent resume inputs, not file size. The proposed structure and non-destructive remediation order are in `PROPOSED-REPOSITORY-LAYOUT.md`.

## Remediation priorities

1. **Correct and test one canonical model counter**: coverage is `kI`; visited support is `k(2N+2A)`; choose an explicit sparse `S_i` variable with its defining equality (or count the dense expanded expression exactly).
2. **Make resume provenance unambiguous**: use the reconciled 18-name source list, strictly validate row widths/values/hashes, and write only to new versioned output paths. Preserve the existing 232-row census and all partial evidence.
3. **Promote and test the preprocessing pipeline before any rerun or migration**: share the count formulas, verify C++ and pyutils paths on small fixtures, independently validate every completed row and source hash, then run a future complete census only under a separately authorized prompt.

No cleanup, migration, implementation, Prompt A1, or Prompt 03-R2 was started.
