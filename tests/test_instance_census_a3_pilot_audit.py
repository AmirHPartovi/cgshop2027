"""Tests for the independent, pilot-only census audit."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.instance_census.a3_pilot_audit import (
    PilotAuditError,
    compare_geometry_fields,
    _validate_record_shape,
    independent_structural_counts,
    reference_geometry_from_cells,
    verify_source_identity,
)


class IndependentGeometryTests(unittest.TestCase):
    def test_synthetic_geometry_and_negative_coordinates(self):
        result = reference_geometry_from_cells(
            region_cells=[(-2, 1), (-1, 1), (-2, 2), (-1, 2)],
            cutter_absolute_cells=[(8, -4), (9, -4), (8, -3)],
            cutter_center=(8, -4),
            robots=2,
        )
        self.assertEqual(result["M"], 4)
        self.assertEqual(result["P"], 3)
        self.assertEqual(result["region_bounds"], [-2, 1, -1, 2])
        self.assertEqual(result["cutter_relative_bounds"], [0, 0, 1, 1])
        self.assertEqual(result["center_domain_bounds"], [-3, 0, -1, 2])
        self.assertEqual((result["Nx"], result["Ny"]), (3, 3))
        self.assertEqual(result["N"], 9)
        self.assertEqual(result["A_formula"], 24)
        self.assertEqual(result["D"], 4)
        self.assertEqual(result["I_per_robot"], 12)
        self.assertEqual(result["I_coverage_total"], 24)

    def test_duplicates_follow_official_cell_set_semantics(self):
        result = reference_geometry_from_cells(
            region_cells=[(0, 0), (0, 0), (1, 0)],
            cutter_absolute_cells=[(0, 0), (0, 0)],
            cutter_center=(0, 0),
            robots=1,
        )
        self.assertEqual(result["M"], 2)
        self.assertEqual(result["P"], 1)

    def test_empty_sets_rejected_and_singleton_domain_has_zero_arcs(self):
        with self.assertRaisesRegex(PilotAuditError, "empty cell set"):
            reference_geometry_from_cells([], [(0, 0)], (0, 0), 1)
        with self.assertRaisesRegex(PilotAuditError, "empty cell set"):
            reference_geometry_from_cells([(0, 0)], [], (0, 0), 1)
        result = reference_geometry_from_cells(
            [(5, -2)], [(7, 4)], (7, 4), 1
        )
        self.assertEqual(result["center_domain_bounds"], [5, -2, 5, -2])
        self.assertEqual(result["Nx"], 1)
        self.assertEqual(result["Ny"], 1)
        self.assertEqual(result["A_formula"], 0)
        self.assertEqual(result["B"], 0)

    def test_corrupted_geometry_is_detected_by_exact_comparison(self):
        expected = reference_geometry_from_cells(
            [(0, 0), (1, 0)], [(0, 0)], (0, 0), 1
        )
        record = {"schema_version": 2, "geometry": dict(expected)}
        record["geometry"]["N"] += 1
        comparisons = compare_geometry_fields(expected, record["geometry"])
        self.assertEqual(
            next(row for row in comparisons if row["field"] == "N")["comparison"],
            "MISMATCH",
        )

    def test_missing_geometry_field_and_incorrect_schema_are_rejected(self):
        expected = reference_geometry_from_cells([(0, 0)], [(0, 0)], (0, 0), 1)
        record = {
            "schema_version": 2,
            "file": "synthetic.instance.json",
            "instance_uid": "synthetic",
            "source": {"relative_path": "synthetic.instance.json", "sha256": "a" * 64, "size_bytes": 1},
            "robots": 1,
            "geometry": expected,
            "model": {
                "binary_upper_bound_required": False,
                "general_integer": {},
                "binary_encoded": {},
            },
        }
        with self.assertRaisesRegex(PilotAuditError, "schema_version"):
            _validate_record_shape({**record, "schema_version": 3})
        incomplete = json.loads(json.dumps(record))
        del incomplete["geometry"]["D"]
        with self.assertRaisesRegex(PilotAuditError, "geometry has missing"):
            _validate_record_shape(incomplete)


class IndependentModelStructureTests(unittest.TestCase):
    def test_graph_row_counts_match_a1_for_a_nontrivial_grid(self):
        from tools.instance_census.model_counts import count_model_sizes

        geometry = reference_geometry_from_cells(
            [(0, 0), (0, 1), (1, 1)],
            [(0, 0), (1, 0)],
            (0, 0),
            2,
        )
        structural = independent_structural_counts(
            robots=2,
            targets=geometry["M"],
            cutter_offsets={(0, 0), (1, 0)},
            region_bounds=tuple(geometry["region_bounds"]),
            center_bounds=tuple(geometry["center_domain_bounds"]),
        )
        canonical = count_model_sizes(
            2, geometry["M"], geometry["P"], geometry["Nx"], geometry["Ny"]
        )
        for representation in ("general_integer", "binary_encoded"):
            actual = getattr(canonical, representation)
            expected = structural["families"][representation]
            for family in (
                "coverage", "root_selection", "root_to_visited_linking",
                "euler_balance", "arc_activation", "arc_endpoint_linking",
                "visited_support", "root_supply_linearization",
                "root_supply_definition", "flow_conservation", "flow_capacity",
                "makespan", "binary_upper_bound",
            ):
                self.assertEqual(
                    expected[family]["rows"],
                    getattr(actual.constraints, family).rows,
                    (representation, family, "rows"),
                )
                self.assertEqual(
                    expected[family]["nonzeros"],
                    getattr(actual.constraints, family).nonzeros,
                    (representation, family, "nonzeros"),
                )
            self.assertEqual(
                structural["variable_types"][representation]["total"],
                actual.variables.total,
            )
            for variable_type in ("binary", "general_integer", "continuous", "total"):
                self.assertEqual(
                    structural["variable_types"][representation][variable_type],
                    getattr(actual.variables, variable_type),
                )

    def test_structural_oracle_handles_single_vertex_and_empty_euler_rows(self):
        geometry = reference_geometry_from_cells([(0, 0)], [(0, 0)], (0, 0), 1)
        result = independent_structural_counts(
            robots=1,
            targets=1,
            cutter_offsets={(0, 0)},
            region_bounds=tuple(geometry["region_bounds"]),
            center_bounds=tuple(geometry["center_domain_bounds"]),
        )
        self.assertEqual(result["parameters"]["N"], 1)
        self.assertEqual(result["parameters"]["E"], 0)
        self.assertEqual(result["parameters"]["A"], 0)
        for representation in ("general_integer", "binary_encoded"):
            self.assertEqual(result["families"][representation]["euler_balance"]["rows"], 0)
            self.assertEqual(result["families"][representation]["euler_balance"]["nonzeros"], 0)

    def test_source_hash_and_size_mismatches_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "synthetic.instance.json"
            raw = b"synthetic raw instance"
            path.write_bytes(raw)
            record = {
                "file": path.name,
                "source": {
                    "relative_path": path.name,
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "size_bytes": len(raw),
                },
            }
            self.assertEqual(verify_source_identity(path, root, record), (
                hashlib.sha256(raw).hexdigest(), len(raw)
            ))
            bad_hash = json.loads(json.dumps(record))
            bad_hash["source"]["sha256"] = "0" * 64
            with self.assertRaisesRegex(PilotAuditError, "SHA-256"):
                verify_source_identity(path, root, bad_hash)
            bad_size = json.loads(json.dumps(record))
            bad_size["source"]["size_bytes"] += 1
            with self.assertRaisesRegex(PilotAuditError, "size"):
                verify_source_identity(path, root, bad_size)


if __name__ == "__main__":
    unittest.main()
