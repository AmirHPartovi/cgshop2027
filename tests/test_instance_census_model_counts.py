#!/usr/bin/env python3
"""Regression tests using an independent sparse-row MILP enumerator."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "instance_census"))

from model_counts import count_model_sizes  # noqa: E402


FAMILY_NAMES = (
    "coverage",
    "root_selection",
    "root_to_visited_linking",
    "euler_balance",
    "arc_activation",
    "arc_endpoint_linking",
    "visited_support",
    "root_supply_linearization",
    "root_supply_definition",
    "flow_conservation",
    "flow_capacity",
    "makespan",
    "binary_upper_bound",
)


def _add_coefficient(row, variable, coefficient):
    """Combine duplicate variable entries exactly as a sparse matrix would."""
    row[variable] = row.get(variable, 0) + coefficient
    if row[variable] == 0:
        del row[variable]


def _sparse_row_oracle(robots, targets, cutter_offsets, binary_encoding):
    """Enumerate variables and every sparse row without closed-form counts."""
    if len(set(targets)) != len(targets):
        raise AssertionError("target cells must be unique")
    if len(set(cutter_offsets)) != len(cutter_offsets):
        raise AssertionError("cutter offsets must be unique")

    candidate_centers = {
        (target[0] - cutter[0], target[1] - cutter[1])
        for target in targets
        for cutter in cutter_offsets
    }
    low_x = min(point[0] for point in candidate_centers)
    high_x = max(point[0] for point in candidate_centers)
    low_y = min(point[1] for point in candidate_centers)
    high_y = max(point[1] for point in candidate_centers)
    vertices = {
        (x, y)
        for x in range(low_x, high_x + 1)
        for y in range(low_y, high_y + 1)
    }
    if not candidate_centers.issubset(vertices):
        raise AssertionError("a target/cutter pair escaped the center domain")

    directed_arcs = []
    for tail in sorted(vertices):
        x, y = tail
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            head = (x + dx, y + dy)
            if head in vertices:
                directed_arcs.append((tail, head))

    grid_width = high_x - low_x + 1
    grid_height = high_y - low_y + 1
    diameter_bound = (grid_width - 1) + (grid_height - 1)
    upper_bound = len(targets) * diameter_bound

    digit_count = 0
    largest_digit_value = 0
    while largest_digit_value < upper_bound:
        digit_count += 1
        largest_digit_value = (1 << digit_count) - 1
    has_unused_codes = (
        upper_bound > 0 and largest_digit_value > upper_bound
    )

    binary_variables = set()
    integer_variables = set()
    continuous_variables = set()
    rows = {name: [] for name in FAMILY_NAMES}

    def add_row(family, terms):
        sparse_row = {}
        for variable, coefficient in terms:
            _add_coefficient(sparse_row, variable, coefficient)
        rows[family].append(sparse_row)

    def multiplicity_terms(robot, arc):
        if not binary_encoding:
            return [(("x", robot, arc), 1)]
        return [
            (("z", robot, arc, bit), 1 << bit)
            for bit in range(digit_count)
        ]

    for robot in range(robots):
        continuous_variables.add(("S", robot))
        for vertex in vertices:
            binary_variables.add(("y", robot, vertex))
            binary_variables.add(("r", robot, vertex))
            continuous_variables.add(("s", robot, vertex))
        for arc in directed_arcs:
            binary_variables.add(("w", robot, arc))
            continuous_variables.add(("f", robot, arc))
            if binary_encoding:
                for bit in range(digit_count):
                    binary_variables.add(("z", robot, arc, bit))
            else:
                integer_variables.add(("x", robot, arc))
    continuous_variables.add(("L",))

    for target in targets:
        terms = []
        for robot in range(robots):
            for cutter in cutter_offsets:
                center = (target[0] - cutter[0], target[1] - cutter[1])
                terms.append((("y", robot, center), 1))
        add_row("coverage", terms)

    for robot in range(robots):
        add_row(
            "root_selection",
            [(("r", robot, vertex), 1) for vertex in vertices],
        )
        for vertex in vertices:
            add_row(
                "root_to_visited_linking",
                [
                    (("r", robot, vertex), 1),
                    (("y", robot, vertex), -1),
                ],
            )

        for vertex in vertices:
            if not directed_arcs:
                continue
            terms = []
            for tail, head in directed_arcs:
                if tail == vertex:
                    terms.extend(multiplicity_terms(robot, (tail, head)))
                if head == vertex:
                    terms.extend(
                        (variable, -coefficient)
                        for variable, coefficient in multiplicity_terms(
                            robot, (tail, head)
                        )
                    )
            if terms:
                add_row("euler_balance", terms)

        for arc in directed_arcs:
            multiplicity = multiplicity_terms(robot, arc)
            use_variable = ("w", robot, arc)
            add_row(
                "arc_activation",
                [(use_variable, 1)]
                + [(variable, -coefficient)
                   for variable, coefficient in multiplicity],
            )
            add_row(
                "arc_activation",
                multiplicity + [(use_variable, -upper_bound)],
            )
            tail, head = arc
            add_row(
                "arc_endpoint_linking",
                [
                    (use_variable, 1),
                    (("y", robot, tail), -1),
                ],
            )
            add_row(
                "arc_endpoint_linking",
                [
                    (use_variable, 1),
                    (("y", robot, head), -1),
                ],
            )

        for vertex in vertices:
            incident_use_terms = []
            for arc in directed_arcs:
                if vertex in arc:
                    incident_use_terms.append((("w", robot, arc), -1))
            add_row(
                "visited_support",
                [
                    (("y", robot, vertex), 1),
                    (("r", robot, vertex), -1),
                ]
                + incident_use_terms,
            )

            add_row(
                "root_supply_linearization",
                [
                    (("s", robot, vertex), 1),
                    (("r", robot, vertex), -len(vertices)),
                ],
            )
            add_row(
                "root_supply_linearization",
                [
                    (("s", robot, vertex), 1),
                    (("S", robot), -1),
                ],
            )
            add_row(
                "root_supply_linearization",
                [
                    (("s", robot, vertex), 1),
                    (("S", robot), -1),
                    (("r", robot, vertex), -len(vertices)),
                ],
            )

            add_row(
                "flow_conservation",
                [
                    (("f", robot, arc), 1)
                    for arc in directed_arcs
                    if arc[1] == vertex
                ]
                + [
                    (("f", robot, arc), -1)
                    for arc in directed_arcs
                    if arc[0] == vertex
                ]
                + [
                    (("y", robot, vertex), -1),
                    (("s", robot, vertex), 1),
                ],
            )

        add_row(
            "root_supply_definition",
            [(("S", robot), 1)]
            + [(("y", robot, vertex), -1) for vertex in vertices],
        )

        for arc in directed_arcs:
            add_row(
                "flow_capacity",
                [
                    (("f", robot, arc), 1),
                    (("w", robot, arc), -(len(vertices) - 1)),
                ],
            )

        add_row(
            "makespan",
            [
                (variable, coefficient)
                for arc in directed_arcs
                for variable, coefficient in multiplicity_terms(robot, arc)
            ]
            + [(("L",), -1)],
        )

        if binary_encoding and has_unused_codes:
            for arc in directed_arcs:
                add_row(
                    "binary_upper_bound",
                    [
                        (("z", robot, arc, bit), 1 << bit)
                        for bit in range(digit_count)
                    ],
                )

    family_counts = {
        name: {
            "rows": len(family_rows),
            "nonzeros": sum(len(row) for row in family_rows),
        }
        for name, family_rows in rows.items()
    }
    return {
        "vertices": len(vertices),
        "directed_arcs": len(directed_arcs),
        "diameter_bound": diameter_bound,
        "upper_bound": upper_bound,
        "digit_count": digit_count,
        "has_unused_codes": has_unused_codes,
        "variable_counts": {
            "binary": len(binary_variables),
            "general_integer": len(integer_variables),
            "continuous": len(continuous_variables),
            "total": (
                len(binary_variables)
                + len(integer_variables)
                + len(continuous_variables)
            ),
        },
        "families": family_counts,
        "total_rows": sum(value["rows"] for value in family_counts.values()),
        "total_nonzeros": sum(
            value["nonzeros"] for value in family_counts.values()
        ),
    }


def _fixtures():
    return (
        {
            "name": "one_vertex",
            "robots": 1,
            "targets": ((0, 0),),
            "cutter_offsets": ((0, 0),),
            "grid_width": 1,
            "grid_height": 1,
            "upper_bound": 0,
        },
        {
            "name": "one_by_two_u1",
            "robots": 2,
            "targets": ((0, 0),),
            "cutter_offsets": ((0, 0), (0, 1)),
            "grid_width": 1,
            "grid_height": 2,
            "upper_bound": 1,
        },
        {
            "name": "one_by_two_u2",
            "robots": 3,
            "targets": ((0, 0), (0, 1)),
            "cutter_offsets": ((0, 0),),
            "grid_width": 1,
            "grid_height": 2,
            "upper_bound": 2,
        },
        {
            "name": "two_by_two",
            "robots": 1,
            "targets": ((0, 0), (1, 0)),
            "cutter_offsets": ((0, 0), (0, 1)),
            "grid_width": 2,
            "grid_height": 2,
            "upper_bound": 4,
        },
        {
            "name": "u3_exact_code_boundary",
            "robots": 2,
            "targets": ((0, 0),),
            "cutter_offsets": ((0, 0), (1, 2)),
            "grid_width": 2,
            "grid_height": 3,
            "upper_bound": 3,
        },
        {
            "name": "two_by_three_multiple_targets",
            "robots": 3,
            "targets": ((0, 0), (0, 1), (0, 2)),
            "cutter_offsets": ((0, 0), (1, 0)),
            "grid_width": 2,
            "grid_height": 3,
            "upper_bound": 9,
        },
        {
            "name": "u7_exact_code_boundary",
            "robots": 1,
            "targets": ((0, 0),),
            "cutter_offsets": ((0, 0), (3, 4)),
            "grid_width": 4,
            "grid_height": 5,
            "upper_bound": 7,
        },
        {
            "name": "u8_unused_codes",
            "robots": 2,
            "targets": ((0, 0), (0, 1)),
            "cutter_offsets": ((0, 0), (1, 2)),
            "grid_width": 2,
            "grid_height": 4,
            "upper_bound": 8,
        },
    )


class InstanceCensusModelCountTests(unittest.TestCase):
    def _count(self, fixture):
        return count_model_sizes(
            fixture["robots"],
            len(fixture["targets"]),
            len(fixture["cutter_offsets"]),
            fixture["grid_width"],
            fixture["grid_height"],
        )

    def _assert_matches_oracle(self, fixture, result, binary_encoding):
        oracle = _sparse_row_oracle(
            fixture["robots"],
            fixture["targets"],
            fixture["cutter_offsets"],
            binary_encoding,
        )
        representation = (
            result.binary_encoded if binary_encoding else result.general_integer
        )
        self.assertEqual(result.dimensions.vertices, oracle["vertices"])
        self.assertEqual(result.dimensions.directed_arcs, oracle["directed_arcs"])
        self.assertEqual(result.dimensions.diameter_bound, oracle["diameter_bound"])
        self.assertEqual(
            result.dimensions.makespan_upper_bound, oracle["upper_bound"]
        )
        self.assertEqual(
            result.dimensions.multiplicity_bits, oracle["digit_count"]
        )
        self.assertEqual(
            result.binary_upper_bound_required, oracle["has_unused_codes"]
        )

        actual_variables = representation.variables
        for name, expected in oracle["variable_counts"].items():
            self.assertEqual(getattr(actual_variables, name), expected, name)

        actual_total_rows = 0
        actual_total_nonzeros = 0
        for name in FAMILY_NAMES:
            with self.subTest(family=name, binary=binary_encoding):
                actual = getattr(representation.constraints, name)
                expected = oracle["families"][name]
                self.assertEqual(actual.rows, expected["rows"])
                self.assertEqual(actual.nonzeros, expected["nonzeros"])
                actual_total_rows += actual.rows
                actual_total_nonzeros += actual.nonzeros
        self.assertEqual(
            representation.constraints.total_rows, oracle["total_rows"]
        )
        self.assertEqual(
            representation.constraints.total_nonzeros,
            oracle["total_nonzeros"],
        )
        self.assertEqual(
            actual_total_rows, representation.constraints.total_rows
        )
        self.assertEqual(
            actual_total_nonzeros,
            representation.constraints.total_nonzeros,
        )

    def test_both_representations_match_explicit_sparse_rows(self):
        for fixture in _fixtures():
            with self.subTest(fixture=fixture["name"]):
                result = self._count(fixture)
                self._assert_matches_oracle(fixture, result, False)
                self._assert_matches_oracle(fixture, result, True)

    def test_required_upper_bound_bit_boundaries(self):
        expected = {
            0: (0, False),
            1: (1, False),
            2: (2, True),
            3: (2, False),
            7: (3, False),
            8: (4, True),
        }
        observed = {}
        for fixture in _fixtures():
            result = self._count(fixture)
            upper_bound = result.dimensions.makespan_upper_bound
            if upper_bound in expected:
                observed[upper_bound] = (
                    result.dimensions.multiplicity_bits,
                    result.binary_upper_bound_required,
                )
        self.assertEqual(observed, expected)

    def test_coverage_incidences_scale_by_robot_count(self):
        fixture = next(
            case for case in _fixtures() if case["name"] == "two_by_two"
        )
        one_robot = count_model_sizes(
            1, len(fixture["targets"]), len(fixture["cutter_offsets"]), 2, 2
        )
        three_robots = count_model_sizes(
            3, len(fixture["targets"]), len(fixture["cutter_offsets"]), 2, 2
        )
        self.assertEqual(one_robot.dimensions.coverage_incidences_per_robot, 4)
        self.assertEqual(one_robot.dimensions.coverage_incidences_total, 4)
        self.assertEqual(three_robots.dimensions.coverage_incidences_per_robot, 4)
        self.assertEqual(three_robots.dimensions.coverage_incidences_total, 12)
        self.assertEqual(
            three_robots.general_integer.constraints.coverage.nonzeros,
            3 * len(fixture["targets"]) * len(fixture["cutter_offsets"]),
        )

    def test_visited_support_counts_each_arc_at_both_endpoints(self):
        result = self._count(
            next(
                case
                for case in _fixtures()
                if case["name"] == "two_by_three_multiple_targets"
            )
        )
        dimensions = result.dimensions
        support = result.general_integer.constraints.visited_support
        self.assertEqual(
            support.nonzeros,
            2 * dimensions.robots * dimensions.vertices
            + 2 * dimensions.robots * dimensions.directed_arcs,
        )
        self.assertEqual(
            support.nonzeros - 2 * dimensions.robots * dimensions.vertices,
            2 * dimensions.robots * dimensions.directed_arcs,
        )

    def test_supply_definition_and_explicit_aggregate_variables_are_counted(self):
        result = self._count(
            next(
                case
                for case in _fixtures()
                if case["name"] == "two_by_three_multiple_targets"
            )
        )
        dimensions = result.dimensions
        robots = dimensions.robots
        vertices = dimensions.vertices
        arcs = dimensions.directed_arcs
        expected_continuous = robots * (arcs + vertices + 1) + 1
        for representation in (
            result.general_integer,
            result.binary_encoded,
        ):
            self.assertEqual(
                representation.constraints.root_supply_definition.rows,
                robots,
            )
            self.assertEqual(
                representation.constraints.root_supply_definition.nonzeros,
                robots * (vertices + 1),
            )
            self.assertEqual(
                representation.variables.continuous, expected_continuous
            )
            self.assertEqual(
                representation.variables.total,
                representation.variables.binary
                + representation.variables.general_integer
                + representation.variables.continuous,
            )

    def test_binary_encoding_does_not_count_x_as_an_additional_variable(self):
        result = self._count(
            next(
                case
                for case in _fixtures()
                if case["name"] == "u8_unused_codes"
            )
        )
        dimensions = result.dimensions
        self.assertEqual(result.binary_encoded.variables.general_integer, 0)
        self.assertEqual(
            result.binary_encoded.variables.binary,
            dimensions.robots
            * (
                2 * dimensions.vertices
                + dimensions.directed_arcs
                + dimensions.directed_arcs * dimensions.multiplicity_bits
            ),
        )
        self.assertEqual(
            result.binary_encoded.variables.total,
            dimensions.robots
            * (
                3 * dimensions.vertices
                + 2 * dimensions.directed_arcs
                + dimensions.directed_arcs * dimensions.multiplicity_bits
                + 1
            )
            + 1,
        )

    def test_degenerate_domain_omits_empty_euler_rows(self):
        result = self._count(_fixtures()[0])
        for representation in (
            result.general_integer,
            result.binary_encoded,
        ):
            euler = representation.constraints.euler_balance
            self.assertEqual(euler.rows, 0)
            self.assertEqual(euler.nonzeros, 0)
            self.assertEqual(representation.constraints.total_rows, 10)

    def test_coverage_bounds_are_exact_cutter_cardinality(self):
        for fixture in _fixtures():
            result = self._count(fixture)
            self.assertEqual(
                result.dimensions.min_candidates_per_target,
                len(fixture["cutter_offsets"]),
            )
            self.assertEqual(
                result.dimensions.max_candidates_per_target,
                len(fixture["cutter_offsets"]),
            )

    def test_redundant_dimensions_are_checked(self):
        result = count_model_sizes(
            2,
            3,
            2,
            2,
            3,
            expected_N=6,
            expected_A=14,
            expected_D=3,
            expected_U=9,
            expected_B=4,
            expected_I_per_robot=6,
            expected_I_coverage_total=12,
        )
        self.assertEqual(result.dimensions.directed_arcs, 14)
        with self.assertRaisesRegex(ValueError, "expected_N"):
            count_model_sizes(2, 3, 2, 2, 3, expected_N=7)
        with self.assertRaisesRegex(ValueError, "expected_I_coverage_total"):
            count_model_sizes(2, 3, 2, 2, 3, expected_I_coverage_total=6)
        with self.assertRaises(TypeError):
            count_model_sizes(2, 3, 2, 2, 3, expected_A=True)

    def test_invalid_inputs_are_rejected(self):
        valid = (1, 1, 1, 1, 1)
        for index, value in enumerate((0, -1, True, 1.5, "1")):
            args = list(valid)
            args[index % len(args)] = value
            with self.subTest(value=value, index=index):
                with self.assertRaises((TypeError, ValueError)):
                    count_model_sizes(*args)
        with self.assertRaises(TypeError):
            count_model_sizes(True, 1, 1, 1, 1)
        with self.assertRaises(ValueError):
            count_model_sizes(1, 0, 1, 1, 1)
        with self.assertRaises(ValueError):
            count_model_sizes(1, 1, -1, 1, 1)
        with self.assertRaises(ValueError):
            count_model_sizes(1, 1, 1, 0, 1)
        with self.assertRaises(ValueError):
            count_model_sizes(1, 1, 1, 1, 0)


if __name__ == "__main__":
    unittest.main()
