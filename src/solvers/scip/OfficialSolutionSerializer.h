#pragma once

#include "RootedFlowDecoder.h"

#include <string>

namespace cgshop::solvers::scip {

void validate_decoded_result(const P1bInstance& instance,
                             const P1bGraph& graph,
                             const DecodedResult& result);

std::string serialize_official_solution(const P1bInstance& instance,
                                        const P1bGraph& graph,
                                        const DecodedResult& result);

void write_official_solution_atomic(const P1bInstance& instance,
                                    const P1bGraph& graph,
                                    const DecodedResult& result,
                                    const std::string& output_path);

} // namespace cgshop::solvers::scip
