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
    std::vector<std::string> diagnostics;
};

struct ScipSolveConfig {
    int threads = 1;
    std::optional<double> time_limit;
    std::optional<long long> node_limit;
    std::optional<double> objective_limit;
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
    std::vector<std::string> errors;
};

class ScipBackend {
public:
    explicit ScipBackend(ScipSolveConfig config = {});

    ScipAuditResult audit(const LinearModel& model) const;
    ScipSolveResult solve(const LinearModel& model);

private:
    ScipSolveConfig config_;
};

std::string termination_name(ScipTermination termination);

} // namespace cgshop::solvers::scip
