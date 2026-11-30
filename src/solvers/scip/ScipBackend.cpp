#include "ScipBackend.h"

#include <scip/cons_linear.h>
#include <scip/scip.h>
#include <scip/scipdefplugins.h>
#include <scip/pub_var.h>
#include <scip/pub_cons.h>

#include <cmath>
#include <chrono>
#include <dlfcn.h>
#include <iomanip>
#include <sstream>
#include <stdexcept>

namespace cgshop::solvers::scip {

namespace {

struct ScipEnvironment {
    SCIP* scip = nullptr;

    ScipEnvironment()
    {
        require(SCIPcreate(&scip), "SCIPcreate");
        require(SCIPincludeDefaultPlugins(scip), "SCIPincludeDefaultPlugins");
    }

    ~ScipEnvironment()
    {
        if(scip != nullptr)
            SCIPfree(&scip);
    }

    static void require(SCIP_RETCODE code, const char* operation)
    {
        if(code != SCIP_OKAY)
            throw std::runtime_error(std::string("SCIP error in ") + operation +
                                     " (retcode " + std::to_string(static_cast<int>(code)) + ")");
    }
};

double exact_double(std::int64_t value)
{
    return static_cast<double>(value);
}

bool nearly_equal(double left, double right, double tolerance = 1e-9)
{
    if(left == right)
        return true;
    return std::abs(left - right) <= tolerance;
}

std::string scip_library_path()
{
    Dl_info info;
    if(dladdr(reinterpret_cast<const void*>(SCIPcreate), &info) != 0 &&
       info.dli_fname != nullptr)
        return info.dli_fname;
    return "unresolved";
}

} // namespace

ScipBackend::ScipBackend(ScipSolveConfig config) : config_(config)
{
    if(config_.threads < 1)
        throw std::invalid_argument("SCIP thread count must be at least one");
}

ScipAuditResult ScipBackend::audit(const LinearModel& model) const
{
    ScipAuditResult audit;
    audit.fingerprint = canonical_model_fingerprint(model);

    // Audit is a structural reference implementation and is kept independent
    // of the solve lifecycle. It validates the parsed IR before SCIP objects
    // are constructed. Actual SCIP objects are audited after construction.
    if(model.variables.empty())
        audit.diagnostics.emplace_back("LinearModel contains no variables");
    if(model.instance_identity.empty() &&
       !model.allow_empty_instance_identity)
        audit.diagnostics.emplace_back("LinearModel instance_identity is empty");
    if(model.source_sha256.size() != 64)
        audit.diagnostics.emplace_back("LinearModel source_sha256 is malformed");
    for(const auto& item : model.constraints)
    {
        const LinearConstraint& constraint = item.second;
        if(constraint.coefficients.empty())
            audit.diagnostics.emplace_back("constraint " + constraint.id +
                                           " has no coefficients");
        for(const auto& coefficient : constraint.coefficients)
        {
            if(model.variables.find(coefficient.first) == model.variables.end())
                audit.diagnostics.emplace_back("constraint " + constraint.id +
                                               " references unknown variable " +
                                               coefficient.first);
        }
    }
    audit.passed = audit.diagnostics.empty();
    return audit;
}

ScipSolveResult ScipBackend::solve(const LinearModel& model)
{
    ScipSolveResult result;
    result.fingerprint = canonical_model_fingerprint(model);
    result.library_path = scip_library_path();

    ScipAuditResult initial_audit = audit(model);
    if(!initial_audit.passed)
    {
        result.errors = initial_audit.diagnostics;
        result.status_name = "model audit failed";
        result.termination = ScipTermination::SolverError;
        return result;
    }

    try
    {
        const auto model_construction_start = std::chrono::steady_clock::now();
        ScipEnvironment environment;
        SCIP* scip = environment.scip;
        SCIPsetMessagehdlrQuiet(scip, TRUE);

        ScipEnvironment::require(SCIPcreateProbBasic(scip, "rooted_flow_ir"), "SCIPcreateProbBasic");
        ScipEnvironment::require(
            SCIPsetObjsense(
                scip,
                model.objective.sense == ObjectiveSense::Minimize
                    ? SCIP_OBJSENSE_MINIMIZE
                    : SCIP_OBJSENSE_MAXIMIZE),
            "SCIPsetObjsense");
        ScipEnvironment::require(
            SCIPsetIntParam(scip, "parallel/maxnthreads", config_.threads),
            "set parallel/maxnthreads");
        ScipEnvironment::require(
            SCIPsetBoolParam(scip, "randomization/permutevars", FALSE),
            "set randomization/permutevars");
        if(config_.time_limit)
            ScipEnvironment::require(
                SCIPsetRealParam(scip, "limits/time", *config_.time_limit),
                "set limits/time");
        if(config_.node_limit)
            ScipEnvironment::require(
                SCIPsetLongintParam(scip, "limits/nodes", *config_.node_limit),
                "set limits/nodes");
        if(config_.objective_limit)
            ScipEnvironment::require(
                SCIPsetRealParam(scip, "limits/objective", *config_.objective_limit),
                "set limits/objective");

        ScipEnvironment::require(
            SCIPgetRealParam(scip, "numerics/feastol",
                             &result.primal_feasibility_tolerance),
            "get numerics/feastol");

        std::map<std::string, SCIP_VAR*> variables;
        for(const auto& item : model.variables)
        {
            const LinearVariable& variable = item.second;
            SCIP_VARTYPE vartype = SCIP_VARTYPE_CONTINUOUS;
            if(variable.domain == VariableDomain::Binary)
                vartype = SCIP_VARTYPE_BINARY;
            else if(variable.domain == VariableDomain::GeneralInteger)
                vartype = SCIP_VARTYPE_INTEGER;

            SCIP_Real lower = exact_double(variable.lower_bound);
            SCIP_Real upper = variable.upper_bound
                                  ? exact_double(*variable.upper_bound)
                                  : SCIPinfinity(scip);
            SCIP_Real objective = 0.0;
            auto objective_found = model.objective.coefficients.find(variable.id);
            if(objective_found != model.objective.coefficients.end())
                objective = exact_double(objective_found->second);

            SCIP_VAR* scip_variable = nullptr;
            ScipEnvironment::require(
                SCIPcreateVarBasic(scip, &scip_variable, variable.id.c_str(),
                                   lower, upper, objective, vartype),
                ("create variable " + variable.id).c_str());
            ScipEnvironment::require(
                SCIPaddVar(scip, scip_variable),
                ("add variable " + variable.id).c_str());
            variables.emplace(variable.id, scip_variable);
            ScipEnvironment::require(
                SCIPreleaseVar(scip, &scip_variable),
                ("release variable " + variable.id).c_str());
        }

        std::vector<SCIP_CONS*> constraints;
        constraints.reserve(model.constraints.size());
        for(const auto& item : model.constraints)
        {
            const LinearConstraint& constraint = item.second;
            std::vector<SCIP_VAR*> constraint_variables;
            std::vector<SCIP_Real> constraint_coefficients;
            constraint_variables.reserve(constraint.coefficients.size());
            constraint_coefficients.reserve(constraint.coefficients.size());
            for(const auto& coefficient : constraint.coefficients)
            {
                SCIP_VAR* variable = variables.at(coefficient.first);
                constraint_variables.push_back(variable);
                constraint_coefficients.push_back(exact_double(coefficient.second));
            }

            SCIP_Real lhs = -SCIPinfinity(scip);
            SCIP_Real rhs = SCIPinfinity(scip);
            if(constraint.sense == ConstraintSense::Equal)
            {
                lhs = exact_double(constraint.rhs);
                rhs = exact_double(constraint.rhs);
            }
            else if(constraint.sense == ConstraintSense::LessEqual)
                rhs = exact_double(constraint.rhs);
            else
                lhs = exact_double(constraint.rhs);

            SCIP_CONS* scip_constraint = nullptr;
            ScipEnvironment::require(
                SCIPcreateConsBasicLinear(
                    scip,
                    &scip_constraint,
                    constraint.id.c_str(),
                    static_cast<int>(constraint_variables.size()),
                    constraint_variables.data(),
                    constraint_coefficients.data(),
                    lhs,
                    rhs),
                ("create constraint " + constraint.id).c_str());
            ScipEnvironment::require(
                SCIPaddCons(scip, scip_constraint),
                ("add constraint " + constraint.id).c_str());
            constraints.push_back(scip_constraint);
        }

        if(model.objective.constant != 0)
            ScipEnvironment::require(
                SCIPaddOrigObjoffset(scip, exact_double(model.objective.constant)),
                "SCIPaddOrigObjoffset");

        // Audit the original problem before transformation/presolve.
        int actual_variable_count = SCIPgetNVars(scip);
        if(actual_variable_count != static_cast<int>(model.variables.size()))
            result.errors.emplace_back("SCIP variable count differs from LinearModel");
        SCIP_VAR** actual_variables = SCIPgetVars(scip);
        std::map<std::string, SCIP_VAR*> actual_by_name;
        for(int i = 0; i < actual_variable_count; ++i)
        {
            SCIP_VAR* variable = actual_variables[i];
            const char* name = SCIPvarGetName(variable);
            if(name == nullptr)
            {
                result.errors.emplace_back("SCIP variable has no name");
                continue;
            }
            std::string variable_id(name);
            if(!actual_by_name.emplace(variable_id, variable).second)
                result.errors.emplace_back("SCIP duplicate variable name: " + variable_id);
            auto found = model.variables.find(variable_id);
            if(found == model.variables.end())
            {
                result.errors.emplace_back("SCIP extra variable: " + variable_id);
                continue;
            }
            const LinearVariable& reference = found->second;
            SCIP_VARTYPE vartype = SCIPvarGetType(variable);
            if((reference.domain == VariableDomain::Binary && vartype != SCIP_VARTYPE_BINARY) ||
               (reference.domain == VariableDomain::GeneralInteger && vartype != SCIP_VARTYPE_INTEGER) ||
               (reference.domain == VariableDomain::Continuous && vartype != SCIP_VARTYPE_CONTINUOUS))
                result.errors.emplace_back("SCIP variable domain mismatch: " + variable_id);
            if(!nearly_equal(SCIPvarGetLbOriginal(variable), exact_double(reference.lower_bound)))
                result.errors.emplace_back("SCIP lower bound mismatch: " + variable_id);
            double reference_upper = reference.upper_bound
                                         ? exact_double(*reference.upper_bound)
                                         : SCIPinfinity(scip);
            if(!nearly_equal(SCIPvarGetUbOriginal(variable), reference_upper))
                result.errors.emplace_back("SCIP upper bound mismatch: " + variable_id);
            double reference_objective = 0.0;
            auto objective_found = model.objective.coefficients.find(variable_id);
            if(objective_found != model.objective.coefficients.end())
                reference_objective = exact_double(objective_found->second);
            if(!nearly_equal(SCIPvarGetObj(variable), reference_objective))
                result.errors.emplace_back("SCIP objective coefficient mismatch: " + variable_id);
        }
        for(const auto& item : model.variables)
        {
            if(actual_by_name.find(item.first) == actual_by_name.end())
                result.errors.emplace_back("SCIP missing variable: " + item.first);
        }

        int actual_constraint_count = SCIPgetNConss(scip);
        if(actual_constraint_count != static_cast<int>(model.constraints.size()))
            result.errors.emplace_back("SCIP constraint count differs from LinearModel");
        SCIP_CONS** actual_constraints = SCIPgetConss(scip);
        std::map<std::string, SCIP_CONS*> actual_constraints_by_name;
        for(int i = 0; i < actual_constraint_count; ++i)
        {
            SCIP_CONS* constraint = actual_constraints[i];
            const char* name = SCIPconsGetName(constraint);
            if(name == nullptr)
            {
                result.errors.emplace_back("SCIP constraint has no name");
                continue;
            }
            std::string constraint_id(name);
            if(!actual_constraints_by_name.emplace(constraint_id, constraint).second)
                result.errors.emplace_back("SCIP duplicate constraint name: " + constraint_id);
            auto found = model.constraints.find(constraint_id);
            if(found == model.constraints.end())
            {
                result.errors.emplace_back("SCIP extra constraint: " + constraint_id);
                continue;
            }
            const LinearConstraint& reference = found->second;
            if(!nearly_equal(SCIPgetLhsLinear(scip, constraint),
                             reference.sense == ConstraintSense::Equal ||
                                     reference.sense == ConstraintSense::GreaterEqual
                                 ? exact_double(reference.rhs)
                                 : -SCIPinfinity(scip)))
                result.errors.emplace_back("SCIP constraint LHS mismatch: " + constraint_id);
            if(!nearly_equal(SCIPgetRhsLinear(scip, constraint),
                             reference.sense == ConstraintSense::Equal ||
                                     reference.sense == ConstraintSense::LessEqual
                                 ? exact_double(reference.rhs)
                                 : SCIPinfinity(scip)))
                result.errors.emplace_back("SCIP constraint RHS mismatch: " + constraint_id);

            int nvars = SCIPgetNVarsLinear(scip, constraint);
            if(nvars != static_cast<int>(reference.coefficients.size()))
            {
                result.errors.emplace_back("SCIP coefficient count mismatch: " + constraint_id);
            }
            else
            {
                SCIP_VAR** constraint_vars = SCIPgetVarsLinear(scip, constraint);
                SCIP_Real* constraint_vals = SCIPgetValsLinear(scip, constraint);
                std::map<std::string, double> actual_coefficients;
                for(int j = 0; j < nvars; ++j)
                    actual_coefficients.emplace(SCIPvarGetName(constraint_vars[j]),
                                                constraint_vals[j]);
                for(const auto& coefficient : reference.coefficients)
                {
                    auto actual = actual_coefficients.find(coefficient.first);
                    if(actual == actual_coefficients.end())
                        result.errors.emplace_back("SCIP missing coefficient " +
                                                   coefficient.first +
                                                   " in constraint " +
                                                   constraint_id);
                    else if(!nearly_equal(actual->second,
                                          exact_double(coefficient.second)))
                        result.errors.emplace_back("SCIP coefficient mismatch " +
                                                   coefficient.first +
                                                   " in constraint " +
                                                   constraint_id);
                }
                for(const auto& actual : actual_coefficients)
                {
                    if(reference.coefficients.find(actual.first) ==
                       reference.coefficients.end())
                        result.errors.emplace_back("SCIP extra coefficient " +
                                                   actual.first +
                                                   " in constraint " +
                                                   constraint_id);
                }
            }
        }
        for(const auto& item : model.constraints)
        {
            if(actual_constraints_by_name.find(item.first) ==
               actual_constraints_by_name.end())
                result.errors.emplace_back("SCIP missing constraint: " + item.first);
        }

        SCIP_OBJSENSE actual_obj_sense = SCIPgetObjsense(scip);
        if((model.objective.sense == ObjectiveSense::Minimize &&
            actual_obj_sense != SCIP_OBJSENSE_MINIMIZE) ||
           (model.objective.sense == ObjectiveSense::Maximize &&
            actual_obj_sense != SCIP_OBJSENSE_MAXIMIZE))
            result.errors.emplace_back("SCIP objective sense mismatch");
        if(!nearly_equal(SCIPgetOrigObjoffset(scip),
                         exact_double(model.objective.constant)))
            result.errors.emplace_back("SCIP objective constant mismatch");

        if(!result.errors.empty())
        {
            result.status_name = "structural audit failed";
            result.termination = ScipTermination::SolverError;
            for(SCIP_CONS* constraint : constraints)
                ScipEnvironment::require(SCIPreleaseCons(scip, &constraint),
                                         "release constraint after audit failure");
            return result;
        }

        result.model_construction_seconds =
            std::chrono::duration<double>(
                std::chrono::steady_clock::now() - model_construction_start).count();
        const auto solve_start = std::chrono::steady_clock::now();
        ScipEnvironment::require(SCIPsolve(scip), "SCIPsolve");
        const auto solve_stop = std::chrono::steady_clock::now();
        result.solve_seconds =
            std::chrono::duration<double>(solve_stop - solve_start).count();
        SCIP_STATUS status = SCIPgetStatus(scip);
        result.status_name = SCIPstatusName(status);
        if(status == SCIP_STATUS_OPTIMAL)
        {
            result.termination = ScipTermination::Optimal;
            result.optimality_proven = true;
        }
        else if(status == SCIP_STATUS_INFEASIBLE)
            result.termination = ScipTermination::Infeasible;
        else if(status == SCIP_STATUS_UNBOUNDED)
            result.termination = ScipTermination::Unbounded;
        else if(status == SCIP_STATUS_INFORUNBD)
            result.termination = ScipTermination::InfeasibleOrUnbounded;
        else if(status == SCIP_STATUS_TIMELIMIT)
            result.termination = ScipTermination::TimeLimit;
        else if(status == SCIP_STATUS_NODELIMIT ||
                status == SCIP_STATUS_TOTALNODELIMIT ||
                status == SCIP_STATUS_STALLNODELIMIT)
            result.termination = ScipTermination::NodeLimit;
        else if(status == SCIP_STATUS_MEMLIMIT)
            result.termination = ScipTermination::MemoryLimit;
        else if(status == SCIP_STATUS_SOLLIMIT ||
                status == SCIP_STATUS_BESTSOLLIMIT)
            result.termination = ScipTermination::SolutionLimit;
        else if(status == SCIP_STATUS_GAPLIMIT)
            result.termination = ScipTermination::GapLimit;
        else if(status == SCIP_STATUS_USERINTERRUPT ||
                status == SCIP_STATUS_TERMINATE)
            result.termination = ScipTermination::Interrupted;
        else
            result.termination = ScipTermination::Unknown;

        result.node_count = static_cast<long long>(SCIPgetNNodes(scip));
        result.elapsed_seconds = SCIPgetSolvingTime(scip);
        const auto extraction_start = std::chrono::steady_clock::now();

        SCIP_SOL* solution = SCIPgetBestSol(scip);
        if(solution != nullptr)
        {
            result.incumbent_exists = true;
            if(status != SCIP_STATUS_OPTIMAL)
                result.termination = ScipTermination::Feasible;
            result.primal_objective = SCIPgetPrimalbound(scip);
            result.dual_bound = SCIPgetDualbound(scip);
            double gap = SCIPgetGap(scip);
            if(std::isfinite(gap))
                result.relative_gap = gap;
            if(std::isfinite(*result.primal_objective) &&
               std::isfinite(*result.dual_bound))
                result.absolute_gap =
                    std::abs(*result.primal_objective - *result.dual_bound);

            double recomputed_objective = exact_double(model.objective.constant);
            for(const auto& item : variables)
            {
                double raw = SCIPgetSolVal(scip, solution, item.second);
                result.raw_values.emplace(item.first, raw);
                auto objective = model.objective.coefficients.find(item.first);
                if(objective != model.objective.coefficients.end())
                    recomputed_objective += exact_double(objective->second) * raw;
            }
            if(std::isfinite(recomputed_objective))
                result.recomputed_objective = recomputed_objective;
        }
        result.extraction_seconds =
            std::chrono::duration<double>(
                std::chrono::steady_clock::now() - extraction_start).count();

        for(SCIP_CONS* constraint : constraints)
            ScipEnvironment::require(SCIPreleaseCons(scip, &constraint),
                                     "release constraint");
        return result;
    }
    catch(const std::exception& error)
    {
        result.errors.emplace_back(error.what());
        result.status_name = "solver error";
        result.termination = ScipTermination::SolverError;
        return result;
    }
}

std::string termination_name(ScipTermination termination)
{
    switch(termination)
    {
        case ScipTermination::Optimal: return "optimal";
        case ScipTermination::Feasible: return "feasible";
        case ScipTermination::Infeasible: return "infeasible";
        case ScipTermination::Unbounded: return "unbounded";
        case ScipTermination::InfeasibleOrUnbounded: return "infeasible_or_unbounded";
        case ScipTermination::TimeLimit: return "time_limit";
        case ScipTermination::NodeLimit: return "node_limit";
        case ScipTermination::MemoryLimit: return "memory_limit";
        case ScipTermination::SolutionLimit: return "solution_limit";
        case ScipTermination::GapLimit: return "gap_limit";
        case ScipTermination::Interrupted: return "interrupted";
        case ScipTermination::NumericalFailure: return "numerical_failure";
        case ScipTermination::SolverError: return "solver_error";
        case ScipTermination::Unknown: return "unknown";
    }
    return "unknown";
}

} // namespace cgshop::solvers::scip
