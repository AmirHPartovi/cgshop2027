#include "solvers/scip/OfficialSolutionSerializer.h"
#include "solvers/scip/Json.h"

#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <chrono>

using cgshop::solvers::scip::DecodedResult;
using cgshop::solvers::scip::DecodedTour;
using cgshop::solvers::scip::P1bInstance;
using cgshop::solvers::scip::P1bPoint;
using cgshop::solvers::scip::build_p1b_graph;
using cgshop::solvers::scip::parse_json;
using cgshop::solvers::scip::parse_json_file;
using cgshop::solvers::scip::serialize_official_solution;
using cgshop::solvers::scip::write_official_solution_atomic;

namespace {

bool require(bool condition, const std::string& message)
{
    if(!condition)
        std::cerr << "FAIL: " << message << "\n";
    return condition;
}

bool rejected(const P1bInstance& instance,
              const cgshop::solvers::scip::P1bGraph& graph,
              const DecodedResult& result)
{
    try
    {
        serialize_official_solution(instance, graph, result);
    }
    catch(const std::exception&)
    {
        return true;
    }
    return false;
}

} // namespace

int main()
{
    P1bInstance instance;
    instance.instance_identity = "tiny\"uid";
    instance.source_sha256 = std::string(64, 'a');
    instance.target_cells = {P1bPoint{0, 0}, P1bPoint{1, 0},
                             P1bPoint{0, 1}, P1bPoint{1, 1}};
    instance.cutter_offsets = {P1bPoint{0, 0}};
    const auto graph = build_p1b_graph(instance);

    DecodedResult valid;
    valid.instance_identity = instance.instance_identity;
    valid.source_sha256 = instance.source_sha256;
    valid.tours = {DecodedTour{
        0,
        {P1bPoint{0, 0}, P1bPoint{1, 0}, P1bPoint{1, 1},
         P1bPoint{0, 1}, P1bPoint{0, 0}},
        4}};
    valid.objective = 4;

    const std::string json = serialize_official_solution(instance, graph, valid);
    const auto parsed = parse_json(json);
    if(!require(parsed.at("content_type").string == "CGSHOP2027_Solution",
                "official content type") ||
       !require(parsed.at("instance_uid").string == instance.instance_identity,
                "escaped instance UID") ||
       !require(parsed.at("tours").array.size() == 1U,
                "one official tour") ||
       !require(parsed.at("tours").array[0].at("x").array.size() == 4U,
                "explicit closing root omitted") ||
       !require(parsed.at("meta").type ==
                    cgshop::solvers::scip::JsonValue::Type::Object,
                "official metadata object"))
    {
        return 1;
    }

    DecodedResult invalid = valid;
    invalid.instance_identity = "wrong";
    if(!require(rejected(instance, graph, invalid), "identity mismatch rejected"))
        return 1;
    invalid = valid;
    invalid.tours[0].points.clear();
    if(!require(rejected(instance, graph, invalid), "empty tour rejected"))
        return 1;
    invalid = valid;
    invalid.tours[0].points[1] = P1bPoint{1, 1};
    if(!require(rejected(instance, graph, invalid), "diagonal transition rejected"))
        return 1;
    invalid = valid;
    invalid.tours[0].points.pop_back();
    if(!require(rejected(instance, graph, invalid), "open decoded tour rejected"))
        return 1;
    invalid = valid;
    invalid.tours[0].length = 5;
    if(!require(rejected(instance, graph, invalid), "incorrect route length rejected"))
        return 1;
    invalid = valid;
    invalid.tours[0].robot = 1;
    if(!require(rejected(instance, graph, invalid), "duplicate/out-of-order robot rejected"))
        return 1;
    invalid = valid;
    invalid.tours[0].points = {P1bPoint{0, 0}};
    invalid.tours[0].length = 0;
    invalid.objective = 0;
    if(!require(rejected(instance, graph, invalid), "uncovered target rejected"))
        return 1;

    const auto stamp = std::chrono::steady_clock::now().time_since_epoch().count();
    const std::filesystem::path temporary_root =
        std::filesystem::temp_directory_path() /
        ("cgshop2027-native-serializer-test-" + std::to_string(stamp));
    std::error_code error;
    if(!std::filesystem::create_directory(temporary_root, error) || error)
    {
        std::cerr << "FAIL: cannot create serializer test directory\n";
        return 1;
    }
    const auto output_path = temporary_root / "solution.json";
    {
        std::ofstream existing(output_path, std::ios::binary);
        existing << "sentinel";
    }
    bool overwrite_rejected = false;
    try
    {
        write_official_solution_atomic(instance, graph, valid,
                                       output_path.string());
    }
    catch(const std::exception&)
    {
        overwrite_rejected = true;
    }
    std::ifstream existing(output_path, std::ios::binary);
    const std::string existing_contents(
        (std::istreambuf_iterator<char>(existing)),
        std::istreambuf_iterator<char>());
    if(!require(overwrite_rejected, "existing output is not overwritten") ||
       !require(existing_contents == "sentinel",
                "existing output remains unchanged"))
    {
        std::filesystem::remove_all(temporary_root, error);
        return 1;
    }
    existing.close();
    std::filesystem::remove(output_path, error);
    error.clear();
    write_official_solution_atomic(instance, graph, valid, output_path.string());
    if(!require(std::filesystem::exists(output_path),
                "atomic output published") ||
       !require(parse_json_file(output_path.string()).at("tours").array.size() == 1U,
                "published output parses as JSON"))
    {
        std::filesystem::remove_all(temporary_root, error);
        return 1;
    }
    std::filesystem::remove_all(temporary_root, error);
    std::cout << "PASS\n";
    return 0;
}
