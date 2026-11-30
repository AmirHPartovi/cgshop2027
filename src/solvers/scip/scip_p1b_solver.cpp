#include "LinearModel.h"
#include "OfficialInput.h"
#include "OfficialSolutionSerializer.h"
#include "RootedFlowBuilder.h"
#include "ScipBackend.h"
#include "io/Json.h"

#include <cstdint>
#include <chrono>
#include <cstdlib>
#include <iostream>
#include <optional>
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
    try
    {
        cgshop::solvers::scip::P1bInstance instance;
        std::optional<cgshop::solvers::scip::OfficialInput> official_input;
        const bool official_mode = has_option(argc, argv, "--official-input");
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

            official_input.emplace(cgshop::solvers::scip::read_official_input(
                required_option(argc, argv, "--official-input")));
            if(has_option(argc, argv, "--export-instance-only"))
            {
                std::cout << official_input->canonical_snapshot() << "\n";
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
        const auto model_start = std::chrono::steady_clock::now();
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
        if(official_mode)
        {
            const cgshop::solvers::scip::ScipAuditResult audit =
                backend.audit(model);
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
