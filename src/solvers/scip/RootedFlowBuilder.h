#pragma once

#include "LinearModel.h"

#include <cstdint>
#include <set>
#include <string>
#include <vector>

namespace cgshop::solvers::scip {

struct P1bPoint {
    std::int64_t x;
    std::int64_t y;

    bool operator<(const P1bPoint& other) const
    {
        if(x != other.x)
            return x < other.x;
        return y < other.y;
    }

    bool operator==(const P1bPoint& other) const
    {
        return x == other.x && y == other.y;
    }
};

struct P1bInstance {
    std::string instance_identity;
    std::string source_sha256;
    int robots = 1;
    std::set<P1bPoint> target_cells;
    std::set<P1bPoint> cutter_offsets;
    bool allow_empty_instance_identity = false;
};

struct P1bMovementArc {
    P1bPoint tail;
    P1bPoint head;
};

struct P1bGraph {
    std::vector<P1bPoint> vertices;
    std::vector<P1bMovementArc> arcs;
    std::vector<std::vector<P1bPoint>> coverage;
    std::vector<std::vector<P1bMovementArc>> outgoing;
    std::vector<std::vector<P1bMovementArc>> incoming;
    std::int64_t diameter = 0;
    std::int64_t upper_bound = 0;
};

struct P1bVariableIds {
    static std::string visited(int robot, const P1bPoint& vertex);
    static std::string root(int robot, const P1bPoint& vertex);
    static std::string active_arc(int robot, const P1bMovementArc& arc);
    static std::string multiplicity(int robot, const P1bMovementArc& arc);
    static std::string flow(int robot, const P1bMovementArc& arc);
    static std::string supply(int robot, const P1bPoint& vertex);
    static std::string total_supply(int robot);
    static std::string makespan();
};

P1bGraph build_p1b_graph(const P1bInstance& instance);
LinearModel build_general_integer_p1b(const P1bInstance& instance);
LinearModel build_general_integer_p1b(const P1bInstance& instance,
                                       const P1bGraph& graph);

} // namespace cgshop::solvers::scip
