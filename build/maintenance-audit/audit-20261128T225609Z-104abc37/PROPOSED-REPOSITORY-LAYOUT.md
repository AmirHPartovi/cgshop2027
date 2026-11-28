# Proposed repository layout and non-destructive migration plan

This is a target proposal only. No existing artifact was moved, deleted, renamed, or rewritten. In particular, do not apply the proposed `build/` ignore policy during this audit: the current build tree and cache contents are tracked, and their evidence dependencies have not yet been migrated.

## Target layout

```text
src/                         Production C++ implementation
  core/
  io/
  algorithms/
tools/
  instance_census/            Maintained census, report generation, reconciliation
scripts/                      Maintained project automation and benchmark runners
tests/
  ...                         Unit/integration tests including census fixtures
data/
  instances/                  Explicit official instance source set
  test/                       Explicit local benchmark/reference inputs
  reference/                  Only data whose provenance/license is recorded
research/
  phase01/
  phase02/
  phase03/
  audits/
  benchmarks/
  archive/                    Raw evidence and historical run bundles
build/                        Local generated CMake/build output, ignored by Git
```

### Architectural decisions

- Keep current headers under `src/` unless a stable public interface is established. A new `include/` tree is not justified by current CMake's `target_include_directories(cgshop_core PUBLIC src)` and should not be introduced only to mirror a conventional layout.
- Put maintained census tools under `tools/instance_census/`; do not keep operational census code in `build/`.
- Keep automated project workflows in `scripts/`, with a shared library only where multiple scripts truly share behavior.
- Keep fixtures and behavioral tests under `tests/`. Add census tests before moving any source.
- Preserve the currently tracked `data/instances/` and `data/test/` until a separate data-governance decision establishes whether those tracked datasets are canonical, generated, or redistributable. Their current tracked status is a fact; do not silently make them ignored.
- Move canonical reports/manifests only after their inputs, code/version, configuration, integrity records, and external validation dependencies are mapped. Move raw trial/config/log evidence together under `research/archive/` or a named experiment directory.
- Make `build/` a local generated-output directory only in a separately reviewed Git migration that first preserves historic evidence and updates ignore policy. Do not blanket-delete or untrack its contents in this phase.

## Source promotion map

The row-level map, hashes, interfaces, overwrite semantics, test status, and proposed destinations are in `SOURCE-PROMOTION-MAP.tsv`. Proposed grouping:

| Existing source | Proposed maintained location | Gate before promotion |
|---|---|---|
| `build/exact-ip/phase03/census.cpp` | `tools/instance_census/census.cpp` | Correct `kI`, visited-support, and supply counts; output directory/overwrite policy; strict nonzero failure status; checked arithmetic and fixture tests. |
| `build/exact-ip/phase03/census.py` | `tools/instance_census/pyutils_reference.py` | Keep as an independent official-pyutils oracle only; remove shared output collision and test parity against the canonical implementation. |
| `build/exact-ip/phase03/make_outputs.py` | `tools/instance_census/build_report.py` | Separate serialization from census computation; version schema; never replace canonical output implicitly. |
| `build/exact-ip/phase03/resume/reconcile.py` | `tools/instance_census/reconcile.py` | Validate complete row width, numeric fields, source path/hash, duplicates, and expected set; explicit output directory. |
| `build/exact-ip/phase03/resume_census.py` | Do not promote unchanged; fold a safe resume interface into the canonical tool | It reads stale `missing.txt`, overwrites a fixed TSV, and duplicates formula logic. |
| `build/exact-ip/phase03/resume/fast_resume.cpp` | Do not promote as a second engine; preserve its streaming/temp-write pattern if needed | It duplicates formulas, repeats loops, has fixed paths, and always fills `A_explicit` with formula output. |

## Build-group preservation and disposition

| Current group | Proposed destination or action |
|---|---|
| `build/exact-ip/phase01/REPORT.md`, `phase02/REPORT.md`, `phase02/MATHEMATICAL-STATUS-ADDENDUM.md` | Preserve as canonical phase history under `research/phase01/` and `research/phase02/`, retaining all hashes and cross-references. |
| Phase-03 `REPORT.md`, `instances.tsv`, `census.json`, `remaining.txt`, `resume/INCOMPLETE.tsv`, `resume/RESUME-RESULTS.json` | Preserve under `research/phase03/` as a clearly labeled incomplete, formula-defective historical result. Do not replace these files with corrected future output. |
| Phase-03 partition TSVs, resumed TSVs, partial `.tmp`, stale `completed.txt`, `missing*.txt`, preserved copies | Preserve as raw evidence under a Phase-03 run archive. Mark stale/duplicate/truncated status in its manifest; no deletion based only on extension or location. |
| Phase-03 executables `census`, `fast_resume` | Keep as historical machine-specific products until a clean source/build recipe and historical run relationship are checked; later regenerate into a new build path. |
| `build/cgshop2027-study/` | Preserve classification manifests, feature reports, preflights, per-instance candidates, configs, and logs as named study runs; keep failed/no-trial preflight distinct from retry. |
| `build/cleanup-baseline/` | Archive the full audit bundle together: reports, integrity ledgers, manifests, per-trial records, configs, solutions, logs, and plots. |
| `build/heuristic-benchmark/` | Preserve both Prompt-4 attempts as versioned result bundles, with final comparison linked to the exact baseline, source manifest, configs, and trial outputs. |
| `build/ip-kont-prompt5-blocked-evidence/` | Retain as a small canonical blocked-result/config/selection bundle. |
| `build/pyutils-differential/` | Retain candidates and their source instances/configs; recover or write a separate aggregate result summary only in a future authorized audit. |
| `build/CMakeCache.txt`, `CMakeFiles/`, `compile_commands.json`, Makefiles, `libcgshop_core.a`, `build/bin/`, `build/tests/`, `Testing/` | Reproducible build/test products. Preserve current tracked copies until source mapping and evidence migration are complete; regenerate in a fresh path later. |

The complete 3,723-file path/hash/classification list is `BUILD-INVENTORY.tsv`. Every group recommendation is preservation-first; no file is presently classified as safe to delete.

## Exact remediation order

1. **Freeze the baseline:** keep all current files and Git state unchanged; retain the inventory hashes and current source lists. The supplied snapshot matches local `HEAD`, and the initial index/worktree were clean.
2. **Specify and test count equations:** correct coverage to `kI`; count both endpoint rows per directed arc; select the sparse explicit `S_i` form and include its `k` variables, `k` defining rows, and `k(N+1)` coefficients. Add focused tests for each family and for `U=0`.
3. **Consolidate source and output contracts:** select one canonical census engine and one serializer; keep pyutils as a differential implementation. Add explicit input/output arguments, source-hash validation, no-overwrite/versioned output directories, strict schema/error checks, and resumable row checkpoints.
4. **Reconcile input lists without modifying evidence:** preserve the existing 232-row result; use the verified 18-name `remaining.txt`/`INCOMPLETE.tsv` set for a future continuation, not the 64-name `missing.txt`. Recompute the two malformed rows from their source only in a new output set and validate all newly generated records before merge.
5. **Validate the complete result in a future authorized task:** independently verify all 250 unique source paths/hashes, exact row widths and numeric fields, C++ versus pyutils small-fixture parity, all geometry/cardinality invariants, and every corrected model count. Keep the prior result as historical evidence.
6. **Promote canonical research artifacts:** after complete verification, copy the new report/tables/source manifest into `research/phase03/`, with hash links to code, config, dataset, verifier version, and raw run evidence. Keep logs, trial outputs, and configs together in a named archive.
7. **Only then migrate tracked generated outputs:** review Git history and ownership for the currently tracked `build/` and `.cache/` content. In a separate user-authorized change, establish the final `build/` and `.cache/` ignore policy and handle tracked historical evidence explicitly. Do not treat all build-directory files as disposable.

No migration or cleanup was executed here, and Prompt A1 / Prompt 03-R2 was not started.
