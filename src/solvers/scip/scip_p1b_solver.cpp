#include "LinearModel.h"
#include "NativeMemoryTrace.h"
#include "OfficialInput.h"
#include "OfficialSolutionSerializer.h"
#include "RootedFlowBuilder.h"
#include "ScipBackend.h"
#include "io/Json.h"

#include <algorithm>
#include <cstdint>
#include <chrono>
#include <cstdlib>
#include <iostream>
#include <optional>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

namespace {

void print_usage()
{
    std::cerr
        << "usage: scip_p1b_solver --official-input FILE "
        << "[--export-instance-only | --export-only] "
        << "[--profile-p1b-model | --profile-scip-build-only | "
        << "--profile-scip-presolve-only] "
        << "[--threads N] [--time-limit S] [--node-limit N]\n"
        << "   or: scip_p1b_solver --official-input FILE "
        << "--accepted-assignment FILE --output FILE\n"
        << "   or: scip_p1b_solver --targets x,y;... --cutters x,y;... "
        << "[--robots N] [--instance-name NAME] [--source-sha256 SHA256] "
        << "[--export-only] [--threads N] [--time-limit S] [--node-limit N]\n";
}

std::string required_option(int argc, char** argv,
                            const std::string& name)
{
    for(int i = 1; i < argc - 1; ++i)
    {
        if(name == argv[i])
            return argv[i + 1];
    }
    throw std::runtime_error("missing required option: " + name);
}

std::string option_or(int argc, char** argv,
                      const std::string& name,
                      const std::string& fallback)
{
    for(int i = 1; i < argc - 1; ++i)
    {
        if(name == argv[i])
            return argv[i + 1];
    }
    return fallback;
}

bool has_option(int argc, char** argv, const std::string& name)
{
    for(int i = 1; i < argc; ++i)
    {
        if(name == argv[i])
            return true;
    }
    return false;
}

std::set<cgshop::solvers::scip::P1bPoint> parse_points(const std::string& text)
{
    std::set<cgshop::solvers::scip::P1bPoint> result;
    std::stringstream stream(text);
    std::string item;
    while(std::getline(stream, item, ';'))
    {
        if(item.empty())
            continue;
        std::size_t comma = item.find(',');
        if(comma == std::string::npos)
            throw std::runtime_error("point must use x,y syntax: " + item);
        std::int64_t x = std::stoll(item.substr(0, comma));
        std::int64_t y = std::stoll(item.substr(comma + 1));
        if(!result.emplace(cgshop::solvers::scip::P1bPoint{x, y}).second)
            throw std::runtime_error("duplicate point: " + item);
    }
    if(result.empty())
        throw std::runtime_error("point set must not be empty");
    return result;
}

struct GraphProfileStats {
    std::size_t coverage_incidences = 0;
    std::int64_t nx = 0;
    std::int64_t ny = 0;
};

struct ModelProfileStats {
    std::size_t nonzeros = 0;
    std::size_t binary_variables = 0;
    std::size_t integer_variables = 0;
    std::size_t continuous_variables = 0;
    std::size_t graph_vector_bytes = 0;
    std::size_t objective_coefficients = 0;
    std::size_t estimated_model_bytes = 0;
    std::size_t estimated_tree_link_bytes = 0;
    std::size_t estimated_dynamic_string_bytes = 0;
    GraphProfileStats graph;
};

std::size_t tree_link_estimate()
{
    return (3U * sizeof(void*) + sizeof(bool) + alignof(void*) - 1U) &
           ~(alignof(void*) - 1U);
}

GraphProfileStats measure_graph_profile(
    const cgshop::solvers::scip::P1bGraph& graph)
{
    GraphProfileStats stats;
    if(graph.vertices.empty())
        return stats;
    const auto x_bounds = std::minmax_element(
        graph.vertices.begin(), graph.vertices.end(),
        [](const cgshop::solvers::scip::P1bPoint& left,
           const cgshop::solvers::scip::P1bPoint& right) {
            return left.x < right.x;
        });
    const auto y_bounds = std::minmax_element(
        graph.vertices.begin(), graph.vertices.end(),
        [](const cgshop::solvers::scip::P1bPoint& left,
           const cgshop::solvers::scip::P1bPoint& right) {
            return left.y < right.y;
        });
    stats.nx = x_bounds.second->x - x_bounds.first->x + 1;
    stats.ny = y_bounds.second->y - y_bounds.first->y + 1;
    for(const auto& centers : graph.coverage)
        stats.coverage_incidences += centers.size();
    return stats;
}

void add_dynamic_string_estimate(std::size_t& total, const std::string& value)
{
    constexpr std::size_t short_string_capacity = 22;
    if(value.size() > short_string_capacity)
        total += value.size() + 1U;
}

ModelProfileStats measure_model_profile(
    const cgshop::solvers::scip::P1bGraph& graph,
    const cgshop::solvers::scip::LinearModel& model)
{
    using namespace cgshop::solvers::scip;
    ModelProfileStats stats;
    stats.graph = measure_graph_profile(graph);
    stats.graph_vector_bytes =
        graph.vertices.capacity() * sizeof(P1bPoint) +
        graph.arcs.capacity() * sizeof(P1bMovementArc) +
        graph.coverage.capacity() * sizeof(std::vector<P1bPoint>) +
        graph.outgoing.capacity() * sizeof(std::vector<P1bMovementArc>) +
        graph.incoming.capacity() * sizeof(std::vector<P1bMovementArc>);
    for(const auto& points : graph.coverage)
        stats.graph_vector_bytes += points.capacity() * sizeof(P1bPoint);
    for(const auto& arcs : graph.outgoing)
        stats.graph_vector_bytes += arcs.capacity() * sizeof(P1bMovementArc);
    for(const auto& arcs : graph.incoming)
        stats.graph_vector_bytes += arcs.capacity() * sizeof(P1bMovementArc);

    std::size_t dynamic_strings = 0;
    for(const auto& item : model.variables)
    {
        const LinearVariable& variable = item.second;
        if(variable.domain == VariableDomain::Binary)
            ++stats.binary_variables;
        else if(variable.domain == VariableDomain::GeneralInteger)
            ++stats.integer_variables;
        else
            ++stats.continuous_variables;
        add_dynamic_string_estimate(dynamic_strings, item.first);
        add_dynamic_string_estimate(dynamic_strings, variable.id);
        add_dynamic_string_estimate(dynamic_strings, variable.family);
    }
    for(const auto& item : model.constraints)
    {
        const LinearConstraint& constraint = item.second;
        stats.nonzeros += constraint.coefficients.size();
        add_dynamic_string_estimate(dynamic_strings, item.first);
        add_dynamic_string_estimate(dynamic_strings, constraint.id);
        add_dynamic_string_estimate(dynamic_strings, constraint.family);
        for(const auto& coefficient : constraint.coefficients)
            add_dynamic_string_estimate(dynamic_strings, coefficient.first);
    }
    for(const auto& coefficient : model.objective.coefficients)
    {
        ++stats.objective_coefficients;
        add_dynamic_string_estimate(dynamic_strings, coefficient.first);
    }

    const std::size_t variable_payload =
        model.variables.size() *
        sizeof(std::pair<const std::string, LinearVariable>);
    const std::size_t constraint_payload =
        model.constraints.size() *
        sizeof(std::pair<const std::string, LinearConstraint>);
    const std::size_t coefficient_count = stats.nonzeros;
    const std::size_t coefficient_payload =
        coefficient_count *
        sizeof(std::pair<const std::string, std::int64_t>);
    const std::size_t tree_node_count =
        model.variables.size() + model.constraints.size() +
        coefficient_count + stats.objective_coefficients;
    const std::size_t objective_payload =
        stats.objective_coefficients *
        sizeof(std::pair<const std::string, std::int64_t>);
    stats.estimated_tree_link_bytes =
        tree_node_count * tree_link_estimate();
    stats.estimated_dynamic_string_bytes = dynamic_strings;
    stats.estimated_model_bytes = variable_payload + constraint_payload +
                                  coefficient_payload + objective_payload +
                                  stats.estimated_tree_link_bytes +
                                  dynamic_strings;
    return stats;
}

} // namespace

int main(int argc, char** argv)
{
    if(argc == 2 && std::string(argv[1]) == "--help")
    {
        print_usage();
        return 0;
    }
    if(argc < 2)
    {
        print_usage();
        return 64;
    }
    cgshop::solvers::scip::NativeMemoryTrace& memory_trace =
        cgshop::solvers::scip::NativeMemoryTrace::instance();
    memory_trace.record("process_start");
    try
    {
        cgshop::solvers::scip::P1bInstance instance;
        std::optional<cgshop::solvers::scip::OfficialInput> official_input;
        const bool official_mode = has_option(argc, argv, "--official-input");
        const bool profile_model_mode =
            has_option(argc, argv, "--profile-p1b-model");
        const bool profile_scip_mode =
            has_option(argc, argv, "--profile-scip-build-only");
        const bool profile_presolve_mode =
            has_option(argc, argv, "--profile-scip-presolve-only");
        const int profile_mode_count =
            static_cast<int>(profile_model_mode) +
            static_cast<int>(profile_scip_mode) +
            static_cast<int>(profile_presolve_mode);
        if(profile_mode_count > 1)
            throw std::runtime_error(
                "native profile modes are mutually exclusive");
        if(profile_mode_count != 0 && !official_mode)
            throw std::runtime_error(
                "native profile modes require --official-input FILE");
        if(profile_mode_count != 0)
        {
            for(const std::string& incompatible : {
                    "--accepted-assignment", "--output", "--export-only",
                    "--export-instance-only", "--targets", "--cutters",
                    "--robots", "--instance-name", "--source-sha256",
                    "--threads", "--time-limit", "--node-limit",
                    "--objective-limit"})
            {
                if(has_option(argc, argv, incompatible))
                    throw std::runtime_error(
                        "native profile mode cannot be combined with " +
                        incompatible);
            }
        }
        const bool accepted_assignment_mode =
            has_option(argc, argv, "--accepted-assignment") ||
            has_option(argc, argv, "--output");
        if(accepted_assignment_mode &&
           (!has_option(argc, argv, "--accepted-assignment") ||
            !has_option(argc, argv, "--output")))
            throw std::runtime_error(
                "--accepted-assignment FILE and --output FILE must be supplied together");
        if(accepted_assignment_mode && !official_mode)
            throw std::runtime_error(
                "native decoding requires --official-input FILE");
        if(accepted_assignment_mode &&
           (has_option(argc, argv, "--export-only") ||
            has_option(argc, argv, "--export-instance-only") ||
            has_option(argc, argv, "--threads") ||
            has_option(argc, argv, "--time-limit") ||
            has_option(argc, argv, "--node-limit")))
            throw std::runtime_error(
                "accepted-assignment decoding cannot be combined with export or solver options");
        if(official_mode)
        {
            for(const std::string& incompatible : {
                    "--targets", "--cutters", "--robots", "--instance-name",
                    "--source-sha256"})
            {
                if(has_option(argc, argv, incompatible))
                    throw std::runtime_error(
                        "--official-input cannot be combined with " + incompatible);
            }
            if(has_option(argc, argv, "--export-only") &&
               has_option(argc, argv, "--export-instance-only"))
                throw std::runtime_error(
                    "--export-only and --export-instance-only are mutually exclusive");

            memory_trace.record("before_native_official_input_parsing");
            official_input.emplace(cgshop::solvers::scip::read_official_input(
                required_option(argc, argv, "--official-input")));
            if(has_option(argc, argv, "--export-instance-only"))
            {
                memory_trace.record(
                    "before_instance_snapshot_canonicalization");
                const std::string snapshot =
                    official_input->canonical_snapshot();
                memory_trace.record(
                    "after_instance_snapshot_canonicalization",
                    std::nullopt, std::nullopt, snapshot.size());
                memory_trace.record(
                    "immediately_before_native_result_serialization");
                std::cout << snapshot << "\n";
                return 0;
            }
            instance = official_input->p1b_instance;
        }
        else
        {
            if(has_option(argc, argv, "--export-instance-only"))
                throw std::runtime_error(
                    "--export-instance-only requires --official-input FILE");
            instance.instance_identity =
                option_or(argc, argv, "--instance-name", "native-p1b");
            instance.source_sha256 =
                option_or(argc, argv, "--source-sha256", std::string(64, '0'));
            instance.robots = std::stoi(
                option_or(argc, argv, "--robots", "1"));
            instance.target_cells =
                parse_points(required_option(argc, argv, "--targets"));
            instance.cutter_offsets =
                parse_points(required_option(argc, argv, "--cutters"));
        }

        double graph_seconds = 0.0;
        double native_model_seconds = 0.0;
        const auto graph_start = std::chrono::steady_clock::now();
        memory_trace.record("before_native_graph_construction");
        cgshop::solvers::scip::P1bGraph graph;
        try
        {
            graph = cgshop::solvers::scip::build_p1b_graph(instance);
        }
        catch(const std::exception& error)
        {
            if(!official_input)
                throw;
            throw cgshop::solvers::scip::OfficialInputError(
                cgshop::solvers::scip::OfficialInputErrorCategory::Canonicalization,
                official_input->source_name, error.what());
        }
        graph_seconds = std::chrono::duration<double>(
            std::chrono::steady_clock::now() - graph_start).count();
        memory_trace.record("after_native_graph_construction");
        const auto model_start = std::chrono::steady_clock::now();
        memory_trace.record("before_native_general_integer_model_construction");
        cgshop::solvers::scip::LinearModel model;
        try
        {
            model =
                cgshop::solvers::scip::build_general_integer_p1b(instance, graph);
        }
        catch(const std::exception& error)
        {
            if(!official_input)
                throw;
            throw cgshop::solvers::scip::OfficialInputError(
                cgshop::solvers::scip::OfficialInputErrorCategory::Canonicalization,
                official_input->source_name, error.what());
        }
        native_model_seconds = std::chrono::duration<double>(
            std::chrono::steady_clock::now() - model_start).count();
        memory_trace.set_model_dimensions(model);
        memory_trace.record("after_native_general_integer_model_construction");

        if(profile_model_mode)
        {
            const auto audit_start = std::chrono::steady_clock::now();
            memory_trace.record("before_pre_scip_structural_audit");
            cgshop::solvers::scip::ScipBackend backend;
            const cgshop::solvers::scip::ScipAuditResult audit =
                backend.audit(model);
            const double audit_seconds = std::chrono::duration<double>(
                std::chrono::steady_clock::now() - audit_start).count();
            memory_trace.record("after_pre_scip_structural_audit");
            const ModelProfileStats stats =
                measure_model_profile(graph, model);
            memory_trace.record(
                "immediately_before_native_result_serialization");
            std::cout << "{\"profile\":\"native_p1b_model\","
                      << "\"optimization_started\":false,"
                      << "\"structural_audit_passed\":"
                      << (audit.passed ? "true" : "false") << ","
                      << "\"instance_identity\":"
                      << cgshop2027::json::escapeString(
                             model.instance_identity) << ","
                      << "\"source_sha256\":"
                      << cgshop2027::json::escapeString(model.source_sha256)
                      << ",\"specification_version\":"
                      << cgshop2027::json::escapeString(
                             model.specification_version)
                      << ",\"robots\":" << instance.robots
                      << ",\"target_cells\":"
                      << instance.target_cells.size()
                      << ",\"nx\":" << stats.graph.nx
                      << ",\"ny\":" << stats.graph.ny
                      << ",\"useful_center_vertices\":"
                      << graph.vertices.size()
                      << ",\"movement_arcs\":" << graph.arcs.size()
                      << ",\"coverage_incidences\":"
                      << stats.graph.coverage_incidences
                      << ",\"cutter_offsets\":"
                      << instance.cutter_offsets.size()
                      << ",\"graph_diameter\":" << graph.diameter
                      << ",\"upper_bound\":" << graph.upper_bound
                      << ",\"graph_construction_seconds\":"
                      << graph_seconds
                      << ",\"native_model_build_seconds\":"
                      << native_model_seconds
                      << ",\"pre_scip_structural_audit_seconds\":"
                      << audit_seconds
                      << ",\"variables\":" << model.variables.size()
                      << ",\"constraints\":" << model.constraints.size()
                      << ",\"nonzeros\":" << stats.nonzeros
                      << ",\"coverage_incidences\":"
                      << stats.graph.coverage_incidences
                      << ",\"nx\":" << stats.graph.nx
                      << ",\"ny\":" << stats.graph.ny
                      << ",\"objective_coefficients\":"
                      << stats.objective_coefficients
                      << ",\"binary_variables\":"
                      << stats.binary_variables
                      << ",\"general_integer_variables\":"
                      << stats.integer_variables
                      << ",\"continuous_variables\":"
                      << stats.continuous_variables
                      << ",\"fingerprint\":"
                      << cgshop2027::json::escapeString(audit.fingerprint)
                      << ",\"graph_vector_bytes_estimate\":"
                      << stats.graph_vector_bytes
                      << ",\"linear_model_storage_estimate_bytes\":"
                      << stats.estimated_model_bytes
                      << ",\"estimated_tree_link_bytes\":"
                      << stats.estimated_tree_link_bytes
                      << ",\"estimated_dynamic_string_bytes\":"
                      << stats.estimated_dynamic_string_bytes
                      << ",\"audit_diagnostics\":[";
            for(std::size_t index = 0; index < audit.diagnostics.size(); ++index)
            {
                if(index != 0U)
                    std::cout << ",";
                std::cout << cgshop2027::json::escapeString(
                    audit.diagnostics[index]);
            }
            std::cout << "]}\n";
            return audit.passed ? 0 : 2;
        }

        if(accepted_assignment_mode)
        {
            const cgshop::solvers::scip::AcceptedAssignment accepted =
                cgshop::solvers::scip::load_accepted_assignment(
                    required_option(argc, argv, "--accepted-assignment"));
            const cgshop::solvers::scip::DecodedResult decoded =
                cgshop::solvers::scip::decode_accepted_assignment(
                    model, graph, instance, accepted);
            cgshop::solvers::scip::write_official_solution_atomic(
                instance, graph, decoded, required_option(argc, argv, "--output"));

            std::cout << "{\"status\":\"DECODED\","
                      << "\"normalization_status\":\""
                      << accepted.normalization.status << "\","
                      << "\"model_fingerprint\":\""
                      << cgshop::solvers::scip::canonical_model_fingerprint(model)
                      << "\",\"instance_identity\":"
                      << cgshop::solvers::scip::json_escape_string(
                             decoded.instance_identity)
                      << ",\"source_sha256\":\"" << decoded.source_sha256
                      << "\",\"objective\":" << decoded.objective
                      << ",\"official_output\":"
                      << cgshop::solvers::scip::json_escape_string(
                             required_option(argc, argv, "--output"))
                      << ",\"normalization_policy\":{"
                      << "\"integrality_tolerance\":"
                      << accepted.normalization.integrality_tolerance
                      << ",\"bound_tolerance\":"
                      << accepted.normalization.bound_tolerance
                      << ",\"solver_feasibility_tolerance\":";
            if(accepted.normalization.solver_feasibility_tolerance)
                std::cout << *accepted.normalization.solver_feasibility_tolerance;
            else
                std::cout << "null";
            std::cout << ",\"objective_tolerance\":"
                      << accepted.normalization.objective_tolerance
                      << "},\"tours\":[";
            for(std::size_t robot = 0; robot < decoded.tours.size(); ++robot)
            {
                if(robot != 0U)
                    std::cout << ",";
                const auto& tour = decoded.tours[robot];
                std::cout << "{\"robot\":" << tour.robot
                          << ",\"length\":" << tour.length << ",\"points\":[";
                for(std::size_t point = 0; point < tour.points.size(); ++point)
                {
                    if(point != 0U)
                        std::cout << ",";
                    std::cout << "[" << tour.points[point].x << ","
                              << tour.points[point].y << "]";
                }
                std::cout << "]}";
            }
            std::cout << "]}\n";
            return 0;
        }

        if(!official_mode && has_option(argc, argv, "--export-only"))
        {
            std::cout << cgshop::solvers::scip::canonical_model_json(model)
                      << "\n";
            return 0;
        }

        cgshop::solvers::scip::ScipSolveConfig config;
        config.build_only_profile = profile_scip_mode;
        config.threads = std::stoi(
            option_or(argc, argv, "--threads", "1"));
        std::string time_limit =
            option_or(argc, argv, "--time-limit", "");
        if(!time_limit.empty())
            config.time_limit = std::stod(time_limit);
        std::string node_limit =
            option_or(argc, argv, "--node-limit", "");
        if(!node_limit.empty())
            config.node_limit = std::stoll(node_limit);

        cgshop::solvers::scip::ScipBackend backend(config);
        if(profile_presolve_mode)
        {
            const GraphProfileStats graph_stats =
                measure_graph_profile(graph);
            const cgshop::solvers::scip::ScipSolveResult result =
                backend.presolve_only(model);
            memory_trace.record(
                "immediately_before_native_result_serialization",
                result.scip_variable_count, result.scip_constraint_count);
            std::cout << "{\"profile\":\"scip_presolve_only\","
                      << "\"run_mode\":\"scip_presolve_only\","
                      << "\"optimization_started\":false,"
                      << "\"normal_solve_dispatched\":false,"
                      << "\"presolve_api_call_count\":"
                      << result.presolve_api_call_count
                      << ",\"forbidden_solve_api_call_count\":"
                      << result.forbidden_solve_api_call_count
                      << ",\"boundary_violation\":"
                      << (result.presolve_boundary_violation
                              ? "true"
                              : "false")
                      << ",\"presolve_return_code\":"
                      << (result.presolve_return_code
                              ? std::to_string(*result.presolve_return_code)
                              : "null")
                      << ",\"cleanup_return_code\":"
                      << (result.cleanup_return_code
                              ? std::to_string(*result.cleanup_return_code)
                              : "null")
                      << ",\"stage_before\":"
                      << cgshop2027::json::escapeString(
                             result.presolve_stage_before)
                      << ",\"stage_after\":"
                      << cgshop2027::json::escapeString(
                             result.presolve_stage_after)
                      << ",\"status_after\":"
                      << (result.presolve_status_after
                              ? cgshop2027::json::escapeString(
                                    *result.presolve_status_after)
                              : "null")
                      << ",\"presolve_seconds\":"
                      << (result.presolve_seconds
                              ? std::to_string(*result.presolve_seconds)
                              : "null")
                      << ",\"model_fingerprint\":"
                      << cgshop2027::json::escapeString(result.fingerprint)
                      << ",\"graph_construction_seconds\":"
                      << graph_seconds
                      << ",\"native_model_build_seconds\":"
                      << native_model_seconds
                      << ",\"instance_identity\":"
                      << cgshop2027::json::escapeString(
                             model.instance_identity)
                      << ",\"source_sha256\":"
                      << cgshop2027::json::escapeString(model.source_sha256)
                      << ",\"specification_version\":"
                      << cgshop2027::json::escapeString(
                             model.specification_version)
                      << ",\"robots\":" << instance.robots
                      << ",\"target_cells\":"
                      << instance.target_cells.size()
                      << ",\"nx\":" << graph_stats.nx
                      << ",\"ny\":" << graph_stats.ny
                      << ",\"useful_center_vertices\":"
                      << graph.vertices.size()
                      << ",\"movement_arcs\":" << graph.arcs.size()
                      << ",\"coverage_incidences\":"
                      << graph_stats.coverage_incidences
                      << ",\"cutter_offsets\":"
                      << instance.cutter_offsets.size()
                      << ",\"graph_diameter\":" << graph.diameter
                      << ",\"upper_bound\":" << graph.upper_bound
                      << ",\"variables\":" << model.variables.size()
                      << ",\"constraints\":" << model.constraints.size()
                      << ",\"nonzeros\":";
            std::size_t profile_nonzeros = 0;
            for(const auto& item : model.constraints)
                profile_nonzeros += item.second.coefficients.size();
            std::cout << profile_nonzeros
                      << ",\"scip_variables_before\":"
                      << (result.scip_variable_count
                              ? std::to_string(*result.scip_variable_count)
                              : "null")
                      << ",\"scip_constraints_before\":"
                      << (result.scip_constraint_count
                              ? std::to_string(*result.scip_constraint_count)
                              : "null")
                      << ",\"scip_variables_after_presolve\":"
                      << (result.post_presolve_variable_count
                              ? std::to_string(
                                    *result.post_presolve_variable_count)
                              : "null")
                      << ",\"scip_constraints_after_presolve\":"
                      << (result.post_presolve_constraint_count
                              ? std::to_string(
                                    *result.post_presolve_constraint_count)
                              : "null")
                      << ",\"scip_fixed_variables_after_presolve\":"
                      << (result.post_presolve_fixed_variable_count
                              ? std::to_string(
                                    *result.post_presolve_fixed_variable_count)
                              : "null")
                      << ",\"initial_audit_seconds\":"
                      << (result.initial_audit_seconds
                              ? std::to_string(*result.initial_audit_seconds)
                              : "null")
                      << ",\"fingerprint_seconds\":"
                      << (result.fingerprint_seconds
                              ? std::to_string(*result.fingerprint_seconds)
                              : "null")
                      << ",\"scip_environment_initialization_seconds\":"
                      << (result.environment_initialization_seconds
                              ? std::to_string(
                                    *result.environment_initialization_seconds)
                              : "null")
                      << ",\"variable_construction_seconds\":"
                      << (result.variable_construction_seconds
                              ? std::to_string(
                                    *result.variable_construction_seconds)
                              : "null")
                      << ",\"constraint_construction_seconds\":"
                      << (result.constraint_construction_seconds
                              ? std::to_string(
                                    *result.constraint_construction_seconds)
                              : "null")
                      << ",\"original_problem_audit_seconds\":"
                      << (result.original_problem_audit_seconds
                              ? std::to_string(
                                    *result.original_problem_audit_seconds)
                              : "null")
                      << ",\"model_construction_seconds\":"
                      << (result.model_construction_seconds
                              ? std::to_string(
                                    *result.model_construction_seconds)
                              : "null")
                      << ",\"status\":"
                      << cgshop2027::json::escapeString(result.status_name)
                      << ",\"errors\":[";
            for(std::size_t index = 0; index < result.errors.size(); ++index)
            {
                if(index != 0U)
                    std::cout << ",";
                std::cout << cgshop2027::json::escapeString(
                    result.errors[index]);
            }
            std::cout << "]}\n";
            std::cout.flush();
            memory_trace.record("process_exit",
                                result.scip_variable_count,
                                result.scip_constraint_count);
            return result.termination ==
                           cgshop::solvers::scip::ScipTermination::SolverError
                       ? 2
                       : 0;
        }
        std::optional<double> cli_pre_scip_audit_seconds;
        if(official_mode && has_option(argc, argv, "--export-only"))
        {
            memory_trace.record("before_pre_scip_structural_audit");
            const auto audit_start = std::chrono::steady_clock::now();
            const cgshop::solvers::scip::ScipAuditResult audit =
                backend.audit(model);
            cli_pre_scip_audit_seconds = std::chrono::duration<double>(
                std::chrono::steady_clock::now() - audit_start).count();
            memory_trace.record("after_pre_scip_structural_audit");
            if(!audit.passed)
                throw cgshop::solvers::scip::OfficialInputError(
                    cgshop::solvers::scip::OfficialInputErrorCategory::Canonicalization,
                    official_input->source_name,
                    "native model structural audit failed: " +
                        audit.diagnostics.front());
        }
        if(has_option(argc, argv, "--export-only"))
        {
            std::cout << cgshop::solvers::scip::canonical_model_json(model)
                      << "\n";
            return 0;
        }

        cgshop::solvers::scip::ScipSolveResult result =
            backend.solve(model);

        if(profile_scip_mode)
        {
            memory_trace.record(
                "immediately_before_native_result_serialization",
                result.scip_variable_count, result.scip_constraint_count);
            std::cout << "{\"profile\":\"scip_build_only\","
                      << "\"optimization_started\":"
                      << (result.optimization_started ? "true" : "false")
                      << ",\"status\":"
                      << cgshop2027::json::escapeString(result.status_name)
                      << ",\"instance_identity\":"
                      << cgshop2027::json::escapeString(
                             model.instance_identity)
                      << ",\"source_sha256\":"
                      << cgshop2027::json::escapeString(model.source_sha256)
                      << ",\"specification_version\":"
                      << cgshop2027::json::escapeString(
                             model.specification_version)
                      << ",\"robots\":" << instance.robots
                      << ",\"target_cells\":"
                      << instance.target_cells.size()
                      << ",\"useful_center_vertices\":"
                      << graph.vertices.size()
                      << ",\"movement_arcs\":" << graph.arcs.size()
                      << ",\"cutter_offsets\":"
                      << instance.cutter_offsets.size()
                      << ",\"graph_diameter\":" << graph.diameter
                      << ",\"upper_bound\":" << graph.upper_bound
                      << ",\"model_fingerprint\":"
                      << cgshop2027::json::escapeString(result.fingerprint)
                      << ",\"variables\":" << model.variables.size()
                      << ",\"constraints\":" << model.constraints.size()
                      << ",\"nonzeros\":";
            std::size_t profile_nonzeros = 0;
            for(const auto& item : model.constraints)
                profile_nonzeros += item.second.coefficients.size();
            std::cout << profile_nonzeros
                      << ",\"cli_pre_scip_audit_seconds\":"
                      << (cli_pre_scip_audit_seconds
                              ? std::to_string(*cli_pre_scip_audit_seconds)
                              : "null")
                      << ",\"solve_initial_audit_seconds\":"
                      << (result.initial_audit_seconds
                              ? std::to_string(*result.initial_audit_seconds)
                              : "null")
                      << ",\"solve_initial_audit_fingerprint_seconds\":"
                      << (result.fingerprint_seconds
                              ? std::to_string(*result.fingerprint_seconds)
                              : "null")
                      << ",\"scip_environment_initialization_seconds\":"
                      << (result.environment_initialization_seconds
                              ? std::to_string(
                                    *result.environment_initialization_seconds)
                              : "null")
                      << ",\"scip_variable_construction_seconds\":"
                      << (result.variable_construction_seconds
                              ? std::to_string(
                                    *result.variable_construction_seconds)
                              : "null")
                      << ",\"scip_constraint_construction_seconds\":"
                      << (result.constraint_construction_seconds
                              ? std::to_string(
                                    *result.constraint_construction_seconds)
                              : "null")
                      << ",\"scip_original_problem_audit_seconds\":"
                      << (result.original_problem_audit_seconds
                              ? std::to_string(
                                    *result.original_problem_audit_seconds)
                              : "null")
                      << ",\"total_scip_loading_seconds\":"
                      << (result.model_construction_seconds
                              ? std::to_string(
                                    *result.model_construction_seconds)
                              : "null")
                      << ",\"scip_variable_count\":"
                      << (result.scip_variable_count
                              ? std::to_string(*result.scip_variable_count)
                              : "null")
                      << ",\"scip_constraint_count\":"
                      << (result.scip_constraint_count
                              ? std::to_string(*result.scip_constraint_count)
                              : "null")
                      << ",\"errors\":[";
            for(std::size_t index = 0; index < result.errors.size(); ++index)
            {
                if(index != 0U)
                    std::cout << ",";
                std::cout << cgshop2027::json::escapeString(
                    result.errors[index]);
            }
            std::cout << "]}\n";
            return result.termination ==
                           cgshop::solvers::scip::ScipTermination::SolverError
                       ? 2
                       : 0;
        }

        memory_trace.record(
            "immediately_before_native_result_serialization",
            result.scip_variable_count, result.scip_constraint_count);
        std::cout << "{"
                  << "\"builder_mode\":\"native_cpp_p1b_general_integer\","
                  << "\"specification_version\":\""
                  << model.specification_version << "\","
                  << "\"instance_identity\":"
                  << cgshop2027::json::escapeString(model.instance_identity)
                  << ","
                  << "\"source_sha256\":\""
                  << model.source_sha256 << "\","
                  << "\"graph_construction_seconds\":"
                  << graph_seconds << ","
                  << "\"native_model_build_seconds\":"
                  << native_model_seconds << ","
                  << "\"model_fingerprint\":\""
                  << result.fingerprint << "\","
                  << "\"termination\":\""
                  << cgshop::solvers::scip::termination_name(result.termination)
                  << "\","
                  << "\"status\":\"" << result.status_name << "\","
                  << "\"incumbent_exists\":"
                  << (result.incumbent_exists ? "true" : "false") << ","
                  << "\"optimality_proven\":"
                  << (result.optimality_proven ? "true" : "false") << ","
                  << "\"primal_feasibility_tolerance\":"
                  << result.primal_feasibility_tolerance << ","
                  << "\"node_count\":"
                  << (result.node_count ? std::to_string(*result.node_count) : "null")
                  << ",\"elapsed_seconds\":"
                  << (result.elapsed_seconds ? std::to_string(*result.elapsed_seconds) : "null")
                  << ",\"primal_objective\":"
                  << (result.primal_objective ? std::to_string(*result.primal_objective) : "null")
                  << ",\"dual_bound\":"
                  << (result.dual_bound ? std::to_string(*result.dual_bound) : "null")
                  << ",\"absolute_gap\":"
                  << (result.absolute_gap ? std::to_string(*result.absolute_gap) : "null")
                  << ",\"relative_gap\":"
                  << (result.relative_gap ? std::to_string(*result.relative_gap) : "null")
                  << ",\"recomputed_objective\":"
                  << (result.recomputed_objective ? std::to_string(*result.recomputed_objective) : "null")
                  << ",\"scip_model_construction_seconds\":"
                  << (result.model_construction_seconds ? std::to_string(*result.model_construction_seconds) : "null")
                  << ",\"scip_solve_wall_seconds\":"
                  << (result.solve_seconds ? std::to_string(*result.solve_seconds) : "null")
                  << ",\"solution_extraction_seconds\":"
                  << (result.extraction_seconds ? std::to_string(*result.extraction_seconds) : "null")
                  << ",\"library_path\":\"" << result.library_path << "\","
                  << "\"variable_count\":" << model.variables.size()
                  << ",\"constraint_count\":" << model.constraints.size()
                  << ",\"nonzero_count\":";
        std::size_t nonzeros = 0;
        for(const auto& item : model.constraints)
            nonzeros += item.second.coefficients.size();
        std::cout << nonzeros << ",\"raw_values\":{";
        bool first = true;
        for(const auto& value : result.raw_values)
        {
            if(!first)
                std::cout << ",";
            first = false;
            std::cout << "\"" << value.first << "\":" << value.second;
        }
        std::cout << "},\"errors\":[";
        first = true;
        for(const auto& error : result.errors)
        {
            if(!first)
                std::cout << ",";
            first = false;
            std::cout << "\"";
            for(char character : error)
            {
                if(character == '"' || character == '\\')
                    std::cout << '\\';
                if(character >= 32)
                    std::cout << character;
            }
            std::cout << "\"";
        }
        std::cout << "]}\n";
        return result.termination == cgshop::solvers::scip::ScipTermination::SolverError
                   ? 2
                   : 0;
    }
    catch(const std::exception& error)
    {
        std::cerr << "Native P1B solver failed: " << error.what() << "\n";
        return 2;
    }
}
