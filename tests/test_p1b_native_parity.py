#!/usr/bin/env python3
"""Independent structural parity test for Python and native C++ P1B General-Integer models."""

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.rooted_flow import build_general_integer
from tools.rooted_flow.graph import RootedFlowInstance


FIXTURES = (
    ("tiny-one", {(0, 0)}, {(0, 0)}, 1),
    ("tiny-line-three", {(0, 0), (1, 0), (2, 0)}, {(0, 0)}, 1),
    ("tiny-square-two", {(0, 0), (1, 0), (0, 1), (1, 1)}, {(0, 0)}, 1),
    ("tiny-square-cross-cutter", {(0, 0), (1, 0), (0, 1), (1, 1)},
     {(0, 0), (1, 0), (0, 1)}, 1),
    ("tiny-square-two-robots", {(0, 0), (1, 0), (0, 1), (1, 1)},
     {(0, 0)}, 2),
)

NATIVE_SOLVER = None
if len(sys.argv) > 1:
    NATIVE_SOLVER = sys.argv.pop()


def cxx_points(points):
    return ";".join(f"{x},{y}" for x, y in sorted(points))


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
        coefficients = {
            key: constraint.coefficients[key]
            for key in sorted(constraint.coefficients)
        }
        coefficient_text = ",".join(
            json.dumps(key, ensure_ascii=False) + ":" + str(value)
            for key, value in coefficients.items()
        )
        constraints.append(
            '{"identifier":' + json.dumps(constraint.identifier, ensure_ascii=False) +
            ',"family":' + json.dumps(constraint.family, ensure_ascii=False) +
            ',"coefficients":{' + coefficient_text + '}' +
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


class NativeP1bParityTests(unittest.TestCase):
    def test_python_and_native_general_integer_models_match(self):
        if not NATIVE_SOLVER:
            self.fail("native scip_p1b_solver executable argument is required")
        native_solver = NATIVE_SOLVER

        for name, targets, cutters, robots in FIXTURES:
            with self.subTest(fixture=name):
                sha = "0" * 64
                instance = RootedFlowInstance(
                    name,
                    sha,
                    robots,
                    frozenset(targets),
                    frozenset(cutters),
                )
                python_model = build_general_integer(instance)

                export = subprocess.run(
                    [
                        native_solver,
                        "--export-only",
                        "--instance-name", name,
                        "--source-sha256", sha,
                        "--robots", str(robots),
                        "--targets", cxx_points(targets),
                        "--cutters", cxx_points(cutters),
                    ],
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                native_model = json.loads(export.stdout)

                python_semantic = json.loads(python_model.canonical_json())
                self.assertEqual(python_semantic["formulation"], native_model["formulation"])
                self.assertEqual(python_semantic["instance_identity"], native_model["instance_identity"])
                self.assertEqual(python_semantic["source_sha256"], native_model["source_sha256"])
                self.assertEqual(python_semantic["specification_version"], native_model["specification_version"])

                python_variables = {
                    item["identifier"]: item
                    for item in python_semantic["variables"]
                }
                native_variables = {
                    item["identifier"]: item
                    for item in native_model["variables"]
                }
                self.assertEqual(set(python_variables), set(native_variables),
                                 "variable identifier sets differ")
                for variable_id in sorted(python_variables):
                    with self.subTest(field="variable:" + variable_id):
                        python_variable = python_variables[variable_id]
                        native_variable = native_variables[variable_id]
                        self.assertEqual(python_variable["family"], native_variable["family"])
                        self.assertEqual(python_variable["domain"], native_variable["domain"])
                        self.assertEqual(python_variable["lower_bound"], native_variable["lower_bound"])
                        self.assertEqual(python_variable["upper_bound"], native_variable["upper_bound"])

                python_constraints = {
                    item["identifier"]: item
                    for item in python_semantic["constraints"]
                }
                native_constraints = {
                    item["identifier"]: item
                    for item in native_model["constraints"]
                }
                self.assertEqual(set(python_constraints), set(native_constraints),
                                 "constraint identifier sets differ")
                for constraint_id in sorted(python_constraints):
                    with self.subTest(field="constraint:" + constraint_id):
                        python_constraint = python_constraints[constraint_id]
                        native_constraint = native_constraints[constraint_id]
                        self.assertEqual(python_constraint["family"], native_constraint["family"])
                        self.assertEqual(python_constraint["sense"], native_constraint["sense"])
                        self.assertEqual(python_constraint["rhs"], native_constraint["rhs"])
                        self.assertEqual(python_constraint["coefficients"],
                                         native_constraint["coefficients"])

                self.assertEqual(python_semantic["objective"]["sense"],
                                 native_model["objective"]["sense"])
                self.assertEqual(python_semantic["objective"]["constant"],
                                 native_model["objective"]["constant"])
                self.assertEqual(python_semantic["objective"]["coefficients"],
                                 native_model["objective"]["coefficients"])

                python_canonical = canonical_cpp_string(python_model)
                python_fingerprint = hashlib.sha256(
                    python_canonical.encode("utf-8")
                ).hexdigest()
                native_canonical = json.dumps(native_model, ensure_ascii=False,
                                              separators=(",", ":"))
                native_fingerprint = hashlib.sha256(
                    native_canonical.encode("utf-8")
                ).hexdigest()
                self.assertEqual(python_fingerprint, native_fingerprint)
                print(
                    json.dumps({
                        "fixture": name,
                        "variables": len(python_variables),
                        "constraints": len(python_constraints),
                        "nonzeros": sum(
                            len(item["coefficients"])
                            for item in python_constraints.values()
                        ),
                        "python_sha256": python_fingerprint,
                        "native_sha256": native_fingerprint,
                        "status": "PASS",
                    }, sort_keys=True)
                )


if __name__ == "__main__":
    unittest.main()
