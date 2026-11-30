#include "RootedFlowDecoder.h"

#include "LinearModel.h"

#include <gmpxx.h>

#include <algorithm>
#include <cerrno>
#include <cmath>
#include <cstdlib>
#include <iomanip>
#include <limits>
#include <queue>
#include <set>
#include <sstream>

namespace cgshop::solvers::scip {

namespace {

[[noreturn]] void fail(DecodeErrorCategory category,
                       const std::string& message)
{
    throw RootedFlowDecodeError(category, message);
}

void require_object_fields(const JsonValue& value,
                           const std::set<std::string>& expected,
                           const std::string& context)
{
    if(value.type != JsonValue::Type::Object)
        fail(DecodeErrorCategory::Envelope, context + " must be an object");
    std::set<std::string> actual;
    for(const auto& item : value.object)
        actual.insert(item.first);
    if(actual != expected)
        fail(DecodeErrorCategory::Envelope,
             context + " has missing or unexpected fields");
}

std::string required_string(const JsonValue& object,
                            const std::string& key,
                            const std::string& context)
{
    const JsonValue& value = object.at(key);
    if(value.type != JsonValue::Type::String)
        fail(DecodeErrorCategory::Envelope, context + "." + key + " must be a string");
    return value.string;
}

double finite_number(const JsonValue& value, const std::string& context)
{
    if(value.type != JsonValue::Type::Number)
        fail(DecodeErrorCategory::Envelope, context + " must be a number");
    errno = 0;
    char* end = nullptr;
    const double result = std::strtod(value.number.c_str(), &end);
    if(errno == ERANGE || end == value.number.c_str() || *end != '\0' ||
       !std::isfinite(result))
        fail(DecodeErrorCategory::Envelope, context + " must be a finite number");
    return result;
}

bool integer_token(const std::string& text)
{
    return text.find_first_of(".eE") == std::string::npos;
}

AssignmentValue parse_assignment_value(const JsonValue& value,
                                       const std::string& variable_id)
{
    if(value.type != JsonValue::Type::Number)
        fail(DecodeErrorCategory::Assignment,
             "assignment value for " + variable_id + " must be numeric");
    AssignmentValue result;
    if(integer_token(value.number))
    {
        try
        {
            std::size_t consumed = 0;
            result.integer_value = std::stoll(value.number, &consumed);
            if(consumed != value.number.size())
                throw std::invalid_argument("trailing characters");
        }
        catch(const std::exception&)
        {
            fail(DecodeErrorCategory::Assignment,
                 "integer assignment value for " + variable_id +
                     " is outside the native signed 64-bit range");
        }
        result.is_integer = true;
        result.real_value = static_cast<double>(result.integer_value);
        return result;
    }

    result.real_value = finite_number(value, "assignment value for " + variable_id);
    return result;
}

double optional_tolerance(const JsonValue& value,
                          const std::string& name,
                          bool nullable)
{
    if(nullable && value.type == JsonValue::Type::Null)
        return -1.0;
    const double result = finite_number(value, "normalization.policy." + name);
    if(result < 0.0)
        fail(DecodeErrorCategory::Envelope,
             "normalization.policy." + name + " must be nonnegative");
    return result;
}

void require_sha256(const std::string& value, const std::string& field)
{
    if(value.size() != 64 ||
       !std::all_of(value.begin(), value.end(), [](char character) {
           return (character >= '0' && character <= '9') ||
                  (character >= 'a' && character <= 'f');
       }))
        fail(DecodeErrorCategory::Envelope,
             field + " must be 64 lowercase hexadecimal characters");
}

std::size_t vertex_index(const std::map<P1bPoint, std::size_t>& indices,
                         const P1bPoint& point)
{
    auto found = indices.find(point);
    if(found == indices.end())
        fail(DecodeErrorCategory::Model,
             "movement arc references a vertex outside the P1B graph");
    return found->second;
}

const AssignmentValue& assignment_value(
    const LinearModel& model,
    const std::map<std::string, AssignmentValue>& assignment,
    const std::string& variable_id)
{
    if(model.variables.find(variable_id) == model.variables.end())
        fail(DecodeErrorCategory::Model,
             "rebuilt P1B model lacks expected variable " + variable_id);
    auto found = assignment.find(variable_id);
    if(found == assignment.end())
        fail(DecodeErrorCategory::Assignment,
             "assignment is missing model variable " + variable_id);
    return found->second;
}

mpz_class big_integer(std::int64_t value)
{
    return mpz_class(std::to_string(value));
}

struct LinearValue {
    bool is_integer = false;
    mpz_class integer_value = 0;
    double real_value = 0.0;
};

double python_fsum(const std::vector<double>& values)
{
    std::vector<double> partials;
    partials.reserve(values.size());
    for(double value : values)
    {
        std::size_t kept = 0;
        const std::size_t size = partials.size();
        for(std::size_t index = 0; index < size; ++index)
        {
            double other = partials[index];
            if(std::fabs(value) < std::fabs(other))
                std::swap(value, other);
            const double high = value + other;
            const double rounded_other = high - value;
            const double low = other - rounded_other;
            if(low != 0.0)
                partials[kept++] = low;
            value = high;
        }
        partials.resize(kept);
        partials.push_back(value);
    }

    if(partials.empty())
        return 0.0;

    std::size_t remaining = partials.size();
    double high = partials[--remaining];
    double low = 0.0;
    while(remaining > 0)
    {
        const double previous_high = high;
        const double other = partials[--remaining];
        high = previous_high + other;
        const double rounded_other = high - previous_high;
        low = other - rounded_other;
        if(low != 0.0)
            break;
    }
    if(remaining > 0 &&
       ((low < 0.0 && partials[remaining - 1] < 0.0) ||
        (low > 0.0 && partials[remaining - 1] > 0.0)))
    {
        const double doubled_low = low * 2.0;
        const double rounded = high + doubled_low;
        if(doubled_low == rounded - high)
            high = rounded;
    }
    return high;
}

LinearValue linear_value(
    const std::map<std::string, std::int64_t>& coefficients,
    const std::map<std::string, AssignmentValue>& assignment)
{
    bool all_integer = true;
    for(const auto& item : coefficients)
    {
        const auto found = assignment.find(item.first);
        if(found == assignment.end())
            fail(DecodeErrorCategory::Assignment,
                 "constraint references missing assignment variable " + item.first);
        all_integer = all_integer && found->second.is_integer;
    }

    if(all_integer)
    {
        LinearValue result;
        result.is_integer = true;
        for(const auto& item : coefficients)
            result.integer_value +=
                big_integer(item.second) *
                big_integer(assignment.at(item.first).integer_value);
        return result;
    }

    std::vector<double> terms;
    terms.reserve(coefficients.size());
    for(const auto& item : coefficients)
    {
        const AssignmentValue& value = assignment.at(item.first);
        if(value.is_integer)
        {
            const mpz_class product =
                big_integer(item.second) * big_integer(value.integer_value);
            const std::string exact_product = product.get_str();
            errno = 0;
            char* end = nullptr;
            const double converted = std::strtod(exact_product.c_str(), &end);
            if(errno == ERANGE || end == exact_product.c_str() || *end != '\0' ||
               !std::isfinite(converted))
                fail(DecodeErrorCategory::Assignment,
                     "constraint term for " + item.first + " is not finite");
            terms.push_back(converted);
        }
        else
            terms.push_back(static_cast<double>(item.second) * value.real_value);
    }
    const double result = python_fsum(terms);
    if(!std::isfinite(result))
        fail(DecodeErrorCategory::Assignment,
             "constraint row value is not finite");
    return LinearValue{false, 0, result};
}

bool integer_violation_exceeds(const mpz_class& violation, double tolerance)
{
    if(violation == 0)
        return false;
    if(tolerance < 1.0)
        return true;

    std::ostringstream threshold_text;
    threshold_text << std::fixed << std::setprecision(0) << std::floor(tolerance);
    const mpz_class threshold(threshold_text.str());
    return violation > threshold;
}

bool constraint_violation_exceeds(const LinearValue& left,
                                  const LinearConstraint& constraint,
                                  double tolerance)
{
    if(left.is_integer)
    {
        mpz_class violation;
        const mpz_class rhs(std::to_string(constraint.rhs));
        if(constraint.sense == ConstraintSense::Equal)
            violation = left.integer_value - rhs;
        else if(constraint.sense == ConstraintSense::LessEqual)
        {
            violation = left.integer_value - rhs;
            if(violation < 0)
                violation = 0;
        }
        else
        {
            violation = rhs - left.integer_value;
            if(violation < 0)
                violation = 0;
        }
        if(violation < 0)
            violation = -violation;
        return integer_violation_exceeds(violation, tolerance);
    }

    const double rhs = static_cast<double>(constraint.rhs);
    double violation = 0.0;
    if(constraint.sense == ConstraintSense::Equal)
        violation = std::fabs(left.real_value - rhs);
    else if(constraint.sense == ConstraintSense::LessEqual)
        violation = std::max(0.0, left.real_value - rhs);
    else
        violation = std::max(0.0, rhs - left.real_value);
    return violation > tolerance;
}

} // namespace

RootedFlowDecodeError::RootedFlowDecodeError(
    DecodeErrorCategory category,
    const std::string& message)
    : std::runtime_error(message), category_(category)
{
}

long double AssignmentValue::as_long_double() const
{
    return is_integer ? static_cast<long double>(integer_value)
                      : static_cast<long double>(real_value);
}

AcceptedAssignment parse_accepted_assignment(const JsonValue& root)
{
    require_object_fields(root,
                          {"contract", "version", "normalizer", "model_fingerprint",
                           "instance_identity", "source_sha256", "normalization"},
                          "accepted assignment");
    if(required_string(root, "contract", "accepted assignment") !=
       "cgshop2027-rooted-flow-accepted-assignment")
        fail(DecodeErrorCategory::Envelope, "unsupported accepted-assignment contract");
    const JsonValue& version = root.at("version");
    if(version.type != JsonValue::Type::Number || version.number != "1")
        fail(DecodeErrorCategory::Envelope, "accepted-assignment version must be 1");
    if(required_string(root, "normalizer", "accepted assignment") !=
       "tools.rooted_flow.normalization.normalize_assignment")
        fail(DecodeErrorCategory::Envelope,
             "accepted assignment does not identify the authoritative Python normalizer");

    AcceptedAssignment result;
    result.model_fingerprint =
        required_string(root, "model_fingerprint", "accepted assignment");
    result.instance_identity =
        required_string(root, "instance_identity", "accepted assignment");
    result.source_sha256 =
        required_string(root, "source_sha256", "accepted assignment");
    require_sha256(result.model_fingerprint, "model_fingerprint");
    require_sha256(result.source_sha256, "source_sha256");

    const JsonValue& normalization = root.at("normalization");
    require_object_fields(normalization,
                          {"status", "objective_value", "errors", "policy",
                           "assignment"},
                          "normalization");
    result.normalization.status =
        required_string(normalization, "status", "normalization");
    result.normalization.objective_value =
        finite_number(normalization.at("objective_value"),
                      "normalization.objective_value");
    const JsonValue& errors = normalization.at("errors");
    if(errors.type != JsonValue::Type::Array)
        fail(DecodeErrorCategory::Envelope, "normalization.errors must be an array");
    for(const JsonValue& error : errors.array)
    {
        if(error.type != JsonValue::Type::String)
            fail(DecodeErrorCategory::Envelope,
                 "normalization.errors entries must be strings");
        result.normalization.errors.push_back(error.string);
    }

    const JsonValue& policy = normalization.at("policy");
    require_object_fields(policy,
                          {"integrality_tolerance", "bound_tolerance",
                           "solver_feasibility_tolerance", "objective_tolerance"},
                          "normalization.policy");
    result.normalization.integrality_tolerance =
        optional_tolerance(policy.at("integrality_tolerance"),
                           "integrality_tolerance", false);
    result.normalization.bound_tolerance =
        optional_tolerance(policy.at("bound_tolerance"), "bound_tolerance", false);
    const double feasibility_tolerance =
        optional_tolerance(policy.at("solver_feasibility_tolerance"),
                           "solver_feasibility_tolerance", true);
    if(feasibility_tolerance >= 0.0)
        result.normalization.solver_feasibility_tolerance = feasibility_tolerance;
    result.normalization.objective_tolerance =
        optional_tolerance(policy.at("objective_tolerance"),
                           "objective_tolerance", false);
    if(result.normalization.integrality_tolerance >= 0.5)
        fail(DecodeErrorCategory::Envelope,
             "normalization.policy.integrality_tolerance must be less than 0.5");

    const JsonValue& assignment = normalization.at("assignment");
    if(assignment.type != JsonValue::Type::Object)
        fail(DecodeErrorCategory::Envelope, "normalization.assignment must be an object");
    for(const auto& item : assignment.object)
        result.values.emplace(item.first,
                              parse_assignment_value(item.second, item.first));
    if(result.normalization.status != "ACCEPTED")
        fail(DecodeErrorCategory::Assignment,
             "native decoding requires normalization status ACCEPTED");
    if(!result.normalization.errors.empty())
        fail(DecodeErrorCategory::Assignment,
             "accepted normalization contains error diagnostics");
    return result;
}

AcceptedAssignment load_accepted_assignment(const std::string& path)
{
    try
    {
        return parse_accepted_assignment(parse_json_file(path));
    }
    catch(const RootedFlowDecodeError&)
    {
        throw;
    }
    catch(const std::exception& error)
    {
        fail(DecodeErrorCategory::Envelope,
             "cannot read accepted assignment " + path + ": " + error.what());
    }
}

DecodedResult decode_accepted_assignment(const LinearModel& model,
                                         const P1bGraph& graph,
                                         const P1bInstance& instance,
                                         const AcceptedAssignment& accepted)
{
    if(model.formulation != "general_integer")
        fail(DecodeErrorCategory::Model,
             "native decoder supports only the native General-Integer P1B model");
    if(model.specification_version != "A5-03-P1B-v1")
        fail(DecodeErrorCategory::Model,
             "native decoder requires the frozen A5-03-P1B-v1 model");
    if(model.instance_identity != instance.instance_identity ||
       accepted.instance_identity != instance.instance_identity)
        fail(DecodeErrorCategory::Provenance,
             "accepted assignment instance identity does not match the canonical instance");
    if(model.source_sha256 != instance.source_sha256 ||
       accepted.source_sha256 != instance.source_sha256)
        fail(DecodeErrorCategory::Provenance,
             "accepted assignment source SHA-256 does not match the canonical input bytes");
    if(accepted.model_fingerprint != canonical_model_fingerprint(model))
        fail(DecodeErrorCategory::Provenance,
             "accepted assignment model fingerprint does not match the rebuilt native model");
    if(accepted.normalization.status != "ACCEPTED" ||
       !accepted.normalization.errors.empty())
        fail(DecodeErrorCategory::Assignment,
             "native decoding requires a complete ACCEPTED normalization result");
    if(!std::isfinite(accepted.normalization.integrality_tolerance) ||
       !std::isfinite(accepted.normalization.bound_tolerance) ||
       !std::isfinite(accepted.normalization.objective_tolerance) ||
       accepted.normalization.integrality_tolerance < 0.0 ||
       accepted.normalization.integrality_tolerance >= 0.5 ||
       accepted.normalization.bound_tolerance < 0.0 ||
       accepted.normalization.objective_tolerance < 0.0 ||
       !std::isfinite(accepted.normalization.objective_value))
        fail(DecodeErrorCategory::Envelope,
             "normalization policy or objective provenance is invalid");
    if(accepted.normalization.solver_feasibility_tolerance &&
       (!std::isfinite(*accepted.normalization.solver_feasibility_tolerance) ||
        *accepted.normalization.solver_feasibility_tolerance < 0.0))
        fail(DecodeErrorCategory::Envelope,
             "normalization solver feasibility tolerance is invalid");

    std::set<std::string> expected_ids;
    for(const auto& item : model.variables)
        expected_ids.insert(item.first);
    std::set<std::string> supplied_ids;
    for(const auto& item : accepted.values)
        supplied_ids.insert(item.first);
    if(expected_ids != supplied_ids)
    {
        for(const std::string& id : expected_ids)
            if(supplied_ids.find(id) == supplied_ids.end())
                fail(DecodeErrorCategory::Assignment,
                     "assignment is missing model variable " + id);
        for(const std::string& id : supplied_ids)
            if(expected_ids.find(id) == expected_ids.end())
                fail(DecodeErrorCategory::Assignment,
                     "assignment contains unknown model variable " + id);
    }

    for(const auto& item : model.variables)
    {
        const LinearVariable& variable = item.second;
        const AssignmentValue& value = accepted.values.at(item.first);
        const long double numeric = value.as_long_double();
        if(!std::isfinite(numeric))
            fail(DecodeErrorCategory::Assignment,
                 variable.id + " must be a finite normalized value");
        if(!variable.upper_bound)
            fail(DecodeErrorCategory::Model,
                 variable.id + " lacks a finite upper bound");
        if(variable.domain == VariableDomain::Binary)
        {
            if(!value.is_integer ||
               (value.integer_value != 0 && value.integer_value != 1))
                fail(DecodeErrorCategory::Assignment,
                     variable.id + " must be a binary integer");
        }
        else if(variable.domain == VariableDomain::GeneralInteger)
        {
            if(!value.is_integer)
                fail(DecodeErrorCategory::Assignment,
                     variable.id + " must be an exact integer");
        }
        else if(value.is_integer)
        {
            fail(DecodeErrorCategory::Assignment,
                 variable.id +
                     " must retain the floating-point type produced by normalization");
        }
        if(numeric < static_cast<long double>(variable.lower_bound) ||
           numeric > static_cast<long double>(*variable.upper_bound))
            fail(DecodeErrorCategory::Assignment,
                 variable.id + " is outside its normalized bounds");
    }

    for(const auto& item : model.constraints)
    {
        const LinearConstraint& constraint = item.second;
        const LinearValue left =
            linear_value(constraint.coefficients, accepted.values);
        const double tolerance =
            accepted.normalization.solver_feasibility_tolerance.value_or(0.0);
        if(constraint_violation_exceeds(left, constraint, tolerance))
            fail(DecodeErrorCategory::Assignment,
                 "constraint " + constraint.id +
                     " violates the accepted normalization feasibility tolerance");
    }

    const LinearValue objective =
        linear_value(model.objective.coefficients, accepted.values);
    double recomputed_objective = objective.real_value;
    if(objective.is_integer)
    {
        const std::string exact_objective = objective.integer_value.get_str();
        errno = 0;
        char* end = nullptr;
        recomputed_objective = std::strtod(exact_objective.c_str(), &end);
        if(errno == ERANGE || end == exact_objective.c_str() || *end != '\0')
            fail(DecodeErrorCategory::Assignment,
                 "recomputed objective is outside the finite numeric range");
    }
    recomputed_objective += static_cast<double>(model.objective.constant);
    if(!std::isfinite(recomputed_objective) ||
       std::fabs(recomputed_objective -
                 accepted.normalization.objective_value) >
           accepted.normalization.objective_tolerance)
        fail(DecodeErrorCategory::Assignment,
             "normalized objective provenance does not match the rebuilt model");

    if(graph.outgoing.size() != graph.vertices.size() ||
       graph.incoming.size() != graph.vertices.size())
        fail(DecodeErrorCategory::Model,
             "P1B graph adjacency dimensions do not match its vertices");

    std::map<P1bPoint, std::size_t> indices;
    for(std::size_t index = 0; index < graph.vertices.size(); ++index)
        if(!indices.emplace(graph.vertices[index], index).second)
            fail(DecodeErrorCategory::Model, "P1B graph contains a duplicate vertex");

    DecodedResult result;
    result.instance_identity = model.instance_identity;
    result.source_sha256 = model.source_sha256;
    result.tours.reserve(static_cast<std::size_t>(instance.robots));

    for(int robot = 0; robot < instance.robots; ++robot)
    {
        std::vector<std::size_t> roots;
        std::vector<bool> visited(graph.vertices.size(), false);
        for(std::size_t index = 0; index < graph.vertices.size(); ++index)
        {
            const P1bPoint& vertex = graph.vertices[index];
            const AssignmentValue& root = assignment_value(
                model, accepted.values, P1bVariableIds::root(robot, vertex));
            const AssignmentValue& is_visited = assignment_value(
                model, accepted.values, P1bVariableIds::visited(robot, vertex));
            if(root.integer_value == 1)
                roots.push_back(index);
            visited[index] = is_visited.integer_value == 1;
        }
        if(roots.size() != 1U)
            fail(DecodeErrorCategory::Assignment,
                 "robot " + std::to_string(robot) + " must have exactly one root");
        const std::size_t root = roots.front();
        if(!visited[root])
            fail(DecodeErrorCategory::Assignment,
                 "robot " + std::to_string(robot) + " root is not visited");

        struct EdgeRun {
            std::size_t head;
            std::int64_t remaining;
        };
        std::vector<std::vector<EdgeRun>> runs(graph.vertices.size());
        std::vector<std::vector<std::size_t>> support(graph.vertices.size());
        std::vector<mpz_class> out_count(graph.vertices.size());
        std::vector<mpz_class> in_count(graph.vertices.size());
        std::map<std::pair<std::size_t, std::size_t>, std::int64_t>
            selected_multiplicities;

        for(const P1bMovementArc& arc : graph.arcs)
        {
            const AssignmentValue& active = assignment_value(
                model, accepted.values, P1bVariableIds::active_arc(robot, arc));
            const AssignmentValue& multiplicity = assignment_value(
                model, accepted.values, P1bVariableIds::multiplicity(robot, arc));
            const std::int64_t w = active.integer_value;
            const std::int64_t x = multiplicity.integer_value;
            if((w == 1 && x == 0) || (w == 0 && x != 0))
                fail(DecodeErrorCategory::Assignment,
                     "activation mismatch for robot " + std::to_string(robot));
            if(x == 0)
                continue;

            const std::size_t tail = vertex_index(indices, arc.tail);
            const std::size_t head = vertex_index(indices, arc.head);
            if(!visited[tail] || !visited[head])
                fail(DecodeErrorCategory::Assignment,
                     "positive arc has an unvisited endpoint for robot " +
                         std::to_string(robot));
            runs[tail].push_back(EdgeRun{head, x});
            support[tail].push_back(head);
            out_count[tail] += big_integer(x);
            in_count[head] += big_integer(x);
            if(!selected_multiplicities.emplace(
                    std::make_pair(tail, head), x).second)
                fail(DecodeErrorCategory::Model,
                     "P1B graph contains duplicate directed arcs");
        }

        for(std::size_t index = 0; index < graph.vertices.size(); ++index)
            if(out_count[index] != in_count[index])
                fail(DecodeErrorCategory::Assignment,
                     "Euler balance fails for robot " + std::to_string(robot) +
                         " at vertex (" + std::to_string(graph.vertices[index].x) +
                         "," + std::to_string(graph.vertices[index].y) + ")");

        std::vector<bool> reached(graph.vertices.size(), false);
        std::queue<std::size_t> pending;
        reached[root] = true;
        pending.push(root);
        while(!pending.empty())
        {
            const std::size_t tail = pending.front();
            pending.pop();
            for(std::size_t head : support[tail])
            {
                if(!reached[head])
                {
                    reached[head] = true;
                    pending.push(head);
                }
            }
        }
        for(std::size_t index = 0; index < visited.size(); ++index)
            if(visited[index] && !reached[index])
                fail(DecodeErrorCategory::Assignment,
                     "robot " + std::to_string(robot) +
                         " has visited vertices disconnected from its root");

        for(auto& edges : runs)
            std::sort(edges.begin(), edges.end(),
                      [&graph](const EdgeRun& left, const EdgeRun& right) {
                          const P1bPoint& a = graph.vertices[left.head];
                          const P1bPoint& b = graph.vertices[right.head];
                          if(a.y != b.y)
                              return a.y < b.y;
                          return a.x < b.x;
                      });

        std::vector<std::size_t> circuit;
        if(selected_multiplicities.empty())
        {
            circuit.push_back(root);
        }
        else
        {
            std::vector<std::size_t> cursors(graph.vertices.size(), 0);
            std::vector<std::size_t> stack{root};
            while(!stack.empty())
            {
                const std::size_t tail = stack.back();
                while(cursors[tail] < runs[tail].size() &&
                      runs[tail][cursors[tail]].remaining == 0)
                    ++cursors[tail];
                if(cursors[tail] == runs[tail].size())
                {
                    circuit.push_back(tail);
                    stack.pop_back();
                }
                else
                {
                    EdgeRun& edge = runs[tail][cursors[tail]];
                    --edge.remaining;
                    stack.push_back(edge.head);
                }
            }
            std::reverse(circuit.begin(), circuit.end());
        }

        if(circuit.empty() || circuit.front() != root ||
           circuit.back() != root)
            fail(DecodeErrorCategory::DecodedResult,
                 "robot " + std::to_string(robot) +
                     " Euler circuit does not close at its root");
        std::map<std::pair<std::size_t, std::size_t>, std::int64_t>
            consumed_multiplicities;
        for(std::size_t index = 1; index < circuit.size(); ++index)
            ++consumed_multiplicities[
                std::make_pair(circuit[index - 1], circuit[index])];
        if(consumed_multiplicities != selected_multiplicities)
            fail(DecodeErrorCategory::DecodedResult,
                 "robot " + std::to_string(robot) +
                     " Euler circuit does not consume selected multiplicities exactly");
        if(circuit.size() - 1U >
           static_cast<std::size_t>(std::numeric_limits<std::int64_t>::max()))
            fail(DecodeErrorCategory::DecodedResult,
                 "decoded tour length exceeds signed 64-bit range");

        DecodedTour tour;
        tour.robot = robot;
        tour.length = static_cast<std::int64_t>(circuit.size() - 1U);
        tour.points.reserve(circuit.size());
        for(std::size_t index : circuit)
            tour.points.push_back(graph.vertices[index]);
        result.objective = std::max(result.objective, tour.length);
        result.tours.push_back(std::move(tour));
    }

    auto makespan = accepted.values.find(P1bVariableIds::makespan());
    if(makespan == accepted.values.end())
        fail(DecodeErrorCategory::Assignment,
             "assignment is missing makespan variable L");
    if(std::fabs(static_cast<long double>(makespan->second.real_value) -
                 static_cast<long double>(result.objective)) >
       static_cast<long double>(accepted.normalization.objective_tolerance))
        fail(DecodeErrorCategory::Assignment,
             "L differs from decoded makespan beyond the normalized objective tolerance");

    return result;
}

} // namespace cgshop::solvers::scip
