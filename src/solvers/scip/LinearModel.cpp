#include "LinearModel.h"
#include "NativeMemoryTrace.h"

#include <charconv>
#include <array>
#include <cstdio>
#include <fstream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <iomanip>

namespace cgshop::solvers::scip {

namespace {

std::int64_t parse_integer(const JsonValue& value, const std::string& description)
{
    if(value.type != JsonValue::Type::Number)
        throw std::runtime_error(description + " must be a JSON number");
    std::int64_t result = 0;
    const char* begin = value.number.data();
    const char* end = begin + value.number.size();
    auto conversion = std::from_chars(begin, end, result);
    if(conversion.ec != std::errc() || conversion.ptr != end)
        throw std::runtime_error(description + " must be an exact signed 64-bit integer");
    return result;
}

std::string required_string(const JsonValue& object, const std::string& key)
{
    const JsonValue& value = object.at(key);
    if(value.type != JsonValue::Type::String)
        throw std::runtime_error("JSON key '" + key + "' must be a string");
    return value.string;
}

VariableDomain parse_domain(const std::string& name)
{
    if(name == "binary")
        return VariableDomain::Binary;
    if(name == "general_integer")
        return VariableDomain::GeneralInteger;
    if(name == "continuous")
        return VariableDomain::Continuous;
    throw std::runtime_error("invalid variable domain: " + name);
}

ConstraintSense parse_sense(const std::string& name)
{
    if(name == "=")
        return ConstraintSense::Equal;
    if(name == "<=")
        return ConstraintSense::LessEqual;
    if(name == ">=")
        return ConstraintSense::GreaterEqual;
    throw std::runtime_error("invalid constraint sense: " + name);
}

ObjectiveSense parse_objective_sense(const std::string& name)
{
    if(name == "minimize")
        return ObjectiveSense::Minimize;
    if(name == "maximize")
        return ObjectiveSense::Maximize;
    throw std::runtime_error("invalid objective sense: " + name);
}

} // namespace

LinearModel parse_linear_model(const JsonValue& root)
{
    if(root.type != JsonValue::Type::Object)
        throw std::runtime_error("LinearModel JSON root must be an object");

    LinearModel model;
    model.formulation = required_string(root, "formulation");
    if(model.formulation != "general_integer" && model.formulation != "binary_expanded")
        throw std::runtime_error("unsupported formulation: " + model.formulation);
    model.instance_identity = required_string(root, "instance_identity");
    model.source_sha256 = required_string(root, "source_sha256");
    model.specification_version = required_string(root, "specification_version");
    if(model.source_sha256.size() != 64)
        throw std::runtime_error("source_sha256 must contain exactly 64 characters");
    for(char character : model.source_sha256)
    {
        if(!((character >= '0' && character <= '9') ||
             (character >= 'a' && character <= 'f') ||
             (character >= 'A' && character <= 'F')))
            throw std::runtime_error("source_sha256 contains a non-hexadecimal character");
    }

    const JsonValue& variables = root.at("variables");
    if(variables.type != JsonValue::Type::Array)
        throw std::runtime_error("variables must be a JSON array");
    for(std::size_t i = 0; i < variables.array.size(); ++i)
    {
        const JsonValue& entry = variables.index(i);
        LinearVariable variable;
        variable.id = required_string(entry, "identifier");
        variable.family = required_string(entry, "family");
        if(variable.id.empty())
            throw std::runtime_error("variable identifier must not be empty");
        if(entry.at("domain").type != JsonValue::Type::String)
            throw std::runtime_error("variable domain must be a string");
        variable.domain = parse_domain(entry.at("domain").string);
        variable.lower_bound = parse_integer(entry.at("lower_bound"), "variable lower_bound");
        const JsonValue& upper = entry.at("upper_bound");
        if(upper.type == JsonValue::Type::Number)
            variable.upper_bound = parse_integer(upper, "variable upper_bound");
        else if(upper.type != JsonValue::Type::Null)
            throw std::runtime_error("variable upper_bound must be a number or null");
        if(variable.upper_bound && *variable.upper_bound < variable.lower_bound)
            throw std::runtime_error("variable upper bound is below lower bound: " + variable.id);
        if(variable.domain == VariableDomain::Binary &&
           (variable.lower_bound != 0 || !variable.upper_bound || *variable.upper_bound != 1))
            throw std::runtime_error("binary variable bounds must be [0,1]: " + variable.id);
        if(variable.domain == VariableDomain::GeneralInteger && variable.lower_bound < 0)
            throw std::runtime_error("general-integer lower bound must be nonnegative: " + variable.id);
        if(!model.variables.emplace(variable.id, variable).second)
            throw std::runtime_error("duplicate variable identifier: " + variable.id);
    }

    const JsonValue& constraints = root.at("constraints");
    if(constraints.type != JsonValue::Type::Array)
        throw std::runtime_error("constraints must be a JSON array");
    for(std::size_t i = 0; i < constraints.array.size(); ++i)
    {
        const JsonValue& entry = constraints.index(i);
        LinearConstraint constraint;
        constraint.id = required_string(entry, "identifier");
        constraint.family = required_string(entry, "family");
        if(constraint.id.empty())
            throw std::runtime_error("constraint identifier must not be empty");
        constraint.sense = parse_sense(required_string(entry, "sense"));
        constraint.rhs = parse_integer(entry.at("rhs"), "constraint rhs");
        const JsonValue& coefficients = entry.at("coefficients");
        if(coefficients.type != JsonValue::Type::Object)
            throw std::runtime_error("constraint coefficients must be an object");
        for(const auto& item : coefficients.object)
        {
            if(item.first.empty())
                throw std::runtime_error("constraint coefficient variable ID must not be empty");
            if(model.variables.find(item.first) == model.variables.end())
                throw std::runtime_error("constraint " + constraint.id +
                                         " references missing variable " + item.first);
            std::int64_t coefficient = parse_integer(item.second,
                                                      "constraint coefficient");
            if(coefficient == 0)
                throw std::runtime_error("zero constraint coefficients are not allowed");
            constraint.coefficients.emplace(item.first, coefficient);
        }
        if(!model.constraints.emplace(constraint.id, constraint).second)
            throw std::runtime_error("duplicate constraint identifier: " + constraint.id);
    }

    const JsonValue& objective = root.at("objective");
    model.objective.sense = parse_objective_sense(required_string(objective, "sense"));
    model.objective.constant = parse_integer(objective.at("constant"), "objective constant");
    const JsonValue& objective_coefficients = objective.at("coefficients");
    if(objective_coefficients.type != JsonValue::Type::Object)
        throw std::runtime_error("objective coefficients must be an object");
    for(const auto& item : objective_coefficients.object)
    {
        if(model.variables.find(item.first) == model.variables.end())
            throw std::runtime_error("objective references missing variable " + item.first);
        std::int64_t coefficient = parse_integer(item.second, "objective coefficient");
        if(coefficient == 0)
            throw std::runtime_error("zero objective coefficients are not allowed");
        model.objective.coefficients.emplace(item.first, coefficient);
    }

    return model;
}

LinearModel load_linear_model(const std::string& path)
{
    return parse_linear_model(parse_json_file(path));
}

void validate_linear_model(const LinearModel& model)
{
    if(model.formulation != "general_integer" &&
       model.formulation != "binary_expanded")
        throw std::runtime_error("unsupported formulation: " + model.formulation);
    if(model.instance_identity.empty() &&
       !model.allow_empty_instance_identity)
        throw std::runtime_error("instance identity is required");
    if(model.source_sha256.size() != 64)
        throw std::runtime_error("source SHA-256 must contain 64 characters");

    for(const auto& item : model.variables)
    {
        if(item.first != item.second.id)
            throw std::runtime_error("variable dictionary key differs from identifier");
        if(item.second.domain == VariableDomain::Binary &&
           (item.second.lower_bound != 0 ||
            !item.second.upper_bound ||
            *item.second.upper_bound != 1))
            throw std::runtime_error("binary variable bounds must be [0,1]");
    }
    for(const auto& item : model.constraints)
    {
        if(item.first != item.second.id)
            throw std::runtime_error("constraint dictionary key differs from identifier");
        for(const auto& coefficient : item.second.coefficients)
        {
            if(model.variables.find(coefficient.first) == model.variables.end())
                throw std::runtime_error("constraint " + item.second.id +
                                         " references missing variable " +
                                         coefficient.first);
            if(coefficient.second == 0)
                throw std::runtime_error("zero coefficient is not canonical");
        }
    }
    for(const auto& coefficient : model.objective.coefficients)
    {
        if(model.variables.find(coefficient.first) == model.variables.end())
            throw std::runtime_error("objective references missing variable " +
                                     coefficient.first);
        if(coefficient.second == 0)
            throw std::runtime_error("zero objective coefficient is not canonical");
    }
}

std::string variable_domain_name(VariableDomain domain)
{
    switch(domain)
    {
        case VariableDomain::Binary: return "binary";
        case VariableDomain::GeneralInteger: return "general_integer";
        case VariableDomain::Continuous: return "continuous";
    }
    return "unknown";
}

std::string constraint_sense_name(ConstraintSense sense)
{
    switch(sense)
    {
        case ConstraintSense::Equal: return "=";
        case ConstraintSense::LessEqual: return "<=";
        case ConstraintSense::GreaterEqual: return ">=";
    }
    return "unknown";
}

namespace {

std::uint32_t rotate_right(std::uint32_t value, std::uint32_t amount)
{
    return (value >> amount) | (value << (32 - amount));
}

std::string sha256_impl(const std::string& input)
{
    static const std::array<std::uint32_t, 64> constants = {
        0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
        0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
        0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
        0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
        0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
        0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
        0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
        0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2
    };

    std::array<std::uint32_t, 8> hash = {
        0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,
        0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19
    };

    NativeMemoryTrace& memory_trace = NativeMemoryTrace::instance();
    memory_trace.record("before_sha256_streaming_blocks", std::nullopt,
                        std::nullopt, input.size());
    const auto process_block = [&hash](const unsigned char* bytes) {
        std::array<std::uint32_t, 64> words{};
        for(int i = 0; i < 16; ++i)
        {
            const std::size_t offset = static_cast<std::size_t>(i) * 4;
            words[i] = (static_cast<std::uint32_t>(bytes[offset]) << 24)
                     | (static_cast<std::uint32_t>(bytes[offset + 1]) << 16)
                     | (static_cast<std::uint32_t>(bytes[offset + 2]) << 8)
                     | static_cast<std::uint32_t>(bytes[offset + 3]);
        }
        for(int i = 16; i < 64; ++i)
        {
            std::uint32_t s0 = rotate_right(words[i - 15], 7)
                             ^ rotate_right(words[i - 15], 18)
                             ^ (words[i - 15] >> 3);
            std::uint32_t s1 = rotate_right(words[i - 2], 17)
                             ^ rotate_right(words[i - 2], 19)
                             ^ (words[i - 2] >> 10);
            words[i] = words[i - 16] + s0 + words[i - 7] + s1;
        }

        std::uint32_t a = hash[0];
        std::uint32_t b = hash[1];
        std::uint32_t c = hash[2];
        std::uint32_t d = hash[3];
        std::uint32_t e = hash[4];
        std::uint32_t f = hash[5];
        std::uint32_t g = hash[6];
        std::uint32_t h = hash[7];
        for(int i = 0; i < 64; ++i)
        {
            std::uint32_t s1 = rotate_right(e, 6) ^ rotate_right(e, 11) ^ rotate_right(e, 25);
            std::uint32_t choice = (e & f) ^ ((~e) & g);
            std::uint32_t temp1 = h + s1 + choice + constants[i] + words[i];
            std::uint32_t s0 = rotate_right(a, 2) ^ rotate_right(a, 13) ^ rotate_right(a, 22);
            std::uint32_t majority = (a & b) ^ (a & c) ^ (b & c);
            std::uint32_t temp2 = s0 + majority;
            h = g;
            g = f;
            f = e;
            e = d + temp1;
            d = c;
            c = b;
            b = a;
            a = temp1 + temp2;
        }
        hash[0] += a;
        hash[1] += b;
        hash[2] += c;
        hash[3] += d;
        hash[4] += e;
        hash[5] += f;
        hash[6] += g;
        hash[7] += h;
    };

    const auto* input_bytes =
        reinterpret_cast<const unsigned char*>(input.data());
    std::size_t offset = 0;
    while(input.size() - offset >= 64U)
    {
        process_block(input_bytes + offset);
        offset += 64U;
    }

    std::array<unsigned char, 64> final_block{};
    const std::size_t remaining = input.size() - offset;
    for(std::size_t index = 0; index < remaining; ++index)
        final_block[index] = input_bytes[offset + index];
    final_block[remaining] = 0x80;
    if(remaining >= 56U)
    {
        process_block(final_block.data());
        final_block.fill(0);
    }

    const std::uint64_t bit_length =
        static_cast<std::uint64_t>(input.size()) * 8U;
    for(std::size_t index = 0; index < 8U; ++index)
        final_block[56U + index] = static_cast<unsigned char>(
            (bit_length >> ((7U - index) * 8U)) & 0xffU);
    process_block(final_block.data());
    memory_trace.record("after_sha256_streaming_blocks", std::nullopt,
                        std::nullopt, input.size());

    std::ostringstream output;
    output << std::hex << std::setfill('0');
    for(std::uint32_t word : hash)
        output << std::setw(8) << word;
    return output.str();
}

std::string json_escape(const std::string& text)
{
    std::ostringstream output;
    for(unsigned char character : text)
    {
        switch(character)
        {
            case '"': output << "\\\""; break;
            case '\\': output << "\\\\"; break;
            case '\b': output << "\\b"; break;
            case '\f': output << "\\f"; break;
            case '\n': output << "\\n"; break;
            case '\r': output << "\\r"; break;
            case '\t': output << "\\t"; break;
            default:
                if(character < 0x20)
                    output << "\\u" << std::hex << std::setw(4)
                           << std::setfill('0') << static_cast<int>(character)
                           << std::dec;
                else
                    output << static_cast<char>(character);
        }
    }
    return output.str();
}

} // namespace

std::string sha256_hex(const std::string& input)
{
    return sha256_impl(input);
}

std::string canonical_model_json(const LinearModel& model)
{
    std::ostringstream result;
    result << "{\"formulation\":\"" << json_escape(model.formulation)
           << "\",\"instance_identity\":\"" << json_escape(model.instance_identity)
           << "\",\"source_sha256\":\"" << json_escape(model.source_sha256)
           << "\",\"specification_version\":\"" << json_escape(model.specification_version)
           << "\",\"variables\":[";
    bool first = true;
    for(const auto& item : model.variables)
    {
        if(!first)
            result << ",";
        first = false;
        const LinearVariable& variable = item.second;
        result << "{\"identifier\":\"" << json_escape(variable.id)
               << "\",\"family\":\"" << json_escape(variable.family)
               << "\",\"domain\":\"" << variable_domain_name(variable.domain)
               << "\",\"lower_bound\":" << variable.lower_bound
               << ",\"upper_bound\":"
               << (variable.upper_bound ? std::to_string(*variable.upper_bound) : "null")
               << "}";
    }
    result << "],\"constraints\":[";
    first = true;
    for(const auto& item : model.constraints)
    {
        if(!first)
            result << ",";
        first = false;
        const LinearConstraint& constraint = item.second;
        result << "{\"identifier\":\"" << json_escape(constraint.id)
               << "\",\"family\":\"" << json_escape(constraint.family)
               << "\",\"coefficients\":{";
        bool first_coefficient = true;
        for(const auto& coefficient : constraint.coefficients)
        {
            if(!first_coefficient)
                result << ",";
            first_coefficient = false;
            result << "\"" << json_escape(coefficient.first) << "\":"
                   << coefficient.second;
        }
        result << "},\"sense\":\"" << constraint_sense_name(constraint.sense)
               << "\",\"rhs\":" << constraint.rhs << "}";
    }
    result << "],\"objective\":{\"sense\":\""
           << (model.objective.sense == ObjectiveSense::Minimize ? "minimize" : "maximize")
           << "\",\"coefficients\":{";
    first = true;
    for(const auto& coefficient : model.objective.coefficients)
    {
        if(!first)
            result << ",";
        first = false;
        result << "\"" << json_escape(coefficient.first) << "\":" << coefficient.second;
    }
    result << "},\"constant\":" << model.objective.constant << "}}";
    return result.str();
}

std::string canonical_model_fingerprint(const LinearModel& model)
{
    NativeMemoryTrace& trace = NativeMemoryTrace::instance();
    trace.record("before_canonical_model_json");
    const std::string canonical_json = canonical_model_json(model);
    trace.record("after_canonical_model_json", std::nullopt, std::nullopt,
                 canonical_json.size());
    trace.record("before_canonical_model_fingerprint_hash", std::nullopt,
                 std::nullopt, canonical_json.size());
    const std::string fingerprint = sha256_hex(canonical_json);
    trace.record("after_canonical_model_fingerprint_hash", std::nullopt,
                 std::nullopt, canonical_json.size());
    return fingerprint;
}

} // namespace cgshop::solvers::scip
