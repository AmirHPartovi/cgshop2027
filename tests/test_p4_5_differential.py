#!/usr/bin/env python3
"""P4.5 broader parser and P1B structural differential tests."""

import hashlib
import io
import json
import random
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

NATIVE_SOLVER = sys.argv.pop() if len(sys.argv) > 1 else None


OFFICIAL_FIXTURES = (
    ROOT / "tests/fixtures/instances/tiny-single.instance.json",
    ROOT / "tests/fixtures/instances/tiny-square.instance.json",
    ROOT / "tests/fixtures/instances/tiny-hole-multicutter.instance.json",
)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def native_export(solver, argv):
    return subprocess.run(
        [solver, "--export-only", *argv],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
        timeout=30,
    )


def model_fingerprint_native(native_model):
    canonical = json.dumps(native_model, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compare_models(python_model, native_model):
    python_semantic = json.loads(python_model.canonical_json())
    for field in (
        "formulation",
        "instance_identity",
        "source_sha256",
        "specification_version",
    ):
        if python_semantic[field] != native_model[field]:
            return False, f"model field mismatch: {field}"
    python_objective = python_semantic["objective"]
    native_objective = native_model["objective"]
    if (
        python_objective["sense"] != native_objective["sense"]
        or python_objective["constant"] != native_objective["constant"]
        or python_objective["coefficients"] != native_objective["coefficients"]
    ):
        return False, "objective mismatch"
    python_variables = {item["identifier"]: item for item in python_semantic["variables"]}
    native_variables = {item["identifier"]: item for item in native_model["variables"]}
    if set(python_variables) != set(native_variables):
        return False, "variable mismatch"
    for variable_id in python_variables:
        python_variable = python_variables[variable_id]
        native_variable = native_variables[variable_id]
        for field in ("family", "domain", "lower_bound", "upper_bound"):
            if python_variable[field] != native_variable[field]:
                return False, f"variable mismatch: {variable_id}.{field}"
    python_constraints = {
        item["identifier"]: item for item in python_semantic["constraints"]
    }
    native_constraints = {
        item["identifier"]: item for item in native_model["constraints"]
    }
    if set(python_constraints) != set(native_constraints):
        return False, "constraint mismatch"
    for constraint_id in python_constraints:
        python_constraint = python_constraints[constraint_id]
        native_constraint = native_constraints[constraint_id]
        for field in ("family", "sense", "rhs", "coefficients"):
            if python_constraint[field] != native_constraint[field]:
                return False, f"constraint mismatch: {constraint_id}.{field}"
    python_fingerprint = hashlib.sha256(
        canonical_cpp_string(python_model).encode("utf-8")
    ).hexdigest()
    native_fingerprint = model_fingerprint_native(native_model)
    if python_fingerprint != native_fingerprint:
        return False, "model fingerprint mismatch"
    return True, ""


class P45DifferentialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not NATIVE_SOLVER:
            raise RuntimeError("native scip_p1b_solver executable argument is required")
        cls.native_solver = NATIVE_SOLVER

    def test_official_parser_and_p1b_parity(self):
        for fixture in OFFICIAL_FIXTURES:
            with self.subTest(fixture=fixture.name):
                raw = fixture.read_bytes()
                official = read_instance(io.BytesIO(raw))
                targets = frozenset(rasterize(official.region_to_cover).cells())
                cx, cy = official.cutter_center
                offsets = frozenset(
                    rasterize_ring(official.cutter).translated(-cx, -cy).cells()
                )
                python_instance = RootedFlowInstance(
                    official.instance_uid,
                    hashlib.sha256(raw).hexdigest(),
                    official.number_of_cutters,
                    targets,
                    offsets,
                )
                python_model = build_general_integer(python_instance)

                result = native_export(
                    self.native_solver,
                    ["--official-input", str(fixture)],
                )
                native_model = json.loads(result.stdout)
                matched, mismatch = compare_models(python_model, native_model)
                self.assertTrue(
                    matched,
                    f"{fixture.name}: {mismatch}",
                )
                self.assertEqual(
                    native_model["instance_identity"],
                    official.instance_uid,
                )
                self.assertEqual(
                    native_model["source_sha256"],
                    hashlib.sha256(raw).hexdigest(),
                )

    def test_generated_synthetic_model_matrix(self):
        rng = random.Random(20261130)
        for seed in range(50):
            width = rng.randint(2, 7)
            height = rng.randint(2, 7)
            all_points = [
                (x, y)
                for y in range(height)
                for x in range(width)
            ]
            keep = max(1, int(len(all_points) * rng.uniform(0.35, 0.85)))
            targets = frozenset(rng.sample(all_points, keep))
            cutter_choices = rng.sample(all_points, rng.randint(1, min(5, len(all_points))))
            cutters = frozenset(cutter_choices)
            robots = rng.randint(1, 3)
            identity = f"p45-generated-{seed:03d}"
            source_sha = "0" * 64
            python_instance = RootedFlowInstance(
                identity,
                source_sha,
                robots,
                targets,
                cutters,
            )
            python_model = build_general_integer(python_instance)

            target_text = ";".join(
                f"{x},{y}" for x, y in sorted(targets)
            )
            cutter_text = ";".join(
                f"{x},{y}" for x, y in sorted(cutters)
            )
            result = native_export(
                self.native_solver,
                [
                    "--instance-name",
                    identity,
                    "--source-sha256",
                    source_sha,
                    "--robots",
                    str(robots),
                    "--targets",
                    target_text,
                    "--cutters",
                    cutter_text,
                ],
            )
            native_model = json.loads(result.stdout)
            matched, mismatch = compare_models(python_model, native_model)
            self.assertTrue(
                matched,
                f"seed {seed}: {mismatch}",
            )

    def test_safe_official_solver_end_to_end_subset(self):
        from test_native_pipeline import NativePipelineTests

        for fixture in OFFICIAL_FIXTURES:
            with self.subTest(fixture=fixture.name):
                with tempfile.TemporaryDirectory(prefix="cgshop-p4-5-e2e-") as directory:
                    work = Path(directory)
                    output = work / "solution.json"
                    result = subprocess.run(
                        [
                            sys.executable,
                            str(ROOT / "scripts/native_rooted_flow_pipeline.py"),
                            "--instance",
                            str(fixture),
                            "--output",
                            str(output),
                            "--work-dir",
                            str(work / "runs"),
                            "--native-solver",
                            self.native_solver,
                            "--threads",
                            "1",
                            "--solver-process-timeout",
                            "30",
                            "--verify",
                        ],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        timeout=40,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    diagnostic = json.loads(result.stdout)
                    self.assertEqual(diagnostic["status"], "PASS")
                    self.assertEqual(diagnostic["normalization_status"], "ACCEPTED")
                    self.assertEqual(diagnostic["official_verifier_status"], "VALID")
                    self.assertTrue(output.is_file())


if __name__ == "__main__":
    unittest.main()
