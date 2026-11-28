# CG:SHOP 2027 Local Repository Baseline — Phase 01

## Repository state

- **Repository root:** `/Users/amirpartovi/Desktop/Codes/cgshop2027`
- **Branch:** `main` (`main...origin/main` at inspection; no branch switch performed)
- **HEAD:** `4624fe2df0f11e1dc855fe92c013f279e61a2ede`
- **Initial state:** clean. The required initial `git status --short --branch`,
  `git diff --stat`, and `git diff --name-only` showed no changes.
- **Pre-existing modified files:** none.
- **Pre-existing untracked files:** none.
- **Ignored existing workspace data:** `.venv/` and `build/` are excluded by
  `.gitignore`. The requested report path did not exist before this report was
  created.
- **Files changed in this phase:** only this report. No production source,
  configuration, documentation, or dataset files were modified.

## Official problem semantics verified

The official competition problem page's **Problem Description** and **Instance
Format** tabs were read directly, and checked against the official verifier and
solution schema in `CG-SHOP/pyutils27` at pinned upstream commit
`80ce533adc3a09cd90e3bf74666f26a85a8bc367` (the local dependency documentation
identifies this as release `v0.2.0`).

Primary sources:

- [Official problem description](https://cgshop.ibr.cs.tu-bs.de/competition/cg-shop-2027/problem-description)
- [Official instance and solution format](https://cgshop.ibr.cs.tu-bs.de/competition/cg-shop-2027/instance-format)
- [Official verifier, pinned commit](https://github.com/CG-SHOP/pyutils27/blob/80ce533adc3a09cd90e3bf74666f26a85a8bc367/src/cgshop2027_pyutils/verify.py)
- [Official tour/solution schema, pinned commit](https://github.com/CG-SHOP/pyutils27/blob/80ce533adc3a09cd90e3bf74666f26a85a8bc367/src/cgshop2027_pyutils/schemas/solution.py)
- [Official pyutils README](https://github.com/CG-SHOP/pyutils27/blob/80ce533adc3a09cd90e3bf74666f26a85a8bc367/README.md)

Verified details:

1. An instance defines a target polyomino region (possibly with holes), a
   polyomino cutter, its identified center, and a positive cutter count `k`.
2. A feasible solution has exactly `k` cutter trajectories, one per cutter.
   The trajectories collectively cover the entire target region.
3. Each trajectory is a closed rectilinear path. The solution schema gives the
   center's corner points; coordinates are integers, each consecutive segment
   (including the closing segment) is axis-parallel. A trajectory with one
   point is a stationary cutter.
4. The path closes implicitly: the cutter travels from the last listed point
   back to the first. Later revisits are allowed; immediately repeating a
   point, including across closure, is rejected.
5. Turning points must be integer-coordinate points. The official statement
   explicitly says this is a restriction for multiple cutters.
6. Paths need not stay in the target region. The official statement permits
   trajectories to leave the region fully.
7. Inter-cutter collisions and overlapping trajectories are permitted
   arbitrarily; the official statement says there are no extra constraints.
8. The objective is to minimize the longest of the `k` trajectories.
9. **Coverage:** at center position `q`, the cutter footprint is the cutter
   translated so its identified center lands at `q`. The verifier rasterizes
   both region and cutter into unit cells and checks that every target cell
   belongs to the union of the translated cutter cells swept by all tours.
   During motion, the verifier accounts for the complete center segment,
   including positions between the listed corners. Its implementation marks
   the segment's lattice anchors and dilates them by the cutter. The verifier
   documents why continuous motion adds no cells beyond the endpoint
   placements for each unit axis-parallel move: translating a union of unit
   cells through one grid unit sweeps the union of the two endpoint
   translations. Thus checking only the stationary footprints at listed
   corners would be wrong; checking every integer anchor along each edge,
   including the closing edge, matches the verifier's swept-cell result.
10. **Length:** for each closed tour, sum `|dx| + |dy|` on every edge, including
    the implicit last-to-first edge. The objective is the maximum of those
    lengths. A one-point stationary tour has length zero.
11. **Solution file:** a JSON object with `content_type: "CGSHOP2027_Solution"`,
    matching `instance_uid`, and `tours` containing exactly `k` objects. Each
    tour has parallel integer arrays `x` and `y`, of equal nonzero length.
    `meta` is optional and free-form. Files in an uploaded solution archive
    use the `.solution.json` suffix. The first-to-last closure is implicit; no
    duplicate closing point is required or permitted as an immediate repeat.

The distinction is important: the stationary footprint is the cutter shape at
one center position; movement sweeps the union of placements along the path.
For long integer rectilinear edges, intermediate center positions contribute
coverage. Route length measures center travel, not the footprint area.

## Current local implementation

### Architecture and heuristic

- `src/main.cpp` reads and validates configuration and the instance, dispatches
  a solver, validates the completed candidate, then writes a solution and
  result/config reports.
- `Problem` (`src/core/Problem.*`) owns parsed geometry and coverage checking;
  `Solution` (`src/core/Solution.*`) validates tour count, integer point
  routes, closure/rectilinearity, and computes closed length and makespan.
- Algorithms implement the `BaseAlgorithm::solve(timeout)` interface
  (`src/algorithms/BaseAlgorithm.h`). `TourConstruction` provides shared
  coverage anchors, route construction, and improvement routines. The writer
  (`src/io/SolutionWriter.cpp`) validates before emitting output.
- Default public mode is `heuristic`; it dispatches to `HybridSolver`. The
  default hybrid portfolio starts with a partition candidate, may try
  Frederickson/MSTC, and runs bounded LNS improvement. This is heuristic, with
  no optimality proof. The public `decompose` mode is also a heuristic.
- `--algorithm` is a legacy heuristic-component override, accepted only in
  heuristic mode. Explicit `--algorithm ilp` dispatches to `IlpAlgorithm`.

### `ilp`, `ip-kont`, and exact-solver status

- **`--algorithm ilp`:** the legacy C++ path builds a *vertical-column
  assignment surrogate*. It groups the generated coverage anchors by x
  coordinate, assigns each entire column to one cutter, and minimizes a
  maximum summed proxy cost (`2 * column vertical span + 2`). It then sorts
  assigned anchors, reconstructs routes, and validates the result. The proxy
  does not encode route order or exact closed-tour Manhattan makespan and does
  not prove an original-objective lower bound or optimum. The output metadata
  marks the backend/model and `ip_kont_exact_for_original_objective=false`.
- If this surrogate is disabled, exceeds its configured column cap, cannot
  launch/complete KONT, or yields no complete feasible candidate,
  `IlpAlgorithm::solve` explicitly falls back to the validated
  `PartitioningAlgorithm` candidate and records the fallback metadata.
- **`--mode ip-kont`:** this is a separate public mode. `main.cpp` returns an
  `unavailable` result before starting the solver deadline, logs that the
  verified exact closed-tour model is not implemented, writes no solution, and
  exits unsuccessfully. It does not call KONT and has no heuristic fallback.
  The Python solver policy also exposes this mode as unavailable.
- **Exact closed-tour MILP:** none is implemented. `docs/ip-kont-formulation.md`
  is explicitly a mathematical proposal, not generated model code or proof of
  implementation correctness. The separate `scripts/ilp_coverage.py` is a
  bounded static placement-cover experiment using Gurobi; its own docstring
  says its selected-placement objective is not a proof-grade bound on
  closed-tour makespan because routes can cover cells while traversing.
- The default config permits the legacy surrogate (`exact_solving_policy:
  ip_kont_surrogate`, unlimited candidate cap), but this configuration does
  not make it an exact solver.

### KONT discovery and runtime limits

- CMake calls `find_program(KONT_CMD_EXECUTABLE NAMES kont_cmd PATHS
  /Applications/kont72/bin)` and, if found, embeds the resolved executable path
  as `CGSHOP_KONT_CMD` for the C++ core. The current local `build/CMakeCache.txt`
  resolves it to `/Applications/kont72/bin/kont_cmd`, and that executable is
  present on this machine.
- `config/default.json` sets per-instance and per-algorithm timeouts to 10
  seconds, KONT timeout to 30 seconds, memory limit to 2048 MiB, and no global
  deadline. `RuntimeConfig` loads/validates these settings; CLI options can
  override them.
- For a solver invocation, `main.cpp` caps runtime by the minimum of the
  instance, algorithm, and configured global deadline. It installs a hard
  `SIGALRM`/`ITIMER_REAL` watchdog. Cooperative search has an earlier
  `ExecutionControl` deadline, reserving `min(5 seconds, max(0.25 seconds,
  20% of the timeout))` for validation/output/fallback. If heuristic search
  throws on cooperative cancellation before returning a candidate, the main
  orchestration may run partition fallback in that reserve; the hard alarm
  still bounds the process. The `ip-kont` unavailable branch precedes these
  solver timers.
- The KONT child is bounded by the requested algorithm timeout, configured
  `ip_kont_timeout_seconds`, and remaining parent deadline (with a small
  parent-finalization margin when the KONT cap equals the algorithm cap);
  timeout or parent cancellation kills the child process group.
- C++ applies `RLIMIT_AS` where supported, but explicitly skips direct
  enforcement on macOS. This checkout is macOS. Python batch/benchmark runners
  enforce wall-clock and sampled aggregate process-tree RSS limits, checking
  approximately every 50 ms; sampling is not an exact peak-memory guarantee.
  The standalone C++ invocation therefore does not itself enforce the
  configured memory cap on this platform.

## Dataset and Git tracking

- `data/instances/`: 250 `*.instance.json` files, all Git-tracked.
- `cgshop2027_instances.zip`: Git-tracked. Its 250 instance JSON entries have
  exactly the same basenames and SHA-256 contents as `data/instances/` (250
  identical; zero differing). The archive also contains additional bundled
  assets.
- `data/test/`: 73 `*.instance.json` files, all Git-tracked.
- `tests/fixtures/instances/`: 5 Git-tracked instance fixtures.
- `data/test/README.md` says its instance files are ignored, but actual
  `git ls-files` reports all 73 as tracked; `.gitignore` has no rule for these
  files. The documentation statement is inaccurate for this checkout.

## Important implementation risks

- The current `ilp` column-cost objective is only a surrogate for the original
  route objective. A feasible reconstructed candidate does not make the
  surrogate cost a valid makespan bound or establish optimality.
- Any real route model must include coverage encountered along edges, the
  implicit closing edge, per-cutter route connectivity/continuity, and the
  maximum of the actual closed-tour lengths. A static-vertex-only coverage
  model or disconnected Eulerian cycles would not represent a single valid
  cutter tour.
- The formulation proposal's finite grid scales with the combined region and
  cutter bounding boxes, which can be much larger than the number of target
  cells. Route, connectivity, and flow variables can therefore be large.
  KONT's support, numerical behavior, and practical scaling for such a model
  remain unverified. Existing C++ geometry uses `int`; model indices,
  coefficients, and products will need checked wide arithmetic.
- The production solver's official semantics depend on preserving the
  distinction between proposal, candidate, internal validation, official
  verification, and proof status. Do not mark the `ip-kont` mode available
  based only on the legacy `ilp` path or a KONT installation.

## Components and files to preserve

No implementation changes were made. Future work should preserve the current
contracts and existing user data in:

- `src/core/Problem.*`, `Point.*`, `Polyomino.*`, `GeometryUtils.*`,
  `Solution.*`, `SolverResult.*`, `RuntimeConfig.*`, and `ExecutionControl.*`;
- `src/algorithms/BaseAlgorithm.h`, `TourConstruction.*`, and existing
  heuristic algorithms, including their validation and fallback metadata;
- `src/io/InstanceReader.*`, `SolutionReader.*`, and `SolutionWriter.*`;
- `src/main.cpp`, `config/solver_modes.json`, `config/default.json`, and
  Python runtime/policy/result-reporting interfaces;
- `tests/`, `docs/ip-kont-formulation.md`, all tracked instance/fixture files,
  `data/test/master-table.tsv`, and `cgshop2027_instances.zip`.

## Unresolved uncertainty

The official task, verifier, tour length, coverage, and file-format semantics
requested for this audit are resolved from the official sources above. What
remains unverified is implementation feasibility: KONT's suitability for the
proposed full route model, numerical and variable limits, and performance on
real instances. No exact model was run or claimed. No source or production
solver was modified or executed in this phase.
