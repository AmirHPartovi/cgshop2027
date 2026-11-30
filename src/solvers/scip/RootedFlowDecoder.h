#pragma once

#include "RootedFlowBuilder.h"

#include <cstdint>
#include <map>
#include <optional>
#include <stdexcept>
#include <string>
#include <vector>

namespace cgshop::solvers::scip {

enum class DecodeErrorCategory {
    Envelope,
    Provenance,
    Assignment,
    Model,
    DecodedResult
};

class RootedFlowDecodeError : public std::runtime_error {
public:
    RootedFlowDecodeError(DecodeErrorCategory category,
                          const std::string& message);

    DecodeErrorCategory category() const noexcept { return category_; }

private:
    DecodeErrorCategory category_;
};

struct AssignmentValue {
    bool is_integer = false;
    std::int64_t integer_value = 0;
    double real_value = 0.0;

    long double as_long_double() const;
};

struct NormalizationProvenance {
    std::string status;
    double objective_value = 0.0;
    std::vector<std::string> errors;
    double integrality_tolerance = 0.0;
    double bound_tolerance = 0.0;
    std::optional<double> solver_feasibility_tolerance;
    double objective_tolerance = 0.0;
};

struct AcceptedAssignment {
    std::string model_fingerprint;
    std::string instance_identity;
    std::string source_sha256;
    NormalizationProvenance normalization;
    std::map<std::string, AssignmentValue> values;
};

struct DecodedTour {
    int robot = 0;
    std::vector<P1bPoint> points;
    std::int64_t length = 0;
};

struct DecodedResult {
    std::string instance_identity;
    std::string source_sha256;
    std::vector<DecodedTour> tours;
    std::int64_t objective = 0;
};

AcceptedAssignment parse_accepted_assignment(const JsonValue& root);
AcceptedAssignment load_accepted_assignment(const std::string& path);

DecodedResult decode_accepted_assignment(const LinearModel& model,
                                         const P1bGraph& graph,
                                         const P1bInstance& instance,
                                         const AcceptedAssignment& accepted);

} // namespace cgshop::solvers::scip
