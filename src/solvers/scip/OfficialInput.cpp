#include "OfficialInput.h"

#include "Json.h"
#include "LinearModel.h"
#include "NativeMemoryTrace.h"
#include "io/Json.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <limits>
#include <map>
#include <set>
#include <sstream>
#include <utility>

namespace cgshop::solvers::scip {

namespace {

using BigInt = mpz_class;

BigInt big_from_text(const std::string& value)
{
    BigInt result;
    if(result.set_str(value, 10) != 0)
        throw std::runtime_error("invalid internal integer conversion");
    return result;
}

BigInt big_from_int64(std::int64_t value)
{
    return big_from_text(std::to_string(value));
}

BigInt big_from_size(std::size_t value)
{
    return big_from_text(std::to_string(value));
}

std::string display_name(const std::string& source_name)
{
    if(source_name.empty() || source_name == "<memory>")
        return source_name.empty() ? "<input>" : source_name;
    std::string name = std::filesystem::path(source_name).filename().string();
    return name.empty() ? "<input>" : name;
}

std::string category_name(OfficialInputErrorCategory category)
{
    switch(category)
    {
        case OfficialInputErrorCategory::FileAccess: return "file-access";
        case OfficialInputErrorCategory::EmptyInput: return "empty-input";
        case OfficialInputErrorCategory::MalformedJson: return "malformed-json";
        case OfficialInputErrorCategory::Schema: return "schema";
        case OfficialInputErrorCategory::Numeric: return "numeric";
        case OfficialInputErrorCategory::Geometry: return "geometry";
        case OfficialInputErrorCategory::Canonicalization: return "canonicalization";
    }
    return "unknown";
}

[[noreturn]] void fail(OfficialInputErrorCategory category,
                       const std::string& source_name,
                       const std::string& message)
{
    throw OfficialInputError(category, source_name, message);
}

const JsonValue& required_member(const JsonValue& object,
                                 const std::string& key,
                                 const std::string& field,
                                 const std::string& source_name)
{
    if(object.type != JsonValue::Type::Object)
        fail(OfficialInputErrorCategory::Schema, source_name,
             field + " must be an object");
    const auto member = object.object.find(key);
    if(member == object.object.end())
        fail(OfficialInputErrorCategory::Schema, source_name,
             "missing required field " + field);
    return member->second;
}

BigInt parse_decimal_integer(const std::string& text,
                             const std::string& field,
                             const std::string& source_name)
{
    if(text.empty())
        fail(OfficialInputErrorCategory::Numeric, source_name,
             field + " must be coercible to an integer");
    std::size_t index = 0;
    if(text[index] == '+' || text[index] == '-')
        ++index;
    if(index == text.size())
        fail(OfficialInputErrorCategory::Numeric, source_name,
             field + " must be coercible to an integer");
    for(; index < text.size(); ++index)
    {
        if(text[index] < '0' || text[index] > '9')
            fail(OfficialInputErrorCategory::Numeric, source_name,
                 field + " must be coercible to an integer");
    }
    BigInt result;
    if(result.set_str(text, 10) != 0)
        fail(OfficialInputErrorCategory::Numeric, source_name,
             field + " must be coercible to an integer");
    return result;
}

BigInt parse_integral_float(const std::string& text,
                            const std::string& field,
                            const std::string& source_name)
{
    char* end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if(end != text.c_str() + text.size() || !std::isfinite(value) ||
       std::trunc(value) != value)
        fail(OfficialInputErrorCategory::Numeric, source_name,
             field + " must be a finite integer-valued number");
    BigInt result;
    mpz_set_d(result.get_mpz_t(), value);
    return result;
}

BigInt parse_python_integer(const JsonValue& value,
                            const std::string& field,
                            const std::string& source_name)
{
    if(value.type == JsonValue::Type::Boolean)
        return value.boolean ? BigInt(1) : BigInt(0);
    if(value.type == JsonValue::Type::Number)
    {
        if(value.number.find_first_of(".eE") == std::string::npos)
            return parse_decimal_integer(value.number, field, source_name);
        return parse_integral_float(value.number, field, source_name);
    }
    if(value.type == JsonValue::Type::String)
    {
        const std::string& text = value.string;
        std::size_t start = 0;
        while(start < text.size() &&
              std::isspace(static_cast<unsigned char>(text[start])))
            ++start;
        std::size_t end = text.size();
        while(end > start &&
              std::isspace(static_cast<unsigned char>(text[end - 1])))
            --end;
        const std::string trimmed = text.substr(start, end - start);
        std::string normalized;
        normalized.reserve(trimmed.size());
        bool decimal_point_seen = false;
        for(std::size_t index = 0; index < trimmed.size(); ++index)
        {
            if(trimmed[index] == '_')
            {
                if(decimal_point_seen || index == 0U ||
                   index + 1U == trimmed.size() ||
                   !std::isdigit(static_cast<unsigned char>(trimmed[index - 1U])) ||
                   !std::isdigit(static_cast<unsigned char>(trimmed[index + 1U])))
                    fail(OfficialInputErrorCategory::Numeric, source_name,
                         field + " must be coercible to an integer");
                continue;
            }
            if(trimmed[index] == '.')
                decimal_point_seen = true;
            normalized.push_back(trimmed[index]);
        }
        std::size_t index = 0;
        if(index < normalized.size() &&
           (normalized[index] == '+' || normalized[index] == '-'))
            ++index;
        const std::size_t integer_start = index;
        while(index < normalized.size() &&
              std::isdigit(static_cast<unsigned char>(normalized[index])))
            ++index;
        if(index == integer_start)
            fail(OfficialInputErrorCategory::Numeric, source_name,
                 field + " must be coercible to an integer");

        const bool has_decimal = index < normalized.size() &&
                                 normalized[index] == '.';
        if(has_decimal)
        {
            ++index;
            const std::size_t fraction_start = index;
            while(index < normalized.size() &&
                  std::isdigit(static_cast<unsigned char>(normalized[index])))
                ++index;
            if(index == fraction_start)
                fail(OfficialInputErrorCategory::Numeric, source_name,
                     field + " must be coercible to an integer");
        }
        if(index != normalized.size())
            fail(OfficialInputErrorCategory::Numeric, source_name,
                 field + " must be coercible to an integer");
        if(has_decimal)
            return parse_integral_float(normalized, field, source_name);
        return parse_decimal_integer(normalized, field, source_name);
    }
    fail(OfficialInputErrorCategory::Schema, source_name,
         field + " must be coercible to an integer");
}

std::string require_string(const JsonValue& value,
                           const std::string& field,
                           const std::string& source_name)
{
    if(value.type != JsonValue::Type::String)
        fail(OfficialInputErrorCategory::Schema, source_name,
             field + " must be a string");
    return value.string;
}

struct BigPointLess {
    bool operator()(const OfficialPoint& left,
                    const OfficialPoint& right) const
    {
        if(left.x != right.x)
            return left.x < right.x;
        return left.y < right.y;
    }
};

bool same_point(const OfficialPoint& left, const OfficialPoint& right)
{
    return left.x == right.x && left.y == right.y;
}

bool between(const BigInt& value, const BigInt& first, const BigInt& second)
{
    return value >= std::min(first, second) &&
           value <= std::max(first, second);
}

bool on_segment(const OfficialPoint& point,
                const OfficialPoint& first,
                const OfficialPoint& second)
{
    if(first.x == second.x)
        return point.x == first.x && between(point.y, first.y, second.y);
    return point.y == first.y && between(point.x, first.x, second.x);
}

bool segment_intersection(const OfficialPoint& first_a,
                          const OfficialPoint& first_b,
                          const OfficialPoint& second_a,
                          const OfficialPoint& second_b,
                          OfficialPoint* only_intersection)
{
    const bool first_vertical = first_a.x == first_b.x;
    const bool second_vertical = second_a.x == second_b.x;
    if(first_vertical && second_vertical)
    {
        if(first_a.x != second_a.x)
            return false;
        const BigInt low = std::max(std::min(first_a.y, first_b.y),
                                    std::min(second_a.y, second_b.y));
        const BigInt high = std::min(std::max(first_a.y, first_b.y),
                                     std::max(second_a.y, second_b.y));
        if(low > high)
            return false;
        if(only_intersection != nullptr && low == high)
            *only_intersection = OfficialPoint{first_a.x, low};
        return true;
    }
    if(!first_vertical && !second_vertical)
    {
        if(first_a.y != second_a.y)
            return false;
        const BigInt low = std::max(std::min(first_a.x, first_b.x),
                                    std::min(second_a.x, second_b.x));
        const BigInt high = std::min(std::max(first_a.x, first_b.x),
                                     std::max(second_a.x, second_b.x));
        if(low > high)
            return false;
        if(only_intersection != nullptr && low == high)
            *only_intersection = OfficialPoint{low, first_a.y};
        return true;
    }
    const OfficialPoint& vertical_a = first_vertical ? first_a : second_a;
    const OfficialPoint& vertical_b = first_vertical ? first_b : second_b;
    const OfficialPoint& horizontal_a = first_vertical ? second_a : first_a;
    const OfficialPoint& horizontal_b = first_vertical ? second_b : first_b;
    const OfficialPoint intersection{vertical_a.x, horizontal_a.y};
    if(!between(intersection.x, horizontal_a.x, horizontal_b.x) ||
       !between(intersection.y, vertical_a.y, vertical_b.y))
        return false;
    if(only_intersection != nullptr)
        *only_intersection = intersection;
    return true;
}

bool adjacent_edges(std::size_t first, std::size_t second, std::size_t count)
{
    return (first + 1U) % count == second ||
           (second + 1U) % count == first;
}

OfficialPoint shared_endpoint(const OfficialRing& ring,
                              std::size_t first,
                              std::size_t second)
{
    if((first + 1U) % ring.vertices.size() == second)
        return ring.vertices[second];
    return ring.vertices[first];
}

void validate_simple_ring(const OfficialRing& ring,
                          const std::string& field,
                          const std::string& source_name)
{
    const std::size_t count = ring.vertices.size();
    for(std::size_t first = 0; first < count; ++first)
    {
        const OfficialPoint& first_a = ring.vertices[first];
        const OfficialPoint& first_b = ring.vertices[(first + 1U) % count];
        for(std::size_t second = first + 1U; second < count; ++second)
        {
            const OfficialPoint& second_a = ring.vertices[second];
            const OfficialPoint& second_b = ring.vertices[(second + 1U) % count];
            OfficialPoint intersection;
            if(!segment_intersection(first_a, first_b, second_a, second_b,
                                     &intersection))
                continue;
            if(adjacent_edges(first, second, count) &&
               same_point(intersection, shared_endpoint(ring, first, second)))
            {
                const bool first_vertical = first_a.x == first_b.x;
                const bool second_vertical = second_a.x == second_b.x;
                if(first_vertical != second_vertical ||
                   (first_vertical
                        ? std::max(std::min(first_a.y, first_b.y),
                                   std::min(second_a.y, second_b.y)) ==
                              std::min(std::max(first_a.y, first_b.y),
                                       std::max(second_a.y, second_b.y))
                        : std::max(std::min(first_a.x, first_b.x),
                                   std::min(second_a.x, second_b.x)) ==
                              std::min(std::max(first_a.x, first_b.x),
                                       std::max(second_a.x, second_b.x))))
                    continue;
            }
            fail(OfficialInputErrorCategory::Geometry, source_name,
                 field + " is self-intersecting or self-touching");
        }
    }
}

bool is_counter_clockwise(const OfficialRing& ring)
{
    BigInt area = 0;
    OfficialPoint previous = ring.vertices.back();
    for(const OfficialPoint& point : ring.vertices)
    {
        area += (point.x - previous.x) * (point.y + previous.y);
        previous = point;
    }
    return area < 0;
}

enum class PointLocation { Outside, Boundary, Inside };

PointLocation locate_point(const OfficialPoint& point,
                           const OfficialRing& ring)
{
    bool inside = false;
    for(std::size_t index = 0; index < ring.vertices.size(); ++index)
    {
        const OfficialPoint& first = ring.vertices[index];
        const OfficialPoint& second =
            ring.vertices[(index + 1U) % ring.vertices.size()];
        if(on_segment(point, first, second))
            return PointLocation::Boundary;
        const BigInt low_y = std::min(first.y, second.y);
        const BigInt high_y = std::max(first.y, second.y);
        if(first.x == second.x && point.y >= low_y && point.y < high_y &&
           first.x > point.x)
            inside = !inside;
    }
    return inside ? PointLocation::Inside : PointLocation::Outside;
}

OfficialRing parse_ring(const JsonValue& value,
                        const std::string& field,
                        const std::string& source_name)
{
    const JsonValue& x_value =
        required_member(value, "x", field + ".x", source_name);
    const JsonValue& y_value =
        required_member(value, "y", field + ".y", source_name);
    if(x_value.type != JsonValue::Type::Array)
        fail(OfficialInputErrorCategory::Schema, source_name,
             field + ".x must be an array");
    if(y_value.type != JsonValue::Type::Array)
        fail(OfficialInputErrorCategory::Schema, source_name,
             field + ".y must be an array");
    if(x_value.array.size() != y_value.array.size())
        fail(OfficialInputErrorCategory::Geometry, source_name,
             field + ".x and " + field + ".y must have the same length");
    if(x_value.array.size() < 4U)
        fail(OfficialInputErrorCategory::Geometry, source_name,
             field + " must contain at least four points");

    OfficialRing ring;
    ring.vertices.reserve(x_value.array.size());
    std::set<OfficialPoint, BigPointLess> seen;
    for(std::size_t index = 0; index < x_value.array.size(); ++index)
    {
        OfficialPoint point{
            parse_python_integer(x_value.array[index],
                                 field + ".x[" + std::to_string(index) + "]",
                                 source_name),
            parse_python_integer(y_value.array[index],
                                 field + ".y[" + std::to_string(index) + "]",
                                 source_name)
        };
        if(!seen.insert(point).second)
            fail(OfficialInputErrorCategory::Geometry, source_name,
                 field + " contains a duplicate point at index " +
                     std::to_string(index));
        ring.vertices.push_back(std::move(point));
    }

    for(std::size_t index = 0; index < ring.vertices.size(); ++index)
    {
        const OfficialPoint& current = ring.vertices[index];
        const OfficialPoint& previous =
            ring.vertices[(index + ring.vertices.size() - 1U) %
                          ring.vertices.size()];
        if(current.x != previous.x && current.y != previous.y)
            fail(OfficialInputErrorCategory::Geometry, source_name,
                 field + " contains a non-orthogonal edge at index " +
                     std::to_string(index));
    }
    validate_simple_ring(ring, field, source_name);
    return ring;
}

OfficialPoint parse_center(const JsonValue& value,
                           const std::string& source_name)
{
    if(value.type != JsonValue::Type::Array || value.array.size() != 2U)
        fail(OfficialInputErrorCategory::Schema, source_name,
             "cutter_center must be an array of exactly two coordinates");
    return OfficialPoint{
        parse_python_integer(value.array[0], "cutter_center[0]", source_name),
        parse_python_integer(value.array[1], "cutter_center[1]", source_name)
    };
}

void validate_polygon(const OfficialRegion& region,
                      const std::string& source_name)
{
    if(!is_counter_clockwise(region.outer_boundary))
        fail(OfficialInputErrorCategory::Geometry, source_name,
             "region_to_cover.outer_boundary must be counter-clockwise");
    for(std::size_t hole = 0; hole < region.inner_boundaries.size(); ++hole)
    {
        const OfficialRing& ring = region.inner_boundaries[hole];
        const std::string field =
            "region_to_cover.inner_boundaries[" + std::to_string(hole) + "]";
        if(is_counter_clockwise(ring))
            fail(OfficialInputErrorCategory::Geometry, source_name,
                 field + " must be clockwise");
        for(std::size_t edge = 0; edge < ring.vertices.size(); ++edge)
        {
            for(std::size_t outer_edge = 0;
                outer_edge < region.outer_boundary.vertices.size();
                ++outer_edge)
            {
                if(segment_intersection(
                       ring.vertices[edge],
                       ring.vertices[(edge + 1U) % ring.vertices.size()],
                       region.outer_boundary.vertices[outer_edge],
                       region.outer_boundary.vertices[
                           (outer_edge + 1U) %
                           region.outer_boundary.vertices.size()],
                       nullptr))
                    fail(OfficialInputErrorCategory::Geometry, source_name,
                         field + " intersects or touches the outer boundary");
            }
        }
        if(locate_point(ring.vertices.front(), region.outer_boundary) !=
           PointLocation::Inside)
            fail(OfficialInputErrorCategory::Geometry, source_name,
                 field + " must lie inside the outer boundary");
        for(std::size_t prior = 0; prior < hole; ++prior)
        {
            const OfficialRing& other = region.inner_boundaries[prior];
            for(std::size_t edge = 0; edge < ring.vertices.size(); ++edge)
            {
                for(std::size_t other_edge = 0;
                    other_edge < other.vertices.size();
                    ++other_edge)
                {
                    if(segment_intersection(
                           ring.vertices[edge],
                           ring.vertices[(edge + 1U) % ring.vertices.size()],
                           other.vertices[other_edge],
                           other.vertices[(other_edge + 1U) % other.vertices.size()],
                           nullptr))
                        fail(OfficialInputErrorCategory::Geometry, source_name,
                             field + " intersects or touches another hole");
                }
            }
            if(locate_point(ring.vertices.front(), other) == PointLocation::Inside ||
               locate_point(other.vertices.front(), ring) == PointLocation::Inside)
                fail(OfficialInputErrorCategory::Geometry, source_name,
                     field + " must not overlap or contain another hole");
        }
    }
}

using BigPointSet = std::set<OfficialPoint, BigPointLess>;

BigPointSet rasterize(const std::vector<const OfficialRing*>& rings,
                      const std::string& field,
                      const std::string& source_name)
{
    if(rings.empty())
        fail(OfficialInputErrorCategory::Canonicalization, source_name,
             field + " has no boundary rings");
    BigInt min_y = rings.front()->vertices.front().y;
    BigInt max_y = min_y;
    std::map<BigInt, std::vector<std::pair<BigInt, int>>> row_events;
    for(const OfficialRing* ring : rings)
    {
        for(std::size_t index = 0; index < ring->vertices.size(); ++index)
        {
            const OfficialPoint& first = ring->vertices[index];
            const OfficialPoint& second =
                ring->vertices[(index + 1U) % ring->vertices.size()];
            min_y = std::min(min_y, first.y);
            max_y = std::max(max_y, first.y);
            if(first.x == second.x && first.y != second.y)
            {
                const BigInt low = std::min(first.y, second.y);
                const BigInt high = std::max(first.y, second.y);
                row_events[low].emplace_back(first.x, 1);
                row_events[high].emplace_back(first.x, -1);
            }
        }
    }

    BigPointSet cells;
    std::map<BigInt, std::int64_t> active_crossings;
    const BigInt native_min = big_from_int64(
        std::numeric_limits<std::int64_t>::min());
    const BigInt native_max = big_from_int64(
        std::numeric_limits<std::int64_t>::max());
    auto event = row_events.begin();
    for(BigInt y = min_y; y < max_y; ++y)
    {
        while(event != row_events.end() && event->first <= y)
        {
            for(const auto& update : event->second)
            {
                std::int64_t& count = active_crossings[update.first];
                count += update.second;
                if(count == 0)
                    active_crossings.erase(update.first);
            }
            ++event;
        }

        bool inside = false;
        BigInt run_start = 0;
        for(const auto& crossing : active_crossings)
        {
            if((crossing.second % 2) == 0)
                continue;
            if(!inside)
            {
                run_start = crossing.first;
                inside = true;
            }
            else
            {
                for(BigInt x = run_start; x < crossing.first; ++x)
                {
                    if(x < native_min || x > native_max ||
                       y < native_min || y > native_max)
                        fail(OfficialInputErrorCategory::Canonicalization,
                             source_name,
                             field + " raster cell is outside the native signed 64-bit graph domain");
                    cells.insert(OfficialPoint{x, y});
                }
                inside = false;
            }
        }
        if(inside)
            fail(OfficialInputErrorCategory::Geometry, source_name,
                 field + " has an odd scanline crossing count");
    }
    return cells;
}

std::int64_t to_int64(const BigInt& value,
                      const std::string& field,
                      const std::string& source_name)
{
    if(value < big_from_int64(std::numeric_limits<std::int64_t>::min()) ||
       value > big_from_int64(std::numeric_limits<std::int64_t>::max()))
        fail(OfficialInputErrorCategory::Canonicalization, source_name,
             field + " is outside the native signed 64-bit graph domain");
    return std::stoll(value.get_str());
}

int to_int(const BigInt& value,
           const std::string& field,
           const std::string& source_name)
{
    if(value < big_from_text(std::to_string(std::numeric_limits<int>::min())) ||
       value > big_from_text(std::to_string(std::numeric_limits<int>::max())))
        fail(OfficialInputErrorCategory::Canonicalization, source_name,
             field + " is outside the native P1B robot-count domain");
    return static_cast<int>(std::stoll(value.get_str()));
}

void validate_native_graph_domain(const P1bInstance& instance,
                                  const std::string& source_name)
{
    const auto target_x = std::minmax_element(
        instance.target_cells.begin(), instance.target_cells.end(),
        [](const P1bPoint& left, const P1bPoint& right) {
            return left.x < right.x;
        });
    const auto target_y = std::minmax_element(
        instance.target_cells.begin(), instance.target_cells.end(),
        [](const P1bPoint& left, const P1bPoint& right) {
            return left.y < right.y;
        });
    const auto cutter_x = std::minmax_element(
        instance.cutter_offsets.begin(), instance.cutter_offsets.end(),
        [](const P1bPoint& left, const P1bPoint& right) {
            return left.x < right.x;
        });
    const auto cutter_y = std::minmax_element(
        instance.cutter_offsets.begin(), instance.cutter_offsets.end(),
        [](const P1bPoint& left, const P1bPoint& right) {
            return left.y < right.y;
        });

    const BigInt qx0 = big_from_int64(target_x.first->x) -
                       big_from_int64(cutter_x.second->x);
    const BigInt qx1 = big_from_int64(target_x.second->x) -
                       big_from_int64(cutter_x.first->x);
    const BigInt qy0 = big_from_int64(target_y.first->y) -
                       big_from_int64(cutter_y.second->y);
    const BigInt qy1 = big_from_int64(target_y.second->y) -
                       big_from_int64(cutter_y.first->y);
    const BigInt min = big_from_int64(std::numeric_limits<std::int64_t>::min());
    const BigInt max = big_from_int64(std::numeric_limits<std::int64_t>::max());
    if(qx0 <= min || qx1 >= max || qy0 <= min || qy1 >= max)
        fail(OfficialInputErrorCategory::Canonicalization, source_name,
             "derived center-domain bounds cannot be traversed safely by the native P1B graph builder");

    const BigInt width = qx1 - qx0 + 1;
    const BigInt height = qy1 - qy0 + 1;
    const BigInt vertices = width * height;
    const BigInt diameter = width + height - 2;
    const BigInt upper_bound = big_from_size(instance.target_cells.size()) *
                               diameter;
    const BigInt max_size =
        big_from_text(std::to_string(std::numeric_limits<std::size_t>::max()));
    const BigInt max_int64 =
        big_from_int64(std::numeric_limits<std::int64_t>::max());
    if(width <= 0 || height <= 0 ||
       vertices > max_size || vertices > max_int64 ||
       diameter > max_int64 || upper_bound > max_int64)
        fail(OfficialInputErrorCategory::Canonicalization, source_name,
             "derived center-domain dimensions exceed the native P1B graph representation");
}

std::string ring_json(const OfficialRing& ring)
{
    std::ostringstream result;
    result << "{\"x\":[";
    for(std::size_t i = 0; i < ring.vertices.size(); ++i)
    {
        if(i != 0U)
            result << ",";
        result << ring.vertices[i].x.get_str();
    }
    result << "],\"y\":[";
    for(std::size_t i = 0; i < ring.vertices.size(); ++i)
    {
        if(i != 0U)
            result << ",";
        result << ring.vertices[i].y.get_str();
    }
    result << "]}";
    return result.str();
}

std::string point_set_json(const std::set<P1bPoint>& points,
                           bool row_major)
{
    std::vector<P1bPoint> ordered(points.begin(), points.end());
    if(row_major)
    {
        std::sort(ordered.begin(), ordered.end(),
                  [](const P1bPoint& left, const P1bPoint& right) {
                      if(left.y != right.y)
                          return left.y < right.y;
                      return left.x < right.x;
                  });
    }
    std::ostringstream result;
    result << "[";
    for(std::size_t i = 0; i < ordered.size(); ++i)
    {
        if(i != 0U)
            result << ",";
        result << "[" << ordered[i].x << "," << ordered[i].y << "]";
    }
    result << "]";
    return result.str();
}

} // namespace

OfficialInputError::OfficialInputError(
    OfficialInputErrorCategory category,
    const std::string& source_name,
    const std::string& message)
    : std::runtime_error("official input " + display_name(source_name) + " [" +
                         category_name(category) + "]: " + message),
      category_(category)
{
}

OfficialInput parse_official_input(const std::string& original_bytes,
                                   const std::string& source_name)
{
    if(original_bytes.empty())
        fail(OfficialInputErrorCategory::EmptyInput, source_name,
             "input file is empty");

    JsonValue root;
    try
    {
        root = parse_json_allow_duplicate_keys(original_bytes);
    }
    catch(const std::runtime_error& error)
    {
        fail(OfficialInputErrorCategory::MalformedJson, source_name,
             error.what());
    }
    if(root.type != JsonValue::Type::Object)
        fail(OfficialInputErrorCategory::Schema, source_name,
             "JSON root must be an object");

    OfficialInput input;
    input.content_type = "CGSHOP2027_Instance";
    const auto content_type = root.object.find("content_type");
    if(content_type != root.object.end())
    {
        input.content_type =
            require_string(content_type->second, "content_type", source_name);
        if(input.content_type != "CGSHOP2027_Instance")
            fail(OfficialInputErrorCategory::Schema, source_name,
                 "unsupported content_type");
    }

    input.instance_uid = require_string(
        required_member(root, "instance_uid", "instance_uid", source_name),
        "instance_uid", source_name);
    const JsonValue& region =
        required_member(root, "region_to_cover", "region_to_cover", source_name);
    const JsonValue& outer = required_member(
        region, "outer_boundary", "region_to_cover.outer_boundary", source_name);
    input.region_to_cover.outer_boundary =
        parse_ring(outer, "region_to_cover.outer_boundary", source_name);
    const JsonValue& holes = required_member(
        region, "inner_boundaries", "region_to_cover.inner_boundaries",
        source_name);
    if(holes.type != JsonValue::Type::Array)
        fail(OfficialInputErrorCategory::Schema, source_name,
             "region_to_cover.inner_boundaries must be an array");
    input.region_to_cover.inner_boundaries.reserve(holes.array.size());
    for(std::size_t index = 0; index < holes.array.size(); ++index)
    {
        input.region_to_cover.inner_boundaries.push_back(parse_ring(
            holes.array[index],
            "region_to_cover.inner_boundaries[" + std::to_string(index) + "]",
            source_name));
    }
    validate_polygon(input.region_to_cover, source_name);

    input.cutter = parse_ring(
        required_member(root, "cutter", "cutter", source_name),
        "cutter", source_name);
    if(!is_counter_clockwise(input.cutter))
        fail(OfficialInputErrorCategory::Geometry, source_name,
             "cutter must be counter-clockwise");
    input.cutter_center = parse_center(
        required_member(root, "cutter_center", "cutter_center", source_name),
        source_name);
    const PointLocation center_location =
        locate_point(input.cutter_center, input.cutter);
    if(center_location == PointLocation::Outside)
        fail(OfficialInputErrorCategory::Geometry, source_name,
             "cutter_center must be within or on the cutter");

    input.number_of_cutters = parse_python_integer(
        required_member(root, "number_of_cutters", "number_of_cutters",
                        source_name),
        "number_of_cutters", source_name);
    if(input.number_of_cutters <= 0)
        fail(OfficialInputErrorCategory::Schema, source_name,
             "number_of_cutters must be a positive integer");

    input.source_name = source_name;
    input.original_bytes = original_bytes;
    input.raw_input_sha256 = sha256_hex(original_bytes);

    std::vector<const OfficialRing*> region_rings;
    region_rings.reserve(input.region_to_cover.inner_boundaries.size() + 1U);
    region_rings.push_back(&input.region_to_cover.outer_boundary);
    for(const OfficialRing& hole : input.region_to_cover.inner_boundaries)
        region_rings.push_back(&hole);
    const BigPointSet target_cells =
        rasterize(region_rings, "region_to_cover", source_name);
    const BigPointSet cutter_cells =
        rasterize({&input.cutter}, "cutter", source_name);
    if(target_cells.empty())
        fail(OfficialInputErrorCategory::Canonicalization, source_name,
             "region_to_cover rasterizes to no target cells");
    if(cutter_cells.empty())
        fail(OfficialInputErrorCategory::Canonicalization, source_name,
             "cutter rasterizes to no cells");

    input.p1b_instance.instance_identity = input.instance_uid;
    input.p1b_instance.source_sha256 = input.raw_input_sha256;
    input.p1b_instance.allow_empty_instance_identity = true;
    input.p1b_instance.robots =
        to_int(input.number_of_cutters, "number_of_cutters", source_name);
    for(const OfficialPoint& point : target_cells)
        input.p1b_instance.target_cells.insert(P1bPoint{
            to_int64(point.x, "region_to_cover raster x coordinate", source_name),
            to_int64(point.y, "region_to_cover raster y coordinate", source_name)
        });
    for(const OfficialPoint& point : cutter_cells)
    {
        const BigInt x = point.x - input.cutter_center.x;
        const BigInt y = point.y - input.cutter_center.y;
        input.p1b_instance.cutter_offsets.insert(P1bPoint{
            to_int64(x, "center-relative cutter x coordinate", source_name),
            to_int64(y, "center-relative cutter y coordinate", source_name)
        });
    }
    validate_native_graph_domain(input.p1b_instance, source_name);
    NativeMemoryTrace::instance().record(
        "after_native_official_input_parsing");
    return input;
}

OfficialInput read_official_input(const std::string& path)
{
    std::ifstream input(path, std::ios::binary);
    if(!input)
        fail(OfficialInputErrorCategory::FileAccess, path,
             "could not open input file");
    std::ostringstream buffer;
    buffer << input.rdbuf();
    if(input.bad())
        fail(OfficialInputErrorCategory::FileAccess, path,
             "could not read input file");
    return parse_official_input(buffer.str(), path);
}

std::string OfficialInput::canonical_snapshot() const
{
    std::ostringstream result;
    result << "{\"content_type\":"
           << cgshop2027::json::escapeString(content_type)
           << ",\"instance_uid\":"
           << cgshop2027::json::escapeString(instance_uid)
           << ",\"region_to_cover\":{\"outer_boundary\":"
           << ring_json(region_to_cover.outer_boundary)
           << ",\"inner_boundaries\":[";
    for(std::size_t i = 0; i < region_to_cover.inner_boundaries.size(); ++i)
    {
        if(i != 0U)
            result << ",";
        result << ring_json(region_to_cover.inner_boundaries[i]);
    }
    result << "]},\"cutter\":" << ring_json(cutter)
           << ",\"cutter_center\":[" << cutter_center.x.get_str() << ","
           << cutter_center.y.get_str() << "]"
           << ",\"number_of_cutters\":" << number_of_cutters.get_str()
           << ",\"raw_input_sha256\":"
           << cgshop2027::json::escapeString(raw_input_sha256)
           << ",\"target_cells\":"
           << point_set_json(p1b_instance.target_cells, true)
           << ",\"cutter_offsets\":"
           << point_set_json(p1b_instance.cutter_offsets, true) << "}";
    return result.str();
}

} // namespace cgshop::solvers::scip
