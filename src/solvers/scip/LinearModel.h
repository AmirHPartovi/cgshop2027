#pragma once

#include "Json.h"

#include <cstdint>
#include <map>
#include <optional>
#include <string>
#include <vector>

namespace cgshop::solvers::scip {

enum class VariableDomain { Binary, GeneralInteger, Continuous };
enum class ConstraintSense { Equal, LessEqual, GreaterEqual };
enum class ObjectiveSense { Minimize, Maximize };

struct LinearVariable {
    std::string id;
    std::string family;
    VariableDomain domain = VariableDomain::Continuous;
    std::int64_t lower_bound = 0;
    std::optional<std::int64_t> upper_bound;
};

struct LinearConstraint {
    std::string id;
    std::string family;
    std::map<std::string, std::int64_t> coefficients;
    ConstraintSense sense = ConstraintSense::Equal;
    std::int64_t rhs = 0;
};

struct LinearObjective {
    ObjectiveSense sense = ObjectiveSense::Minimize;
    std::map<std::string, std::int64_t> coefficients;
    std::int64_t constant = 0;
};

struct LinearModel {
    std::string formulation;
    std::string instance_identity;
    std::string source_sha256;
    std::string specification_version;
    bool allow_empty_instance_identity = false;
    std::map<std::string, LinearVariable> variables;
    std::map<std::string, LinearConstraint> constraints;
    LinearObjective objective;
};

LinearModel parse_linear_model(const JsonValue& root);
LinearModel load_linear_model(const std::string& path);
void validate_linear_model(const LinearModel& model);

std::string sha256_hex(const std::string& input);
std::string canonical_model_fingerprint(const LinearModel& model);
std::string canonical_model_json(const LinearModel& model);
std::string variable_domain_name(VariableDomain domain);
std::string constraint_sense_name(ConstraintSense sense);

} // namespace cgshop::solvers::scip
