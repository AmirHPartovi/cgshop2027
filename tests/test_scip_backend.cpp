#include "solvers/scip/LinearModel.h"
#include "solvers/scip/ScipBackend.h"
#include "solvers/scip/Json.h"
#include "solvers/scip/RootedFlowBuilder.h"

#include <cmath>
#include <iostream>
#include <string>

using cgshop::solvers::scip::ConstraintSense;
using cgshop::solvers::scip::LinearConstraint;
using cgshop::solvers::scip::LinearModel;
using cgshop::solvers::scip::LinearVariable;
using cgshop::solvers::scip::ObjectiveSense;
using cgshop::solvers::scip::ScipBackend;
using cgshop::solvers::scip::ScipSolveConfig;
using cgshop::solvers::scip::ScipTermination;
using cgshop::solvers::scip::VariableDomain;

namespace {

bool nearly_equal(double left, double right)
{
    return std::abs(left - right) <= 1e-9;
}

LinearModel make_mip_model()
{
    LinearModel model;
    model.formulation = "general_integer";
    model.instance_identity = "scip-native-mip-smoke";
    model.source_sha256 = std::string(64, '0');
    model.specification_version = "A5-03-P1B-v1";

    model.variables.emplace("x", LinearVariable{"x", "x", VariableDomain::Binary, 0, 1});
    model.variables.emplace("y", LinearVariable{"y", "y", VariableDomain::Binary, 0, 1});
    model.objective.sense = ObjectiveSense::Maximize;
    model.objective.coefficients = {{"x", 3}, {"y", 1}};
    model.objective.constant = 5;

    LinearConstraint sum;
    sum.id = "sum";
    sum.family = "smoke";
    sum.coefficients = {{"x", 1}, {"y", 1}};
    sum.sense = ConstraintSense::LessEqual;
    sum.rhs = 1;
    model.constraints.emplace("sum", sum);
    return model;
}

LinearModel make_lp_model()
{
    LinearModel model = make_mip_model();
    model.instance_identity = "scip-native-lp-smoke";
    model.formulation = "binary_expanded";
    model.variables["x"].domain = VariableDomain::Continuous;
    model.variables["y"].domain = VariableDomain::Continuous;
    return model;
}

int require(bool condition, const std::string& message)
{
    if(!condition)
    {
        std::cerr << "FAIL: " << message << "\n";
        return 1;
    }
    return 0;
}

} // namespace

int main()
{
    if(auto failure = require(
            cgshop::solvers::scip::sha256_hex("") ==
                "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            "SHA-256 empty-input vector"))
        return failure;
    if(auto failure = require(
            cgshop::solvers::scip::sha256_hex("abc") ==
                "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
            "SHA-256 short-input vector"))
        return failure;
    if(auto failure = require(
            cgshop::solvers::scip::sha256_hex(std::string(55, 'a')) ==
                "9f4390f8d30c2dd92ec9f095b65e2b9ae9b0a925a5258e241c9f1e910f734318",
            "SHA-256 one-block padding boundary"))
        return failure;
    if(auto failure = require(
            cgshop::solvers::scip::sha256_hex(std::string(56, 'a')) ==
                "b35439a4ac6f0948b6d6f9e3c6af0f5f590ce20f1bde7090ef7970686ec6738a",
            "SHA-256 two-block padding boundary"))
        return failure;
    if(auto failure = require(
            cgshop::solvers::scip::sha256_hex(std::string(65, 'a')) ==
                "635361c48bb9eab14198e76ea8ab7f1a41685d6ad62aa9146d301d4f17eb0ae0",
            "SHA-256 multi-block input vector"))
        return failure;

    bool invalid_p1b_rejected = false;
    try
    {
        cgshop::solvers::scip::P1bInstance invalid;
        invalid.instance_identity = "invalid-p1b";
        invalid.source_sha256 = std::string(64, '0');
        invalid.robots = 1;
        invalid.cutter_offsets.insert(cgshop::solvers::scip::P1bPoint{0, 0});
        cgshop::solvers::scip::build_p1b_graph(invalid);
    }
    catch(const std::exception&)
    {
        invalid_p1b_rejected = true;
    }
    if(auto failure = require(invalid_p1b_rejected, "invalid P1B instance must be rejected"))
        return failure;

    cgshop::solvers::scip::P1bInstance valid_p1b;
    valid_p1b.instance_identity = "deterministic-p1b";
    valid_p1b.source_sha256 = std::string(64, '0');
    valid_p1b.robots = 1;
    valid_p1b.target_cells.insert(cgshop::solvers::scip::P1bPoint{0, 0});
    valid_p1b.cutter_offsets.insert(cgshop::solvers::scip::P1bPoint{0, 0});
    LinearModel first_p1b = cgshop::solvers::scip::build_general_integer_p1b(valid_p1b);
    LinearModel second_p1b = cgshop::solvers::scip::build_general_integer_p1b(valid_p1b);
    if(auto failure = require(
            cgshop::solvers::scip::canonical_model_fingerprint(first_p1b) ==
            cgshop::solvers::scip::canonical_model_fingerprint(second_p1b),
            "repeated native P1B builds must have an identical SHA-256 fingerprint"))
        return failure;

    bool malformed_json_rejected = false;
    try
    {
        cgshop::solvers::scip::parse_json("{\"broken\":");
    }
    catch(const std::exception&)
    {
        malformed_json_rejected = true;
    }
    if(auto failure = require(malformed_json_rejected, "malformed JSON must be rejected"))
        return failure;

    ScipSolveConfig config;
    config.threads = 1;

    ScipBackend lp_backend(config);
    LinearModel lp = make_lp_model();
    auto lp_audit = lp_backend.audit(lp);
    if(auto failure = require(lp_audit.passed, "LP audit"))
        return failure;
    auto lp_result = lp_backend.solve(lp);
    if(auto failure = require(lp_result.termination == ScipTermination::Optimal,
                               "LP status; status=" + lp_result.status_name))
        return failure;
    if(auto failure = require(lp_result.incumbent_exists, "LP incumbent"))
        return failure;
    if(auto failure = require(lp_result.optimality_proven, "LP optimality"))
        return failure;
    if(auto failure = require(lp_result.primal_objective &&
                              nearly_equal(*lp_result.primal_objective, 8.0),
                              "LP objective"))
        return failure;
    if(auto failure = require(lp_result.raw_values.at("x") > 0.999 &&
                              lp_result.raw_values.at("y") < 0.001,
                              "LP primal values"))
        return failure;

    ScipBackend mip_backend(config);
    LinearModel mip = make_mip_model();
    auto mip_audit = mip_backend.audit(mip);
    if(auto failure = require(mip_audit.passed, "MIP audit"))
        return failure;
    auto mip_result = mip_backend.solve(mip);
    if(auto failure = require(
            mip_result.fingerprint == mip_audit.fingerprint,
            "solve must reuse the audited model fingerprint"))
        return failure;
    if(auto failure = require(mip_result.termination == ScipTermination::Optimal,
                               "MIP status; status=" + mip_result.status_name))
        return failure;
    if(auto failure = require(mip_result.incumbent_exists, "MIP incumbent"))
        return failure;
    if(auto failure = require(mip_result.optimality_proven, "MIP optimality"))
        return failure;
    if(auto failure = require(mip_result.primal_objective &&
                              nearly_equal(*mip_result.primal_objective, 8.0),
                              "MIP objective"))
        return failure;

    ScipSolveConfig build_only_config = config;
    build_only_config.build_only_profile = true;
    ScipBackend build_only_backend(build_only_config);
    auto build_only_result = build_only_backend.solve(mip);
    if(auto failure = require(
            build_only_result.status_name == "build_only_profile_complete",
            "build-only profile status"))
        return failure;
    if(auto failure = require(!build_only_result.optimization_started &&
                              !build_only_result.solve_seconds &&
                              !build_only_result.incumbent_exists &&
                              build_only_result.raw_values.empty(),
                              "build-only profile must stop before optimization"))
        return failure;

    LinearModel infeasible = make_mip_model();
    infeasible.constraints.at("sum").sense = ConstraintSense::GreaterEqual;
    infeasible.constraints.at("sum").rhs = 3;
    ScipBackend infeasible_backend(config);
    auto infeasible_result = infeasible_backend.solve(infeasible);
    if(auto failure = require(infeasible_result.termination == ScipTermination::Infeasible,
                              "infeasible status"))
        return failure;
    if(auto failure = require(!infeasible_result.incumbent_exists,
                              "infeasible model must have no incumbent"))
        return failure;

    LinearModel corrupted = make_mip_model();
    corrupted.constraints.at("sum").rhs = 2;
    auto corrupted_audit = mip_backend.audit(corrupted);
    if(auto failure = require(corrupted_audit.passed,
                              "corruption must not be rejected by structural reference audit"))
        return failure;
    LinearConstraint extra;
    extra.id = "extra";
    extra.family = "corruption";
    extra.coefficients = {{"missing", 1}};
    extra.sense = ConstraintSense::Equal;
    extra.rhs = 0;
    corrupted.constraints.emplace("extra", extra);
    auto malformed_audit = mip_backend.audit(corrupted);
    if(auto failure = require(!malformed_audit.passed,
                              "unknown coefficient must fail audit"))
        return failure;

    std::cout << "LP optimum=8.0 status=" << lp_result.status_name << "\n";
    std::cout << "MIP optimum=8.0 status=" << mip_result.status_name << "\n";
    std::cout << "SCIP primal feasibility tolerance="
              << mip_result.primal_feasibility_tolerance << "\n";
    std::cout << "SCIP fingerprint=" << mip_result.fingerprint << "\n";
    std::cout << "PASS\n";
    return 0;
}
