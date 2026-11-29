"""Tests for pure geometry summaries and the official fixture adapter."""

import unittest
import tracemalloc
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.instance_census.geometry import (
    GeometryError,
    derive_geometry,
    load_instance_geometry,
)
from tools.instance_census.model_counts import count_model_sizes

ROOT = Path(__file__).resolve().parents[1]


class GeometrySummaryTests(unittest.TestCase):
    def test_single_pass_iterable_is_consumed_once(self):
        class SinglePass:
            def __init__(self, coordinates):
                self.coordinates = coordinates
                self.iterations = 0

            def __iter__(self):
                self.iterations += 1
                if self.iterations > 1:
                    raise AssertionError("iterable was consumed more than once")
                return iter(self.coordinates)

        region = SinglePass([(2, -3), (5, -3), (2, 1), (5, 1)])
        cutter = SinglePass([(-2, 0), (1, 3)])
        summary = derive_geometry(region, cutter)
        self.assertEqual(region.iterations, 1)
        self.assertEqual(cutter.iterations, 1)
        self.assertEqual(summary.region_bounds, (2, -3, 5, 1))
        self.assertEqual(summary.cutter_relative_bounds, (-2, 0, 1, 3))
        self.assertEqual(summary.center_domain_bounds, (1, -6, 7, 1))
        self.assertEqual(summary.target_cells, 4)
        self.assertEqual(summary.cutter_cells, 2)
        self.assertEqual(summary.vertices, 7 * 8)
        self.assertEqual(
            summary.directed_arcs_formula,
            2 * ((7 - 1) * 8 + 7 * (8 - 1)),
        )
        self.assertEqual(summary.diameter_bound, 6 + 7)
        self.assertEqual(summary.coverage_min, 2)
        self.assertEqual(summary.coverage_max, 2)
        self.assertEqual(summary.targets_fewest, 4)
        self.assertEqual(summary.targets_most, 4)

    def test_generator_duplicates_and_invalid_coordinate_pairs_are_rejected(self):
        duplicate_region = ((point) for point in [(0, 0), (0, 0)])
        with self.assertRaisesRegex(GeometryError, "duplicate coordinate"):
            derive_geometry(duplicate_region, {(0, 0)})

        for region, cutter, message in (
            ((point for point in [(False, 0)]), {(0, 0)}, "integer grid coordinates"),
            ((point for point in [(0.0, 0)]), {(0, 0)}, "integer grid coordinates"),
            ((point for point in [(0,)]), {(0, 0)}, "integer grid coordinates"),
            ((point for point in [(0, 0, 1)]), {(0, 0)}, "integer grid coordinates"),
            ((point for point in []), {(0, 0)}, "must not be empty"),
            ({(0, 0)}, ((point for point in [])), "must not be empty"),
            (None, {(0, 0)}, "coordinate pairs"),
        ):
            with self.subTest(region=region, cutter=cutter):
                with self.assertRaisesRegex(GeometryError, message):
                    derive_geometry(region, cutter)

    def test_larger_synthetic_geometry_matches_independent_dimensions(self):
        region = ((x, y) for y in range(250) for x in range(400))
        cutter = ((x, y) for y in range(100) for x in range(100))
        summary = derive_geometry(region, cutter)
        self.assertEqual(summary.target_cells, 100_000)
        self.assertEqual(summary.cutter_cells, 10_000)
        self.assertEqual(summary.region_bounds, (0, 0, 399, 249))
        self.assertEqual(summary.cutter_relative_bounds, (0, 0, 99, 99))
        self.assertEqual(summary.center_domain_bounds, (-99, -99, 399, 249))
        self.assertEqual((summary.grid_width, summary.grid_height), (499, 349))
        self.assertEqual(summary.vertices, 499 * 349)
        self.assertEqual(
            summary.directed_arcs_formula,
            2 * ((499 - 1) * 349 + 499 * (349 - 1)),
        )
        self.assertEqual(summary.diameter_bound, 498 + 348)
        self.assertEqual(summary.coverage_incidences_per_robot, 1_000_000_000)

    def test_traced_memory_benchmark_reduces_peak_allocation(self):
        def legacy_pattern(region_coordinates, cutter_coordinates):
            region_set = set(region_coordinates)
            region_frozen = frozenset(region_set)
            region_xs = [point[0] for point in region_frozen]
            region_ys = [point[1] for point in region_frozen]
            cutter_set = set(cutter_coordinates)
            cutter_frozen = frozenset(cutter_set)
            cutter_xs = [point[0] for point in cutter_frozen]
            cutter_ys = [point[1] for point in cutter_frozen]
            rx0, ry0, rx1, ry1 = (
                min(region_xs), min(region_ys),
                max(region_xs), max(region_ys),
            )
            cx0, cy0, cx1, cy1 = (
                min(cutter_xs), min(cutter_ys),
                max(cutter_xs), max(cutter_ys),
            )
            return (
                len(region_set),
                len(cutter_set),
                (rx0, ry0, rx1, ry1),
                (cx0, cy0, cx1, cy1),
            )

        region_size = ((x, y) for y in range(250) for x in range(400))
        cutter_size = ((x, y) for y in range(100) for x in range(100))
        tracemalloc.start()
        legacy_pattern(region_size, cutter_size)
        _, legacy_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        tracemalloc.start()
        summary = derive_geometry(
            ((x, y) for y in range(250) for x in range(400)),
            ((x, y) for y in range(100) for x in range(100)),
        )
        _, new_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        self.assertEqual(summary.target_cells, 100_000)
        self.assertEqual(summary.cutter_cells, 10_000)
        self.assertLess(new_peak, legacy_peak)
        reduction = legacy_peak - new_peak
        self.assertGreater(reduction, legacy_peak * 0.10)
    def test_single_cell_domain_with_negative_relative_offset(self):
        summary = derive_geometry({(5, 4)}, {(-2, 3)})
        self.assertEqual(summary.target_cells, 1)
        self.assertEqual(summary.cutter_cells, 1)
        self.assertEqual(summary.region_bounds, (5, 4, 5, 4))
        self.assertEqual(summary.cutter_relative_bounds, (-2, 3, -2, 3))
        self.assertEqual(summary.center_domain_bounds, (7, 1, 7, 1))
        self.assertEqual((summary.grid_width, summary.grid_height), (1, 1))
        self.assertEqual(summary.vertices, 1)
        self.assertEqual(summary.directed_arcs_formula, 0)
        self.assertEqual(summary.diameter_bound, 0)
        self.assertEqual(summary.coverage_incidences_per_robot, 1)
        self.assertEqual(
            (summary.coverage_min, summary.coverage_max), (1, 1)
        )
        self.assertEqual((summary.targets_fewest, summary.targets_most), (1, 1))

    def test_non_square_domain_and_independent_expected_values(self):
        region = {
            (-2, 1), (-1, 1), (0, 1),
            (-2, 2), (-1, 2), (0, 2),
        }
        cutter = {(-1, 0), (0, 0), (1, 0)}
        summary = derive_geometry(region, cutter)

        self.assertEqual(summary.target_cells, 6)
        self.assertEqual(summary.cutter_cells, 3)
        self.assertEqual(summary.region_bounds, (-2, 1, 0, 2))
        self.assertEqual(summary.cutter_relative_bounds, (-1, 0, 1, 0))
        self.assertEqual(summary.center_domain_bounds, (-3, 1, 1, 2))
        self.assertEqual((summary.grid_width, summary.grid_height), (5, 2))
        self.assertEqual(summary.vertices, 10)
        self.assertEqual(summary.directed_arcs_formula, 26)
        self.assertEqual(summary.diameter_bound, 5)
        self.assertEqual(summary.coverage_incidences_per_robot, 18)
        self.assertEqual(
            (summary.coverage_min, summary.coverage_max), (3, 3)
        )
        self.assertEqual((summary.targets_fewest, summary.targets_most), (6, 6))

    def test_nontrivial_relative_cutter_extent(self):
        summary = derive_geometry(
            {(0, 0), (0, 2), (2, 0), (2, 2)},
            {(-2, -1), (1, 0), (2, 3)},
        )
        self.assertEqual(summary.region_bounds, (0, 0, 2, 2))
        self.assertEqual(summary.cutter_relative_bounds, (-2, -1, 2, 3))
        self.assertEqual(summary.center_domain_bounds, (-2, -3, 4, 3))
        self.assertEqual((summary.grid_width, summary.grid_height), (7, 7))
        self.assertEqual(summary.vertices, 49)
        self.assertEqual(summary.directed_arcs_formula, 168)
        self.assertEqual(summary.diameter_bound, 12)
        self.assertEqual(summary.coverage_incidences_per_robot, 12)
        self.assertEqual(summary.coverage_min, 3)
        self.assertEqual(summary.coverage_max, 3)
        self.assertEqual(summary.targets_fewest, 4)
        self.assertEqual(summary.targets_most, 4)

    def test_empty_sets_duplicate_cells_and_invalid_coordinates_are_rejected(self):
        with self.assertRaisesRegex(GeometryError, "must not be empty"):
            derive_geometry([], {(0, 0)})
        with self.assertRaisesRegex(GeometryError, "must not be empty"):
            derive_geometry({(0, 0)}, [])
        with self.assertRaisesRegex(GeometryError, "duplicate coordinate"):
            derive_geometry([(0, 0), (0, 0)], {(0, 0)})
        with self.assertRaisesRegex(GeometryError, "integer grid coordinates"):
            derive_geometry({(True, 0)}, {(0, 0)})
        with self.assertRaisesRegex(GeometryError, "integer grid coordinates"):
            derive_geometry({(0.5, 0)}, {(0, 0)})
        with self.assertRaisesRegex(GeometryError, "coordinate pairs"):
            derive_geometry(None, {(0, 0)})

    def test_verified_official_reader_and_rasterizer_fixture(self):
        loaded = load_instance_geometry(
            ROOT / "tests/fixtures/instances/tiny-single.instance.json"
        )
        self.assertEqual(loaded.instance_uid, "tiny-single")
        self.assertEqual(loaded.robots, 1)
        self.assertEqual(loaded.geometry.target_cells, 1)
        self.assertEqual(loaded.geometry.cutter_cells, 1)
        self.assertEqual(loaded.geometry.center_domain_bounds, (0, 0, 0, 0))
        self.assertEqual(loaded.geometry.vertices, 1)

    def test_adapter_translates_rasterized_cutter_by_the_declared_center(self):
        from tools.instance_census.geometry import read_instance

        instance = read_instance(
            ROOT / "tests/fixtures/instances/tiny-single.instance.json"
        )
        shifted_instance = SimpleNamespace(
            instance_uid=instance.instance_uid,
            number_of_cutters=instance.number_of_cutters,
            region_to_cover=instance.region_to_cover,
            cutter=instance.cutter,
            cutter_center=(2, 3),
        )
        with patch(
            "tools.instance_census.geometry.read_instance",
            return_value=shifted_instance,
        ):
            loaded = load_instance_geometry(
                ROOT / "tests/fixtures/instances/tiny-single.instance.json"
            )
        self.assertEqual(loaded.geometry.cutter_relative_bounds, (-2, -3, -2, -3))
        self.assertEqual(loaded.geometry.center_domain_bounds, (2, 3, 2, 3))

    def test_a1_integration_uses_geometry_dimensions_for_both_encodings(self):
        loaded = load_instance_geometry(
            ROOT / "tests/fixtures/instances/tiny-single.instance.json"
        )
        geometry = loaded.geometry
        result = count_model_sizes(
            loaded.robots,
            geometry.target_cells,
            geometry.cutter_cells,
            geometry.grid_width,
            geometry.grid_height,
        )
        self.assertEqual(result.dimensions.vertices, geometry.vertices)
        self.assertEqual(
            result.dimensions.coverage_incidences_per_robot,
            geometry.coverage_incidences_per_robot,
        )
        self.assertEqual(result.dimensions.coverage_incidences_total, 1)
        for representation in (result.general_integer, result.binary_encoded):
            self.assertEqual(
                representation.constraints.coverage.nonzeros,
                result.dimensions.coverage_incidences_total,
            )
            self.assertEqual(
                sum(
                    getattr(representation.constraints, name).rows
                    for name in (
                        "coverage", "root_selection", "root_to_visited_linking",
                        "euler_balance", "arc_activation", "arc_endpoint_linking",
                        "visited_support", "root_supply_linearization",
                        "root_supply_definition", "flow_conservation",
                        "flow_capacity", "makespan", "binary_upper_bound",
                    )
                ),
                representation.constraints.total_rows,
            )
        self.assertEqual(
            result.binary_encoded.variables.general_integer,
            0,
        )


if __name__ == "__main__":
    unittest.main()
