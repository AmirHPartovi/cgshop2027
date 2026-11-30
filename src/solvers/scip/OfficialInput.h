#pragma once

#include "RootedFlowBuilder.h"

#include <gmpxx.h>

#include <stdexcept>
#include <string>
#include <vector>

namespace cgshop::solvers::scip {

enum class OfficialInputErrorCategory {
    FileAccess,
    EmptyInput,
    MalformedJson,
    Schema,
    Numeric,
    Geometry,
    Canonicalization
};

class OfficialInputError : public std::runtime_error {
public:
    OfficialInputError(OfficialInputErrorCategory category,
                       const std::string& source_name,
                       const std::string& message);

    OfficialInputErrorCategory category() const noexcept { return category_; }

private:
    OfficialInputErrorCategory category_;
};

struct OfficialPoint {
    mpz_class x;
    mpz_class y;
};

struct OfficialRing {
    std::vector<OfficialPoint> vertices;
};

struct OfficialRegion {
    OfficialRing outer_boundary;
    std::vector<OfficialRing> inner_boundaries;
};

struct OfficialInput {
    std::string content_type;
    std::string instance_uid;
    OfficialRegion region_to_cover;
    OfficialRing cutter;
    OfficialPoint cutter_center;
    mpz_class number_of_cutters;

    std::string source_name;
    std::string original_bytes;
    std::string raw_input_sha256;
    P1bInstance p1b_instance;

    std::string canonical_snapshot() const;
};

OfficialInput parse_official_input(const std::string& original_bytes,
                                   const std::string& source_name = "<memory>");
OfficialInput read_official_input(const std::string& path);

} // namespace cgshop::solvers::scip
