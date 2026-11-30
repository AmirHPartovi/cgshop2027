#!/usr/bin/env python3
"""Differential tests for native official-input parsing and P1B construction."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cgshop2027_pyutils.grid import rasterize, rasterize_ring
from cgshop2027_pyutils.io import read_instance
from tools.rooted_flow import build_general_integer
from tools.rooted_flow.graph import RootedFlowInstance


FIXTURES = (
    ROOT / "tests/fixtures/instances/tiny-single.instance.json",
    ROOT / "tests/fixtures/instances/tiny-square.instance.json",
    ROOT / "tests/fixtures/instances/tiny-hole-multicutter.instance.json",
)

NATIVE_SOLVER = None
if len(sys.argv) > 1:
    NATIVE_SOLVER = sys.argv.pop()


def points_row_major(points):
    return [list(point) for point in sorted(points, key=lambda point: (point[1], point[0]))]


def ring_snapshot(ring):
    return {"x": list(ring.x), "y": list(ring.y)}


def canonical_cpp_string(model):
    variables = []
    for variable in sorted(model.variables.values(), key=lambda item: item.identifier):
        upper = "null" if variable.upper_bound is None else str(variable.upper_bound)
        variables.append(
            '{"identifier":' + json.dumps(variable.identifier, ensure_ascii=False) +
            ',"family":' + json.dumps(variable.family, ensure_ascii=False) +
            ',"domain":' + json.dumps(variable.domain, ensure_ascii=False) +
            ',"lower_bound":' + str(variable.lower_bound) +
            ',"upper_bound":' + upper + '}'
        )
    constraints = []
    for constraint in sorted(model.constraints.values(), key=lambda item: item.identifier):
        coefficients = ",".join(
            json.dumps(key, ensure_ascii=False) + ":" + str(value)
            for key, value in sorted(constraint.coefficients.items())
        )
        constraints.append(
            '{"identifier":' + json.dumps(constraint.identifier, ensure_ascii=False) +
            ',"family":' + json.dumps(constraint.family, ensure_ascii=False) +
            ',"coefficients":{' + coefficients + '}' +
            ',"sense":' + json.dumps(constraint.sense, ensure_ascii=False) +
            ',"rhs":' + str(constraint.rhs) + '}'
        )
    objective_coefficients = ",".join(
        json.dumps(key, ensure_ascii=False) + ":" + str(value)
        for key, value in sorted(model.objective.coefficients.items())
    )
    return (
        '{"formulation":' + json.dumps(model.formulation, ensure_ascii=False) +
        ',"instance_identity":' + json.dumps(model.instance_identity, ensure_ascii=False) +
        ',"source_sha256":' + json.dumps(model.source_sha256, ensure_ascii=False) +
        ',"specification_version":' + json.dumps(model.specification_version, ensure_ascii=False) +
        ',"variables":[' + ",".join(variables) + ']' +
        ',"constraints":[' + ",".join(constraints) + ']' +
        ',"objective":{"sense":' + json.dumps(model.objective.sense, ensure_ascii=False) +
        ',"coefficients":{' + objective_coefficients + '}' +
        ',"constant":' + str(model.objective.constant) + '}}'
    )


class NativeOfficialInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not NATIVE_SOLVER:
            raise RuntimeError("native scip_p1b_solver executable argument is required")
        cls.native_solver = NATIVE_SOLVER

    def run_native(self, path, *options):
        return subprocess.run(
            [self.native_solver, "--official-input", str(path), *options],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def reference(self, path):
        raw = path.read_bytes()
        instance = read_instance(path)
        targets = set(rasterize(instance.region_to_cover).cells())
        cutter = rasterize_ring(instance.cutter).translated(
            -instance.cutter_center[0], -instance.cutter_center[1]
        )
        offsets = set(cutter.cells())
        return instance, raw, targets, offsets

    def test_official_fixtures_match_typed_python_geometry_and_model(self):
        for path in FIXTURES:
            with self.subTest(fixture=path.name):
                instance, raw, targets, offsets = self.reference(path)
                expected = {
                    "content_type": instance.content_type,
                    "instance_uid": instance.instance_uid,
                    "region_to_cover": {
                        "outer_boundary": ring_snapshot(
                            instance.region_to_cover.outer_boundary
                        ),
                        "inner_boundaries": [
                            ring_snapshot(ring)
                            for ring in instance.region_to_cover.inner_boundaries
                        ],
                    },
                    "cutter": ring_snapshot(instance.cutter),
                    "cutter_center": list(instance.cutter_center),
                    "number_of_cutters": instance.number_of_cutters,
                    "raw_input_sha256": hashlib.sha256(raw).hexdigest(),
                    "target_cells": points_row_major(targets),
                    "cutter_offsets": points_row_major(offsets),
                }

                snapshot = self.run_native(path, "--export-instance-only")
                self.assertEqual(snapshot.returncode, 0, snapshot.stderr)
                self.assertEqual(json.loads(snapshot.stdout), expected)
                repeated_snapshot = self.run_native(path, "--export-instance-only")
                self.assertEqual(repeated_snapshot.returncode, 0,
                                 repeated_snapshot.stderr)
                self.assertEqual(repeated_snapshot.stdout, snapshot.stdout)

                python_instance = RootedFlowInstance(
                    instance.instance_uid,
                    expected["raw_input_sha256"],
                    instance.number_of_cutters,
                    frozenset(targets),
                    frozenset(offsets),
                )
                python_model = build_general_integer(python_instance)
                native_model_result = self.run_native(path, "--export-only")
                self.assertEqual(native_model_result.returncode, 0,
                                 native_model_result.stderr)
                native_model = json.loads(native_model_result.stdout)
                python_variables = {
                    item.identifier: item
                    for item in python_model.variables.values()
                }
                native_variables = {
                    item["identifier"]: item
                    for item in native_model["variables"]
                }
                self.assertEqual(set(python_variables), set(native_variables))
                for identifier, variable in python_variables.items():
                    native = native_variables[identifier]
                    self.assertEqual(variable.family, native["family"])
                    self.assertEqual(variable.domain, native["domain"])
                    self.assertEqual(variable.lower_bound, native["lower_bound"])
                    self.assertEqual(variable.upper_bound, native["upper_bound"])

                python_constraints = {
                    item.identifier: item
                    for item in python_model.constraints.values()
                }
                native_constraints = {
                    item["identifier"]: item
                    for item in native_model["constraints"]
                }
                self.assertEqual(set(python_constraints), set(native_constraints))
                for identifier, constraint in python_constraints.items():
                    native = native_constraints[identifier]
                    self.assertEqual(constraint.family, native["family"])
                    self.assertEqual(dict(constraint.coefficients),
                                     native["coefficients"])
                    self.assertEqual(constraint.sense, native["sense"])
                    self.assertEqual(constraint.rhs, native["rhs"])
                self.assertEqual(python_model.objective.sense,
                                 native_model["objective"]["sense"])
                self.assertEqual(python_model.objective.constant,
                                 native_model["objective"]["constant"])
                self.assertEqual(dict(python_model.objective.coefficients),
                                 native_model["objective"]["coefficients"])
                python_fingerprint = hashlib.sha256(
                    canonical_cpp_string(python_model).encode("utf-8")
                ).hexdigest()
                native_fingerprint = hashlib.sha256(
                    json.dumps(native_model, ensure_ascii=False,
                               separators=(",", ":")).encode("utf-8")
                ).hexdigest()
                self.assertEqual(python_fingerprint, native_fingerprint)

    def test_native_json_coercion_duplicate_keys_defaults_and_unicode(self):
        source = FIXTURES[1].read_text()
        variants = (
            (
                source.replace('"content_type": "CGSHOP2027_Instance",', "", 1),
                "tiny-square",
                [0, 0],
                1,
            ),
            (
                source.replace(
                    '"instance_uid": "tiny-square"',
                    '"instance_uid": "first", "instance_uid": "last"',
                    1,
                ),
                "last",
                [0, 0],
                1,
            ),
            (
                source.replace('"tiny-square"', '"\\u00e9\\ud83d\\ude00"', 1),
                "é😀",
                [0, 0],
                1,
            ),
            (
                source.replace('"cutter_center": [0, 0]',
                               '"cutter_center": [1.0, "0"]', 1),
                "tiny-square",
                [1, 0],
                1,
            ),
            (
                source.replace('"cutter_center": [0, 0]',
                               '"cutter_center": [1e-9999, 0]', 1),
                "tiny-square",
                [0, 0],
                1,
            ),
            (
                source.replace('"number_of_cutters": 1',
                               '"number_of_cutters": true', 1),
                "tiny-square",
                [0, 0],
                1,
            ),
            (
                source.replace('"number_of_cutters": 1',
                               '"number_of_cutters": "1_0"', 1),
                "tiny-square",
                [0, 0],
                10,
            ),
            (
                source.replace('"number_of_cutters": 1',
                               '"number_of_cutters": "1_0.0"', 1),
                "tiny-square",
                [0, 0],
                10,
            ),
            (
                source.replace('"number_of_cutters": 1',
                               '"number_of_cutters": "1.0"', 1),
                "tiny-square",
                [0, 0],
                1,
            ),
        )
        with tempfile.TemporaryDirectory() as directory:
            for index, (text, uid, center, cutters) in enumerate(variants):
                path = Path(directory) / f"valid-{index}.json"
                path.write_text(text)
                with self.subTest(variant=index):
                    result = self.run_native(path, "--export-instance-only")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    snapshot = json.loads(result.stdout)
                    reference = read_instance(path)
                    self.assertEqual(snapshot["instance_uid"], uid)
                    self.assertEqual(snapshot["cutter_center"], center)
                    self.assertEqual(snapshot["number_of_cutters"], cutters)
                    self.assertEqual(reference.instance_uid, uid)
                    self.assertEqual(list(reference.cutter_center), center)
                    self.assertEqual(reference.number_of_cutters, cutters)
                    self.assertEqual(
                        snapshot["raw_input_sha256"],
                        hashlib.sha256(path.read_bytes()).hexdigest(),
                    )

    def test_irregular_polygon_and_cutter_rasterization_match_pyutils(self):
        document = {
            "content_type": "CGSHOP2027_Instance",
            "instance_uid": "irregular-with-hole",
            "region_to_cover": {
                "outer_boundary": {
                    "x": [0, 6, 6, 4, 4, 0],
                    "y": [0, 0, 2, 2, 6, 6],
                },
                "inner_boundaries": [
                    {"x": [1, 1, 2, 2], "y": [3, 4, 4, 3]},
                ],
            },
            "cutter": {
                "x": [0, 3, 3, 1, 1, 0],
                "y": [0, 0, 1, 1, 3, 3],
            },
            "cutter_center": [0, 0],
            "number_of_cutters": 2,
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "irregular.json"
            path.write_text(json.dumps(document, separators=(",", ":")))
            instance, raw, targets, offsets = self.reference(path)
            result = self.run_native(path, "--export-instance-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        snapshot = json.loads(result.stdout)
        self.assertEqual(snapshot["target_cells"], points_row_major(targets))
        self.assertEqual(snapshot["cutter_offsets"], points_row_major(offsets))
        self.assertEqual(snapshot["instance_uid"], instance.instance_uid)
        self.assertEqual(snapshot["raw_input_sha256"], hashlib.sha256(raw).hexdigest())

    def test_uid_json_escaping_survives_native_exports(self):
        document = json.loads(FIXTURES[0].read_text())
        uid = 'quoted" value\\with\nnewline'
        document["instance_uid"] = uid
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "escaped-uid.json"
            path.write_text(json.dumps(document))
            snapshot_result = self.run_native(path, "--export-instance-only")
            model_result = self.run_native(path, "--export-only")
        self.assertEqual(snapshot_result.returncode, 0, snapshot_result.stderr)
        self.assertEqual(model_result.returncode, 0, model_result.stderr)
        self.assertEqual(json.loads(snapshot_result.stdout)["instance_uid"], uid)
        self.assertEqual(json.loads(model_result.stdout)["instance_identity"], uid)

    def test_existing_official_invalid_fixtures_are_rejected(self):
        invalid_fixtures = (
            "invalid/invalid-content-type.json",
            "invalid/malformed.json",
            "invalid/missing-inner-boundaries.instance.json",
            "invalid/self-intersecting.instance.json",
            "invalid/overlapping-holes.instance.json",
            "invalid/fractional-coordinate.instance.json",
        )
        for fixture in invalid_fixtures:
            path = ROOT / "tests/fixtures" / fixture
            with self.subTest(fixture=fixture):
                with self.assertRaises(Exception):
                    read_instance(path)
                result = self.run_native(path, "--export-instance-only")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertRegex(
                    result.stderr,
                    r"\[(schema|malformed-json|numeric|geometry|canonicalization)\]",
                )

    def test_unknown_fields_are_ignored_and_empty_uid_is_valid(self):
        source = json.loads(FIXTURES[0].read_text())
        source["instance_uid"] = ""
        source["future_metadata"] = {"unrecognized": [1, 2, 3]}
        source["region_to_cover"]["future_field"] = "ignored"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "unknown-fields.json"
            path.write_text(json.dumps(source))
            result = self.run_native(path, "--export-instance-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        snapshot = json.loads(result.stdout)
        self.assertEqual(snapshot["instance_uid"], "")
        self.assertNotIn("future_metadata", snapshot)

    def test_schema_errors_have_deterministic_categories_and_field_context(self):
        source = FIXTURES[1].read_text()
        cases = (
            ("empty", "", "[empty-input]"),
            ("malformed", '{"instance_uid":', "[malformed-json]"),
            ("missing", source.replace('"cutter": {', '"not_cutter": {', 1),
             "[schema]: missing required field cutter"),
            ("wrong-type", source.replace('"instance_uid": "tiny-square"',
                                          '"instance_uid": []', 1),
             "[schema]: instance_uid must be a string"),
            ("array-dimension", source.replace('"y": [0, 0, 2, 2]',
                                                '"y": [0, 0, 2]', 1),
             "[geometry]: region_to_cover.outer_boundary.x and region_to_cover.outer_boundary.y must have the same length"),
            ("fractional", source.replace('"cutter_center": [0, 0]',
                                          '"cutter_center": [0.5, 0]', 1),
             "[numeric]: cutter_center[0]"),
            ("center-outside", source.replace('"cutter_center": [0, 0]',
                                               '"cutter_center": [10, 10]', 1),
             "[geometry]: cutter_center must be within or on the cutter"),
            ("zero-count", source.replace('"number_of_cutters": 1',
                                          '"number_of_cutters": 0', 1),
             "[schema]: number_of_cutters must be a positive integer"),
            ("invalid-string-underscore",
             source.replace('"number_of_cutters": 1',
                            '"number_of_cutters": "1__0"', 1),
             "[numeric]: number_of_cutters"),
            ("invalid-string-fraction-underscore",
             source.replace('"number_of_cutters": 1',
                            '"number_of_cutters": "1.0_0"', 1),
             "[numeric]: number_of_cutters"),
            ("string-exponent",
             source.replace('"number_of_cutters": 1',
                            '"number_of_cutters": "1e0"', 1),
             "[numeric]: number_of_cutters"),
            ("string-leading-dot",
             source.replace('"number_of_cutters": 1',
                            '"number_of_cutters": ".0"', 1),
             "[numeric]: number_of_cutters"),
            ("string-trailing-dot",
             source.replace('"number_of_cutters": 1',
                            '"number_of_cutters": "1."', 1),
             "[numeric]: number_of_cutters"),
            ("nonfinite-exponent", source.replace('"number_of_cutters": 1',
                                                   '"number_of_cutters": 1e999', 1),
             "[numeric]: number_of_cutters"),
            ("subnormal-fraction", source.replace('"cutter_center": [0, 0]',
                                                  '"cutter_center": [5e-324, 0]', 1),
             "[numeric]: cutter_center[0]"),
            ("nan", source.replace('"number_of_cutters": 1',
                                   '"number_of_cutters": NaN', 1),
             "[malformed-json]"),
            ("duplicate-point", source.replace('"x": [0, 2, 2, 0]',
                                                '"x": [0, 2, 2, 0, 0]', 1)
             .replace('"y": [0, 0, 2, 2]',
                      '"y": [0, 0, 2, 2, 0]', 1),
             "[geometry]: region_to_cover.outer_boundary contains a duplicate point"),
            ("bad-content", source.replace('"content_type": "CGSHOP2027_Instance"',
                                           '"content_type": "wrong"', 1),
             "[schema]: unsupported content_type"),
            ("native-range", source.replace('"x": [0, 2, 2, 0]',
                                             '"x": [9223372036854775808, 9223372036854779904, 9223372036854779904, 9223372036854775808]',
                                             1),
             "[canonicalization]: region_to_cover raster cell is outside"),
            ("count-range", source.replace('"number_of_cutters": 1',
                                           '"number_of_cutters": 2147483648', 1),
             "[canonicalization]: number_of_cutters is outside"),
        )
        with tempfile.TemporaryDirectory() as directory:
            for name, text, expected_error in cases:
                path = Path(directory) / f"{name}.json"
                path.write_text(text)
                with self.subTest(case=name):
                    if name in {"native-range", "count-range"}:
                        self.assertIsNotNone(read_instance(path))
                    result = self.run_native(path, "--export-instance-only")
                    self.assertEqual(result.returncode, 2)
                    self.assertIn(path.name, result.stderr)
                    self.assertIn(expected_error, result.stderr)
                    self.assertLessEqual(len(result.stderr), 2048)

            missing_path = Path(directory) / "does-not-exist.json"
            result = self.run_native(missing_path, "--export-instance-only")
            self.assertEqual(result.returncode, 2)
            self.assertIn("[file-access]", result.stderr)
            self.assertIn(missing_path.name, result.stderr)

    def test_empty_uid_is_preserved_in_native_model(self):
        raw = FIXTURES[0].read_text().replace('"instance_uid": "tiny-single"',
                                             '"instance_uid": ""', 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty-uid.json"
            path.write_text(raw)
            instance, raw_bytes, targets, offsets = self.reference(path)
            result = self.run_native(path, "--export-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        native_model = json.loads(result.stdout)
        python_instance = RootedFlowInstance(
            instance.instance_uid,
            hashlib.sha256(raw_bytes).hexdigest(),
            instance.number_of_cutters,
            frozenset(targets),
            frozenset(offsets),
            allow_empty_identity=True,
        )
        python_model = build_general_integer(python_instance)
        self.assertEqual(native_model["instance_identity"], "")
        self.assertEqual(
            hashlib.sha256(canonical_cpp_string(python_model).encode("utf-8")).hexdigest(),
            hashlib.sha256(
                json.dumps(native_model, ensure_ascii=False,
                           separators=(",", ":")).encode("utf-8")
            ).hexdigest(),
        )
        with self.assertRaisesRegex(ValueError, "nonempty string"):
            RootedFlowInstance(
                "", hashlib.sha256(raw_bytes).hexdigest(), 1,
                frozenset(targets), frozenset(offsets),
            )
        legacy_mode = subprocess.run(
            [
                self.native_solver,
                "--targets", "0,0",
                "--cutters", "0,0",
                "--instance-name", "",
                "--export-only",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(legacy_mode.returncode, 2)
        self.assertIn("instance identity must not be empty", legacy_mode.stderr)


if __name__ == "__main__":
    unittest.main()
