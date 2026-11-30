#pragma once

#include <map>
#include <string>
#include <vector>

namespace cgshop::solvers::scip {

struct JsonValue {
    enum class Type { Null, Boolean, Number, String, Array, Object };

    Type type = Type::Null;
    bool boolean = false;
    std::string number;
    std::string string;
    std::vector<JsonValue> array;
    std::map<std::string, JsonValue> object;

    const JsonValue& at(const std::string& key) const;
    const JsonValue& index(std::size_t position) const;
};

JsonValue parse_json(const std::string& text);
JsonValue parse_json_allow_duplicate_keys(const std::string& text);
JsonValue parse_json_file(const std::string& path);
std::string json_escape_string(const std::string& value);

} // namespace cgshop::solvers::scip
