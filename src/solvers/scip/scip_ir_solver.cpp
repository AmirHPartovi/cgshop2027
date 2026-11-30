#include "LinearModel.h"
#include "ScipBackend.h"

#include <iostream>
#include <iomanip>
#include <string>

int main(int argc, char** argv)
{
    if(argc < 2)
    {
        std::cerr << "usage: scip_ir_solver <linear-model.json> [threads] [time-limit] [node-limit]\n";
        return 64;
    }

    try
    {
        cgshop::solvers::scip::ScipSolveConfig config;
        if(argc >= 3)
            config.threads = std::stoi(argv[2]);
        if(argc >= 4)
            config.time_limit = std::stod(argv[3]);
        if(argc >= 5)
            config.node_limit = std::stoll(argv[4]);

        cgshop::solvers::scip::LinearModel model =
            cgshop::solvers::scip::load_linear_model(argv[1]);
        cgshop::solvers::scip::ScipBackend backend(config);
        cgshop::solvers::scip::ScipSolveResult result = backend.solve(model);

        std::cout << "{"
                  << "\"termination\":\"" << cgshop::solvers::scip::termination_name(result.termination) << "\","
                  << "\"status\":\"" << result.status_name << "\","
                  << "\"incumbent_exists\":" << (result.incumbent_exists ? "true" : "false") << ","
                  << "\"optimality_proven\":" << (result.optimality_proven ? "true" : "false") << ","
                  << "\"primal_feasibility_tolerance\":" << std::setprecision(17)
                  << result.primal_feasibility_tolerance << ","
                  << "\"library_path\":\"" << result.library_path << "\","
                  << "\"node_count\":"
                  << (result.node_count ? std::to_string(*result.node_count) : "null") << ","
                  << "\"elapsed_seconds\":"
                  << (result.elapsed_seconds ? std::to_string(*result.elapsed_seconds) : "null") << ","
                  << "\"primal_objective\":"
                  << (result.primal_objective ? std::to_string(*result.primal_objective) : "null") << ","
                  << "\"dual_bound\":"
                  << (result.dual_bound ? std::to_string(*result.dual_bound) : "null") << ","
                  << "\"absolute_gap\":"
                  << (result.absolute_gap ? std::to_string(*result.absolute_gap) : "null") << ","
                  << "\"relative_gap\":"
                  << (result.relative_gap ? std::to_string(*result.relative_gap) : "null") << ","
                  << "\"recomputed_objective\":"
                  << (result.recomputed_objective ? std::to_string(*result.recomputed_objective) : "null") << ","
                  << "\"fingerprint\":\"" << result.fingerprint << "\","
                  << "\"raw_values\":{";
        bool first = true;
        for(const auto& value : result.raw_values)
        {
            if(!first)
                std::cout << ",";
            first = false;
            std::cout << "\"" << value.first << "\":" << std::setprecision(17) << value.second;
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
        return result.termination == cgshop::solvers::scip::ScipTermination::SolverError ? 2 : 0;
    }
    catch(const std::exception& error)
    {
        std::cerr << "SCIP IR solver failed: " << error.what() << "\n";
        return 2;
    }
}
