# A5-02 Future Solver Protocol Specification

This protocol is for A5-03 and is not executed by A5-02.

## 1. Environment record
Record CPU model and core count, RAM capacity, operating system and kernel, Python/package versions, solver name and exact version, thread count, precision/numerical settings, and environment variables that affect execution.

## 2. Cold-run controls
Use one fresh process per experiment. Record whether a run is cold or warm. Pre-register repetitions and do not mix interrupted runs with completed measurements. Random seeds and solver parameters must be explicit where supported.

## 3. Model-construction measurements
Before solver invocation, record instance hash, exact formulation source revision, build wall time, variables by type, rows, nonzeros by family, export wall time, exported model size and hash, peak resident memory, and construction failure details.

## 4. Solver measurements
Record presolve status and time, root relaxation time and bound, node count, incumbent objective, best bound, absolute and relative gaps, solver wall time, peak RSS, termination reason, numerical warnings, feasibility/infeasibility/unbounded status, and verified solution outcome.

## 5. Limits and paired comparison
Apply identical thread counts, time limits, memory limits, presolve settings, and solver versions to general-integer and binary-expanded runs of the same instance. Maintain source instance hash and formulation source hash. Preserve raw solver logs.

## 6. Interpretation boundary
Report construction and solve results separately. A timeout is not infeasibility or hardness. A larger formulation may solve faster under a particular solver and configuration. Structural size is a covariate, not a measured performance conclusion.

## 7. Completion requirements
Reconcile exact model and source hashes, distinguish completed and interrupted runs, archive machine metadata and logs, and publish raw measurements before aggregation.
