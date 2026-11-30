#pragma once

#include "LinearModel.h"

#include <map>
#include <optional>
#include <string>
#include <vector>

namespace cgshop::solvers::scip {

struct ScipAuditResult {
    bool passed = false;
    std::string fingerprint;
    std::optional<double> fingerprint_seconds;
    std::vector<std::string> diagnostics;
};

struct ScipSolveConfig {
    int threads = 1;
    std::optional<double> time_limit;
    std::optional<long long> node_limit;
    std::optional<double> objective_limit;
    bool build_only_profile = false;
};

enum class ScipTermination {
    Optimal,
    Feasible,
    Infeasible,
    Unbounded,
    InfeasibleOrUnbounded,
    TimeLimit,
    NodeLimit,
    MemoryLimit,
    SolutionLimit,
    GapLimit,
    Interrupted,
    NumericalFailure,
    SolverError,
    Unknown
};

struct ScipSolveResult {
    ScipTermination termination = ScipTermination::Unknown;
    std::string status_name;
    bool incumbent_exists = false;
    bool optimality_proven = false;
    std::optional<double> primal_objective;
    std::optional<double> dual_bound;
    std::optional<double> absolute_gap;
    std::optional<double> relative_gap;
    std::optional<double> elapsed_seconds;
    std::optional<long long> node_count;
    double primal_feasibility_tolerance = 0.0;
    std::optional<double> recomputed_objective;
    std::map<std::string, double> raw_values;
    std::string fingerprint;
    std::string library_path;
    std::optional<double> model_construction_seconds;
    std::optional<double> solve_seconds;
    std::optional<double> extraction_seconds;
    std::optional<double> environment_initialization_seconds;
    std::optional<double> variable_construction_seconds;
    std::optional<double> constraint_construction_seconds;
    std::optional<double> original_problem_audit_seconds;
    std::optional<double> fingerprint_seconds;
    std::optional<double> initial_audit_seconds;
    std::optional<int> scip_variable_count;
    std::optional<int> scip_constraint_count;
    bool optimization_started = false;
    bool presolve_only_profile = false;
    bool presolve_boundary_violation = false;
    int presolve_api_call_count = 0;
    int forbidden_solve_api_call_count = 0;
    std::optional<int> presolve_return_code;
    std::optional<int> cleanup_return_code;
    std::string presolve_stage_before;
    std::string presolve_stage_after;
    std::optional<std::string> presolve_status_after;
    std::optional<double> presolve_seconds;
    std::optional<int> post_presolve_variable_count;
    std::optional<int> post_presolve_constraint_count;
    std::optional<int> post_presolve_fixed_variable_count;
    std::vector<std::string> errors;
};

class ScipBackend {
public:
    explicit ScipBackend(ScipSolveConfig config = {});

    ScipAuditResult audit(const LinearModel& model) const;
    ScipSolveResult solve(const LinearModel& model);
    ScipSolveResult presolve_only(const LinearModel& model);

private:
    ScipSolveResult execute(const LinearModel& model, bool presolve_only);

    ScipSolveConfig config_;
};

std::string termination_name(ScipTermination termination);

} // namespace cgshop::solvers::scip
