#include "RootedFlowBuilder.h"

#include <algorithm>
#include <map>
#include <set>
#include <stdexcept>

namespace cgshop::solvers::scip {

std::string P1bVariableIds::visited(int robot, const P1bPoint& vertex)
{
    return "y_" + std::to_string(robot) + "_" + std::to_string(vertex.x) + "_" +
           std::to_string(vertex.y);
}

std::string P1bVariableIds::root(int robot, const P1bPoint& vertex)
{
    return "r_" + std::to_string(robot) + "_" + std::to_string(vertex.x) + "_" +
           std::to_string(vertex.y);
}

std::string P1bVariableIds::active_arc(int robot, const P1bMovementArc& arc)
{
    return "w_" + std::to_string(robot) + "_" +
           std::to_string(arc.tail.x) + "_" + std::to_string(arc.tail.y) +
           "__" + std::to_string(arc.head.x) + "_" + std::to_string(arc.head.y);
}

std::string P1bVariableIds::multiplicity(int robot, const P1bMovementArc& arc)
{
    return "x_" + std::to_string(robot) + "_" +
           std::to_string(arc.tail.x) + "_" + std::to_string(arc.tail.y) +
           "__" + std::to_string(arc.head.x) + "_" + std::to_string(arc.head.y);
}

std::string P1bVariableIds::flow(int robot, const P1bMovementArc& arc)
{
    return "f_" + std::to_string(robot) + "_" +
           std::to_string(arc.tail.x) + "_" + std::to_string(arc.tail.y) +
           "__" + std::to_string(arc.head.x) + "_" + std::to_string(arc.head.y);
}

std::string P1bVariableIds::supply(int robot, const P1bPoint& vertex)
{
    return "s_" + std::to_string(robot) + "_" +
           std::to_string(vertex.x) + "_" + std::to_string(vertex.y);
}

std::string P1bVariableIds::total_supply(int robot)
{
    return "S_" + std::to_string(robot);
}

std::string P1bVariableIds::makespan()
{
    return "L";
}

namespace {

std::string vid_y(int robot, const P1bPoint& vertex)
{
    return P1bVariableIds::visited(robot, vertex);
}

std::string vid_r(int robot, const P1bPoint& vertex)
{
    return P1bVariableIds::root(robot, vertex);
}

std::string vid_w(int robot, const P1bMovementArc& arc)
{
    return P1bVariableIds::active_arc(robot, arc);
}

std::string vid_x(int robot, const P1bMovementArc& arc)
{
    return P1bVariableIds::multiplicity(robot, arc);
}

std::string vid_f(int robot, const P1bMovementArc& arc)
{
    return P1bVariableIds::flow(robot, arc);
}

std::string vid_s(int robot, const P1bPoint& vertex)
{
    return P1bVariableIds::supply(robot, vertex);
}

std::string vid_S(int robot)
{
    return P1bVariableIds::total_supply(robot);
}

std::string vid_L()
{
    return P1bVariableIds::makespan();
}

std::size_t vertex_index(const std::vector<P1bPoint>& vertices, const P1bPoint& point)
{
    auto found = std::find(vertices.begin(), vertices.end(), point);
    if(found == vertices.end())
        throw std::runtime_error("graph vertex not found");
    return static_cast<std::size_t>(found - vertices.begin());
}

std::map<std::string, std::int64_t> aggregate(
    std::vector<std::pair<std::string, std::int64_t>> entries)
{
    std::map<std::string, std::int64_t> result;
    for(const auto& entry : entries)
    {
        if(entry.first.empty())
            throw std::runtime_error("variable ID must not be empty");
        result[entry.first] += entry.second;
    }
    for(auto item = result.begin(); item != result.end();)
    {
        if(item->second == 0)
            item = result.erase(item);
        else
            ++item;
    }
    return result;
}

void add_constraint(
    LinearModel& model,
    const std::string& id,
    const std::string& family,
    std::vector<std::pair<std::string, std::int64_t>> entries,
    ConstraintSense sense,
    std::int64_t rhs)
{
    if(!model.constraints.emplace(
           id,
           LinearConstraint{id, family, aggregate(std::move(entries)), sense, rhs})
           .second)
        throw std::runtime_error("duplicate constraint identifier: " + id);
}

} // namespace

P1bGraph build_p1b_graph(const P1bInstance& instance)
{
    if(instance.instance_identity.empty() &&
       !instance.allow_empty_instance_identity)
        throw std::invalid_argument("instance identity must not be empty");
    if(instance.source_sha256.size() != 64)
        throw std::invalid_argument("source SHA-256 must contain 64 characters");
    for(char character : instance.source_sha256)
    {
        if(!((character >= '0' && character <= '9') ||
             (character >= 'a' && character <= 'f') ||
             (character >= 'A' && character <= 'F')))
            throw std::invalid_argument("source SHA-256 contains a non-hex character");
    }
    if(instance.robots < 1)
        throw std::invalid_argument("robots must be positive");
    if(instance.target_cells.empty())
        throw std::invalid_argument("target cells must not be empty");
    if(instance.cutter_offsets.empty())
        throw std::invalid_argument("cutter offsets must not be empty");

    std::int64_t rx0 = instance.target_cells.begin()->x;
    std::int64_t rx1 = instance.target_cells.begin()->x;
    std::int64_t ry0 = instance.target_cells.begin()->y;
    std::int64_t ry1 = instance.target_cells.begin()->y;
    for(const P1bPoint& point : instance.target_cells)
    {
        rx0 = std::min(rx0, point.x);
        rx1 = std::max(rx1, point.x);
        ry0 = std::min(ry0, point.y);
        ry1 = std::max(ry1, point.y);
    }

    std::int64_t cx0 = instance.cutter_offsets.begin()->x;
    std::int64_t cx1 = instance.cutter_offsets.begin()->x;
    std::int64_t cy0 = instance.cutter_offsets.begin()->y;
    std::int64_t cy1 = instance.cutter_offsets.begin()->y;
    for(const P1bPoint& point : instance.cutter_offsets)
    {
        cx0 = std::min(cx0, point.x);
        cx1 = std::max(cx1, point.x);
        cy0 = std::min(cy0, point.y);
        cy1 = std::max(cy1, point.y);
    }

    std::int64_t qx0 = rx0 - cx1;
    std::int64_t qx1 = rx1 - cx0;
    std::int64_t qy0 = ry0 - cy1;
    std::int64_t qy1 = ry1 - cy0;

    P1bGraph graph;
    for(std::int64_t y = qy0; y <= qy1; ++y)
        for(std::int64_t x = qx0; x <= qx1; ++x)
            graph.vertices.push_back(P1bPoint{x, y});

    std::set<P1bPoint> vertex_set(graph.vertices.begin(), graph.vertices.end());
    const P1bPoint directions[] = {
        P1bPoint{1, 0}, P1bPoint{-1, 0}, P1bPoint{0, 1}, P1bPoint{0, -1}
    };
    for(const P1bPoint& tail : graph.vertices)
    {
        for(const P1bPoint& direction : directions)
        {
            P1bPoint head{tail.x + direction.x, tail.y + direction.y};
            if(vertex_set.find(head) != vertex_set.end())
                graph.arcs.push_back(P1bMovementArc{tail, head});
        }
    }

    std::vector<P1bPoint> sorted_targets(instance.target_cells.begin(),
                                         instance.target_cells.end());
    std::sort(sorted_targets.begin(), sorted_targets.end(),
              [](const P1bPoint& left, const P1bPoint& right) {
                  if(left.x != right.x)
                      return left.x < right.x;
                  return left.y < right.y;
              });
    std::vector<P1bPoint> sorted_cutters(instance.cutter_offsets.begin(),
                                         instance.cutter_offsets.end());
    std::sort(sorted_cutters.begin(), sorted_cutters.end());

    graph.coverage.reserve(sorted_targets.size());
    for(const P1bPoint& target : sorted_targets)
    {
        std::set<P1bPoint> incidents;
        for(const P1bPoint& cutter : sorted_cutters)
            incidents.insert(P1bPoint{
                target.x - cutter.x,
                target.y - cutter.y
            });
        std::vector<P1bPoint> sorted_incidents(incidents.begin(), incidents.end());
        std::sort(sorted_incidents.begin(), sorted_incidents.end(),
                  [](const P1bPoint& left, const P1bPoint& right) {
                      if(left.y != right.y)
                          return left.y < right.y;
                      return left.x < right.x;
                  });
        if(sorted_incidents.empty())
            throw std::runtime_error("target cell has no candidate coverage center");
        graph.coverage.push_back(std::move(sorted_incidents));
    }

    graph.outgoing.resize(graph.vertices.size());
    graph.incoming.resize(graph.vertices.size());
    for(const P1bMovementArc& arc : graph.arcs)
    {
        graph.outgoing[vertex_index(graph.vertices, arc.tail)].push_back(arc);
        graph.incoming[vertex_index(graph.vertices, arc.head)].push_back(arc);
    }

    std::int64_t nx = qx1 - qx0 + 1;
    std::int64_t ny = qy1 - qy0 + 1;
    graph.diameter = (nx - 1) + (ny - 1);
    graph.upper_bound = static_cast<std::int64_t>(instance.target_cells.size()) *
                        graph.diameter;
    return graph;
}

LinearModel build_general_integer_p1b(const P1bInstance& instance)
{
    P1bGraph graph = build_p1b_graph(instance);
    return build_general_integer_p1b(instance, graph);
}

LinearModel build_general_integer_p1b(const P1bInstance& instance,
                                       const P1bGraph& graph)
{
    std::int64_t N = static_cast<std::int64_t>(graph.vertices.size());
    std::int64_t U = graph.upper_bound;
    int k = instance.robots;

    LinearModel model;
    model.formulation = "general_integer";
    model.instance_identity = instance.instance_identity;
    model.source_sha256 = instance.source_sha256;
    model.specification_version = "A5-03-P1B-v1";
    model.allow_empty_instance_identity =
        instance.allow_empty_instance_identity;

    for(int i = 0; i < k; ++i)
    {
        for(const P1bPoint& vertex : graph.vertices)
        {
            std::string y = vid_y(i, vertex);
            std::string r = vid_r(i, vertex);
            std::string s = vid_s(i, vertex);
            model.variables.emplace(y, LinearVariable{y, "y", VariableDomain::Binary, 0, 1});
            model.variables.emplace(r, LinearVariable{r, "r", VariableDomain::Binary, 0, 1});
            model.variables.emplace(s, LinearVariable{s, "s", VariableDomain::Continuous, 0, N});
        }
        std::string S = vid_S(i);
        model.variables.emplace(S, LinearVariable{S, "S", VariableDomain::Continuous, 1, N});
        for(const P1bMovementArc& arc : graph.arcs)
        {
            std::string w = vid_w(i, arc);
            std::string x = vid_x(i, arc);
            std::string f = vid_f(i, arc);
            model.variables.emplace(w, LinearVariable{w, "w", VariableDomain::Binary, 0, 1});
            model.variables.emplace(x, LinearVariable{x, "x", VariableDomain::GeneralInteger, 0, U});
            model.variables.emplace(f, LinearVariable{f, "f", VariableDomain::Continuous, 0, N - 1});
        }
    }
    std::string L = vid_L();
    model.variables.emplace(L, LinearVariable{L, "L", VariableDomain::Continuous, 0, U});

    std::vector<P1bPoint> sorted_targets(instance.target_cells.begin(),
                                         instance.target_cells.end());
    std::sort(sorted_targets.begin(), sorted_targets.end(),
              [](const P1bPoint& left, const P1bPoint& right) {
                  if(left.x != right.x)
                      return left.x < right.x;
                  return left.y < right.y;
              });
    for(std::size_t target_index = 0; target_index < sorted_targets.size(); ++target_index)
    {
        std::vector<std::pair<std::string, std::int64_t>> terms;
        for(int i = 0; i < k; ++i)
            for(const P1bPoint& vertex : graph.coverage[target_index])
                terms.emplace_back(vid_y(i, vertex), 1);
        add_constraint(model,
                       "coverage_" + std::to_string(target_index),
                       "coverage",
                       std::move(terms),
                       ConstraintSense::GreaterEqual,
                       1);
    }

    for(int i = 0; i < k; ++i)
    {
        {
            std::vector<std::pair<std::string, std::int64_t>> terms;
            for(const P1bPoint& vertex : graph.vertices)
                terms.emplace_back(vid_r(i, vertex), 1);
            add_constraint(model,
                           "root_selection_" + std::to_string(i),
                           "root_selection",
                           std::move(terms),
                           ConstraintSense::Equal,
                           1);
        }
        for(const P1bPoint& vertex : graph.vertices)
        {
            add_constraint(
                model,
                "root_to_visited_" + std::to_string(i) + "_" +
                    std::to_string(vertex.x) + "_" + std::to_string(vertex.y),
                "root_to_visited_linking",
                {{vid_r(i, vertex), 1}, {vid_y(i, vertex), -1}},
                ConstraintSense::LessEqual,
                0);
        }

        if(!graph.arcs.empty())
        {
            for(std::size_t vertex_index = 0;
                vertex_index < graph.vertices.size();
                ++vertex_index)
            {
                const P1bPoint& vertex = graph.vertices[vertex_index];
                std::vector<std::pair<std::string, std::int64_t>> terms;
                for(const P1bMovementArc& arc : graph.outgoing[vertex_index])
                    terms.emplace_back(vid_x(i, arc), 1);
                for(const P1bMovementArc& arc : graph.incoming[vertex_index])
                    terms.emplace_back(vid_x(i, arc), -1);
                add_constraint(
                    model,
                    "euler_balance_" + std::to_string(i) + "_" +
                        std::to_string(vertex.x) + "_" + std::to_string(vertex.y),
                    "euler_balance",
                    std::move(terms),
                    ConstraintSense::Equal,
                    0);
            }
        }

        for(const P1bMovementArc& arc : graph.arcs)
        {
            std::string w = vid_w(i, arc);
            std::string x = vid_x(i, arc);
            std::string tail = vid_y(i, arc.tail);
            std::string head = vid_y(i, arc.head);
            std::string suffix = "_" + std::to_string(i) + "_" +
                                 std::to_string(arc.tail.x) + "_" +
                                 std::to_string(arc.tail.y) + "__" +
                                 std::to_string(arc.head.x) + "_" +
                                 std::to_string(arc.head.y);
            add_constraint(model,
                           "arc_activation" + suffix + "_01",
                           "arc_activation",
                           {{w, 1}, {x, -1}},
                           ConstraintSense::LessEqual,
                           0);
            add_constraint(model,
                           "arc_activation" + suffix + "_02",
                           "arc_activation",
                           {{x, 1}, {w, -U}},
                           ConstraintSense::LessEqual,
                           0);
            add_constraint(model,
                           "arc_endpoint_linking" + suffix + "_tail",
                           "arc_endpoint_linking",
                           {{w, 1}, {tail, -1}},
                           ConstraintSense::LessEqual,
                           0);
            add_constraint(model,
                           "arc_endpoint_linking" + suffix + "_head",
                           "arc_endpoint_linking",
                           {{w, 1}, {head, -1}},
                           ConstraintSense::LessEqual,
                           0);
        }

        for(std::size_t vertex_index = 0;
            vertex_index < graph.vertices.size();
            ++vertex_index)
        {
            const P1bPoint& vertex = graph.vertices[vertex_index];
            std::string suffix = "_" + std::to_string(i) + "_" +
                                 std::to_string(vertex.x) + "_" +
                                 std::to_string(vertex.y);

            {
                std::vector<std::pair<std::string, std::int64_t>> terms = {
                    {vid_y(i, vertex), 1},
                    {vid_r(i, vertex), -1}
                };
                for(const P1bMovementArc& arc : graph.outgoing[vertex_index])
                    terms.emplace_back(vid_w(i, arc), -1);
                for(const P1bMovementArc& arc : graph.incoming[vertex_index])
                    terms.emplace_back(vid_w(i, arc), -1);
                add_constraint(model,
                               "visited_support" + suffix,
                               "visited_support",
                               std::move(terms),
                               ConstraintSense::LessEqual,
                               0);
            }
            add_constraint(model,
                           "root_supply_linearization" + suffix + "_01",
                           "root_supply_linearization",
                           {{vid_s(i, vertex), 1}, {vid_r(i, vertex), -N}},
                           ConstraintSense::LessEqual,
                           0);
            add_constraint(model,
                           "root_supply_linearization" + suffix + "_02",
                           "root_supply_linearization",
                           {{vid_s(i, vertex), 1}, {vid_S(i), -1}},
                           ConstraintSense::LessEqual,
                           0);
            add_constraint(model,
                           "root_supply_linearization" + suffix + "_03",
                           "root_supply_linearization",
                           {{vid_s(i, vertex), 1}, {vid_S(i), -1},
                            {vid_r(i, vertex), N}},
                           ConstraintSense::GreaterEqual,
                           -N);

            std::vector<std::pair<std::string, std::int64_t>> terms;
            for(const P1bMovementArc& arc : graph.incoming[vertex_index])
                terms.emplace_back(vid_f(i, arc), 1);
            for(const P1bMovementArc& arc : graph.outgoing[vertex_index])
                terms.emplace_back(vid_f(i, arc), -1);
            terms.emplace_back(vid_y(i, vertex), -1);
            terms.emplace_back(vid_s(i, vertex), 1);
            add_constraint(model,
                           "flow_conservation" + suffix,
                           "flow_conservation",
                           std::move(terms),
                           ConstraintSense::Equal,
                           0);
        }

        {
            std::vector<std::pair<std::string, std::int64_t>> terms = {
                {vid_S(i), 1}
            };
            for(const P1bPoint& vertex : graph.vertices)
                terms.emplace_back(vid_y(i, vertex), -1);
            add_constraint(model,
                           "root_supply_definition_" + std::to_string(i),
                           "root_supply_definition",
                           std::move(terms),
                           ConstraintSense::Equal,
                           0);
        }

        for(const P1bMovementArc& arc : graph.arcs)
        {
            add_constraint(
                model,
                "flow_capacity_" + std::to_string(i) + "_" +
                    std::to_string(arc.tail.x) + "_" + std::to_string(arc.tail.y) +
                    "__" + std::to_string(arc.head.x) + "_" +
                    std::to_string(arc.head.y),
                "flow_capacity",
                {{vid_f(i, arc), 1}, {vid_w(i, arc), -(N - 1)}},
                ConstraintSense::LessEqual,
                0);
        }

        {
            std::vector<std::pair<std::string, std::int64_t>> terms;
            for(const P1bMovementArc& arc : graph.arcs)
                terms.emplace_back(vid_x(i, arc), 1);
            terms.emplace_back(L, -1);
            add_constraint(model,
                           "makespan_" + std::to_string(i),
                           "makespan",
                           std::move(terms),
                           ConstraintSense::LessEqual,
                           0);
        }
    }

    model.objective.sense = ObjectiveSense::Minimize;
    model.objective.coefficients.emplace(L, 1);
    model.objective.constant = 0;
    validate_linear_model(model);
    return model;
}

} // namespace cgshop::solvers::scip
