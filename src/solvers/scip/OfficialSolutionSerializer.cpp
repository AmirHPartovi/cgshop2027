#include "OfficialSolutionSerializer.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <limits>
#include <sstream>
#include <system_error>

namespace cgshop::solvers::scip {

namespace {

bool safe_add(std::int64_t left, std::int64_t right, std::int64_t& result)
{
    if((right > 0 && left > std::numeric_limits<std::int64_t>::max() - right) ||
       (right < 0 && left < std::numeric_limits<std::int64_t>::min() - right))
        return false;
    result = left + right;
    return true;
}

bool unit_move(const P1bPoint& from, const P1bPoint& to)
{
    if(from.x == to.x)
        return (from.y < std::numeric_limits<std::int64_t>::max() &&
                to.y == from.y + 1) ||
               (from.y > std::numeric_limits<std::int64_t>::min() &&
                to.y == from.y - 1);
    if(from.y == to.y)
        return (from.x < std::numeric_limits<std::int64_t>::max() &&
                to.x == from.x + 1) ||
               (from.x > std::numeric_limits<std::int64_t>::min() &&
                to.x == from.x - 1);
    return false;
}

std::filesystem::path make_temporary_directory(
    const std::filesystem::path& parent,
    const std::string& filename)
{
    static std::atomic<std::uint64_t> next_id{0};
    for(unsigned int attempt = 0; attempt < 64U; ++attempt)
    {
        const auto timestamp =
            std::chrono::steady_clock::now().time_since_epoch().count();
        const std::uint64_t id = next_id.fetch_add(1, std::memory_order_relaxed);
        const std::filesystem::path candidate =
            parent / ("." + filename + ".tmp." + std::to_string(timestamp) +
                      "." + std::to_string(id));
        std::error_code error;
        if(std::filesystem::create_directory(candidate, error))
            return candidate;
        if(error && error != std::errc::file_exists)
            throw std::runtime_error(
                "cannot create temporary solution directory " +
                candidate.string() + ": " + error.message());
    }
    throw std::runtime_error("cannot allocate a unique temporary solution directory");
}

} // namespace

void validate_decoded_result(const P1bInstance& instance,
                             const P1bGraph& graph,
                             const DecodedResult& result)
{
    if(result.instance_identity != instance.instance_identity)
        throw RootedFlowDecodeError(DecodeErrorCategory::Provenance,
                                    "decoded solution instance identity mismatch");
    if(result.source_sha256 != instance.source_sha256)
        throw RootedFlowDecodeError(DecodeErrorCategory::Provenance,
                                    "decoded solution source SHA-256 mismatch");
    if(result.tours.size() != static_cast<std::size_t>(instance.robots))
        throw RootedFlowDecodeError(DecodeErrorCategory::DecodedResult,
                                    "decoded solution must contain exactly one tour per robot");

    const std::set<P1bPoint> vertices(graph.vertices.begin(), graph.vertices.end());
    std::set<P1bPoint> swept;
    std::int64_t makespan = 0;
    for(std::size_t robot = 0; robot < result.tours.size(); ++robot)
    {
        const DecodedTour& tour = result.tours[robot];
        if(tour.robot != static_cast<int>(robot))
            throw RootedFlowDecodeError(
                DecodeErrorCategory::DecodedResult,
                "decoded tours must be ordered by robot index without duplicates");
        if(tour.points.empty())
            throw RootedFlowDecodeError(DecodeErrorCategory::DecodedResult,
                                        "decoded tour has no points");
        for(const P1bPoint& point : tour.points)
            if(vertices.find(point) == vertices.end())
                throw RootedFlowDecodeError(
                    DecodeErrorCategory::DecodedResult,
                    "decoded tour references a point outside the useful-center graph");
        if(tour.points.size() > 1U &&
           !(tour.points.front() == tour.points.back()))
            throw RootedFlowDecodeError(DecodeErrorCategory::DecodedResult,
                                        "decoded tour is not explicitly closed");

        if(tour.points.size() > 1U)
            for(std::size_t index = 1; index < tour.points.size(); ++index)
                if(!unit_move(tour.points[index - 1U], tour.points[index]))
                    throw RootedFlowDecodeError(
                        DecodeErrorCategory::DecodedResult,
                        "decoded tour contains a non-unit or non-orthogonal transition");
        const std::size_t route_length =
            tour.points.size() > 1U ? tour.points.size() - 1U : 0U;
        if(route_length >
           static_cast<std::size_t>(std::numeric_limits<std::int64_t>::max()) ||
           tour.length != static_cast<std::int64_t>(route_length))
            throw RootedFlowDecodeError(DecodeErrorCategory::DecodedResult,
                                        "decoded tour length does not match its points");
        makespan = std::max(makespan, tour.length);

        for(const P1bPoint& center : tour.points)
            for(const P1bPoint& offset : instance.cutter_offsets)
            {
                P1bPoint cell{};
                if(safe_add(center.x, offset.x, cell.x) &&
                   safe_add(center.y, offset.y, cell.y))
                    swept.insert(cell);
            }
    }
    if(result.objective != makespan)
        throw RootedFlowDecodeError(DecodeErrorCategory::DecodedResult,
                                    "decoded objective differs from the tour makespan");
    for(const P1bPoint& target : instance.target_cells)
        if(swept.find(target) == swept.end())
            throw RootedFlowDecodeError(
                DecodeErrorCategory::DecodedResult,
                "decoded tours do not cover every canonical target cell");
}

std::string serialize_official_solution(const P1bInstance& instance,
                                        const P1bGraph& graph,
                                        const DecodedResult& result)
{
    validate_decoded_result(instance, graph, result);
    std::ostringstream output;
    output << "{\"content_type\":\"CGSHOP2027_Solution\","
           << "\"instance_uid\":"
           << json_escape_string(instance.instance_identity)
           << ",\"tours\":[";
    for(std::size_t robot = 0; robot < result.tours.size(); ++robot)
    {
        if(robot != 0U)
            output << ",";
        const auto& points = result.tours[robot].points;
        const std::size_t official_count =
            points.size() > 1U ? points.size() - 1U : points.size();
        output << "{\"x\":[";
        for(std::size_t index = 0; index < official_count; ++index)
        {
            if(index != 0U)
                output << ",";
            output << points[index].x;
        }
        output << "],\"y\":[";
        for(std::size_t index = 0; index < official_count; ++index)
        {
            if(index != 0U)
                output << ",";
            output << points[index].y;
        }
        output << "]}";
    }
    output << "],\"meta\":{}}\n";
    return output.str();
}

void write_official_solution_atomic(const P1bInstance& instance,
                                    const P1bGraph& graph,
                                    const DecodedResult& result,
                                    const std::string& output_path)
{
    if(output_path.empty())
        throw std::invalid_argument("official solution output path must not be empty");
    const std::string contents =
        serialize_official_solution(instance, graph, result);
    const std::filesystem::path destination(output_path);
    const std::filesystem::path parent =
        destination.has_parent_path() ? destination.parent_path()
                                      : std::filesystem::path(".");
    std::error_code error;
    if(!std::filesystem::is_directory(parent, error) || error)
        throw std::runtime_error("official solution output directory is unavailable: " +
                                 parent.string());

    const std::filesystem::path temporary_directory =
        make_temporary_directory(parent, destination.filename().string());
    const std::filesystem::path temporary_file =
        temporary_directory / "solution.json";
    try
    {
        {
            std::ofstream output(temporary_file, std::ios::binary | std::ios::out);
            if(!output)
                throw std::runtime_error("cannot create temporary official solution file");
            output.write(contents.data(),
                         static_cast<std::streamsize>(contents.size()));
            output.flush();
            if(!output)
                throw std::runtime_error("failed while writing temporary official solution");
        }

        std::filesystem::create_hard_link(temporary_file, destination, error);
        if(error)
        {
            if(error == std::errc::file_exists)
                throw std::runtime_error(
                    "refusing to overwrite existing official solution: " +
                    destination.string());
            throw std::runtime_error(
                "cannot atomically publish official solution " +
                destination.string() + ": " + error.message());
        }

        std::filesystem::remove(temporary_file, error);
        if(error)
            throw std::runtime_error(
                "official solution was published but temporary file cleanup failed: " +
                temporary_file.string());
        std::filesystem::remove(temporary_directory, error);
        if(error)
            throw std::runtime_error(
                "official solution was published but temporary directory cleanup failed: " +
                temporary_directory.string());
    }
    catch(...)
    {
        std::error_code cleanup_error;
        std::filesystem::remove(temporary_file, cleanup_error);
        cleanup_error.clear();
        std::filesystem::remove(temporary_directory, cleanup_error);
        throw;
    }
}

} // namespace cgshop::solvers::scip
