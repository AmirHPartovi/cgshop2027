#!/usr/bin/env python3
"""Differentially test accepted Python assignments through native decode/output."""

import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cgshop2027_pyutils.grid import rasterize, rasterize_ring
from cgshop2027_pyutils.io import read_instance, read_solution
from cgshop2027_pyutils.schemas import CGSHOP2027Solution, CutterTour
from cgshop2027_pyutils.verify import check_for_errors
from tools.rooted_flow import (
    NormalizationPolicy,
    RootedFlowInstance,
    UnitGraph,
    accepted_assignment_document,
    build_general_integer,
    decode_assignment,
    normalize_assignment,
)


FIXTURES = {
    "stationary": ROOT / "tests/fixtures/instances/tiny-single.instance.json",
    "cycle": ROOT / "tests/fixtures/instances/tiny-square.instance.json",
    "multicutter": ROOT / "tests/fixtures/instances/tiny-hole-multicutter.instance.json",
}

NATIVE_SOLVER = sys.argv.pop() if len(sys.argv) > 1 else None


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


def fixture_instance(path):
    raw = path.read_bytes()
    official = read_instance(io.BytesIO(raw))
    targets = frozenset(rasterize(official.region_to_cover).cells())
    cx, cy = official.cutter_center
    offsets = frozenset(
        rasterize_ring(official.cutter).translated(-cx, -cy).cells()
    )
    instance = RootedFlowInstance(
        official.instance_uid,
        hashlib.sha256(raw).hexdigest(),
        official.number_of_cutters,
        targets,
        offsets,
    )
    return official, instance, UnitGraph.from_instance(instance)


def tree_assignment(model, graph, robot, values):
    root = graph.vertices[0]
    parent = {root: None}
    order = [root]
    for vertex in order:
        for arc in graph.outgoing(vertex):
            neighbor = arc.head
            if neighbor not in parent:
                parent[neighbor] = vertex
                order.append(neighbor)
    if len(order) != len(graph.vertices):
        raise AssertionError("useful-center grid must be connected")

    children = {vertex: [] for vertex in graph.vertices}
    for child, predecessor in parent.items():
        if predecessor is not None:
            children[predecessor].append(child)
    subtree_size = {vertex: 1 for vertex in graph.vertices}
    for vertex in reversed(order[1:]):
        subtree_size[parent[vertex]] += subtree_size[vertex]

    for vertex in graph.vertices:
        values[f"y_{robot}_{vertex[0]}_{vertex[1]}"] = 1
        values[f"r_{robot}_{vertex[0]}_{vertex[1]}"] = int(vertex == root)
    values[f"S_{robot}"] = len(graph.vertices)
    values[f"s_{robot}_{root[0]}_{root[1]}"] = len(graph.vertices)

    arc_values = {}
    for child, predecessor in parent.items():
        if predecessor is None:
            continue
        arc_values[(predecessor, child)] = 1
        arc_values[(child, predecessor)] = 1
        values[
            f"f_{robot}_{predecessor[0]}_{predecessor[1]}__{child[0]}_{child[1]}"
        ] = subtree_size[child]
    for tail, head in arc_values:
        key = f"{tail[0]}_{tail[1]}__{head[0]}_{head[1]}"
        values[f"w_{robot}_{key}"] = 1
        values[f"x_{robot}_{key}"] = 1
    return 2 * (len(graph.vertices) - 1)


def valid_assignment(model, graph, instance, case):
    values = {variable_id: 0 for variable_id in model.variables}
    if case == "stationary":
        root = graph.vertices[0]
        values[f"y_0_{root[0]}_{root[1]}"] = 1
        values[f"r_0_{root[0]}_{root[1]}"] = 1
        values["S_0"] = 1
        values[f"s_0_{root[0]}_{root[1]}"] = 1
        values["L"] = 0
        return values
    if case == "cycle":
        cycle = ((0, 0), (1, 0), (1, 1), (0, 1), (0, 0))
        visited = set(cycle)
        for vertex in graph.vertices:
            values[f"y_0_{vertex[0]}_{vertex[1]}"] = int(vertex in visited)
            values[f"r_0_{vertex[0]}_{vertex[1]}"] = int(vertex == (0, 0))
        values["S_0"] = 4
        values["s_0_0_0"] = 4
        for bit, (tail, head) in enumerate(zip(cycle, cycle[1:])):
            key = f"{tail[0]}_{tail[1]}__{head[0]}_{head[1]}"
            values[f"w_0_{key}"] = 1
            values[f"x_0_{key}"] = 1
            if bit < 3:
                values[f"f_0_{key}"] = 3 - bit
        values["L"] = 4
        return values

    route_length = tree_assignment(model, graph, 0, values)
    for robot in range(1, instance.robots):
        other_length = tree_assignment(model, graph, robot, values)
        if other_length != route_length:
            raise AssertionError("identical tree routes must have equal length")
    values["L"] = route_length
    return values


def solution_from_python(instance, decoded):
    tours = []
    for tour in decoded.tours:
        points = tour.points[:-1] if len(tour.points) > 1 else tour.points
        tours.append(CutterTour(x=[p[0] for p in points],
                                y=[p[1] for p in points]))
    return CGSHOP2027Solution(instance_uid=instance.instance_identity, tours=tours)


class NativeDecodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not NATIVE_SOLVER:
            raise RuntimeError("native scip_p1b_solver executable argument is required")
        cls.native_solver = NATIVE_SOLVER

    def invoke(self, input_path, envelope_path, output_path):
        return subprocess.run(
            [
                self.native_solver,
                "--official-input", str(input_path),
                "--accepted-assignment", str(envelope_path),
                "--output", str(output_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def prepare(self, case):
        input_path = FIXTURES[case]
        official, instance, graph = fixture_instance(input_path)
        model = build_general_integer(instance)
        raw = valid_assignment(model, graph, instance, case)
        policy = NormalizationPolicy(solver_feasibility_tolerance=0.0)
        normalized = normalize_assignment(
            model, raw, solver_objective=raw["L"], policy=policy
        )
        self.assertEqual(normalized.status, "ACCEPTED", normalized.errors)
        decoded = decode_assignment(
            model,
            normalized.assignment,
            instance,
            feasibility_tolerance=policy.solver_feasibility_tolerance,
            objective_tolerance=policy.objective_tolerance,
        )
        fingerprint = hashlib.sha256(
            canonical_cpp_string(model).encode("utf-8")
        ).hexdigest()
        document = accepted_assignment_document(
            model, normalized, policy, fingerprint
        )
        return input_path, official, instance, model, graph, policy, raw, normalized, decoded, document

    def test_native_matches_python_decode_serialization_and_official_verifier(self):
        for case in ("stationary", "cycle", "multicutter"):
            with self.subTest(case=case):
                prepared = self.prepare(case)
                input_path, official, instance, _, _, _, _, _, decoded, document = prepared
                with tempfile.TemporaryDirectory(prefix="cgshop-native-decode-") as directory:
                    envelope_path = Path(directory) / "accepted.json"
                    output_path = Path(directory) / "native-solution.json"
                    envelope_path.write_text(
                        json.dumps(document, sort_keys=True, separators=(",", ":"),
                                   allow_nan=False),
                        encoding="utf-8",
                    )
                    result = self.invoke(input_path, envelope_path, output_path)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    diagnostic = json.loads(result.stdout)
                    self.assertEqual(diagnostic["status"], "DECODED")
                    self.assertEqual(diagnostic["normalization_status"], "ACCEPTED")
                    self.assertEqual(diagnostic["instance_identity"], decoded.instance_identity)
                    self.assertEqual(diagnostic["source_sha256"], decoded.source_sha256)
                    self.assertEqual(diagnostic["objective"], decoded.objective)
                    native_tours = diagnostic["tours"]
                    self.assertEqual(len(native_tours), len(decoded.tours))
                    for native_tour, python_tour in zip(native_tours, decoded.tours):
                        self.assertEqual(native_tour["robot"], python_tour.robot)
                        self.assertEqual(native_tour["points"],
                                         [list(point) for point in python_tour.points])
                        self.assertEqual(native_tour["length"], python_tour.length)

                    native_solution = read_solution(output_path)
                    python_solution = solution_from_python(instance, decoded)
                    self.assertEqual(native_solution.model_dump(mode="json"),
                                     python_solution.model_dump(mode="json"))
                    self.assertEqual(check_for_errors(official, native_solution), [])
                    self.assertEqual(native_solution.max_tour_length, decoded.objective)
                    python_output_path = Path(directory) / "python-solution.json"
                    python_output_path.write_text(
                        python_solution.model_dump_json() + "\n", encoding="utf-8"
                    )
                    for output_label, candidate_path in (
                        ("native", output_path),
                        ("Python", python_output_path),
                    ):
                        official_check = subprocess.run(
                            [
                                sys.executable,
                                str(ROOT / "scripts/validate.py"),
                                str(input_path),
                                str(candidate_path),
                            ],
                            stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,
                            text=True,
                        )
                        self.assertEqual(
                            official_check.returncode,
                            0,
                            f"{output_label} official verifier: {official_check.stderr}",
                        )

                    second_output = Path(directory) / "native-solution-repeat.json"
                    repeated = self.invoke(input_path, envelope_path, second_output)
                    self.assertEqual(repeated.returncode, 0, repeated.stderr)
                    self.assertEqual(output_path.read_bytes(), second_output.read_bytes())

    def test_native_rejects_bad_provenance_status_and_incomplete_assignments(self):
        input_path, _, _, _, _, _, _, _, _, valid_document = self.prepare("cycle")
        variants = []
        for field, value in (
            ("model_fingerprint", "0" * 64),
            ("instance_identity", "wrong-instance"),
            ("source_sha256", "0" * 64),
        ):
            changed = json.loads(json.dumps(valid_document))
            changed[field] = value
            variants.append(changed)
        changed = json.loads(json.dumps(valid_document))
        changed["normalization"]["status"] = "REJECTED"
        variants.append(changed)
        changed = json.loads(json.dumps(valid_document))
        changed["normalization"]["status"] = "INDETERMINATE"
        variants.append(changed)
        changed = json.loads(json.dumps(valid_document))
        changed["normalization"]["assignment"].pop(next(iter(
            changed["normalization"]["assignment"]
        )))
        variants.append(changed)
        changed = json.loads(json.dumps(valid_document))
        changed["normalization"]["assignment"]["unknown_variable"] = 0
        variants.append(changed)
        changed = json.loads(json.dumps(valid_document))
        continuous_id = next(
            variable.identifier
            for variable in self.prepare("cycle")[3].variables.values()
            if variable.domain == "continuous"
        )
        changed["normalization"]["assignment"][continuous_id] = int(
            changed["normalization"]["assignment"][continuous_id]
        )
        variants.append(changed)

        with tempfile.TemporaryDirectory(prefix="cgshop-native-invalid-") as directory:
            for index, document in enumerate(variants):
                with self.subTest(variant=index):
                    envelope_path = Path(directory) / f"bad-{index}.json"
                    output_path = Path(directory) / f"solution-{index}.json"
                    envelope_path.write_text(json.dumps(document), encoding="utf-8")
                    result = self.invoke(input_path, envelope_path, output_path)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(output_path.exists())

    def test_rejected_normalization_cannot_create_an_accepted_envelope(self):
        _, _, _, model, graph, policy, raw, _, _, _ = self.prepare("cycle")
        invalid = dict(raw)
        invalid["y_0_0_0"] = 0
        rejected = normalize_assignment(model, invalid, policy=policy)
        self.assertEqual(rejected.status, "REJECTED")
        with self.assertRaises(ValueError):
            accepted_assignment_document(
                model, rejected, policy, "1" * 64
            )

        incomplete = dict(raw)
        incomplete.pop(next(iter(incomplete)))
        indeterminate = normalize_assignment(model, incomplete, policy=policy)
        self.assertEqual(indeterminate.status, "INDETERMINATE")
        with self.assertRaises(ValueError):
            accepted_assignment_document(
                model, indeterminate, policy, "1" * 64
            )

    def test_accepted_envelope_preserves_normalized_continuous_types(self):
        _, _, _, model, _, policy, _, normalized, _, _ = self.prepare("cycle")
        assignment = dict(normalized.assignment)
        continuous_id = next(
            variable.identifier
            for variable in model.variables.values()
            if variable.domain == "continuous"
        )
        assignment[continuous_id] = int(assignment[continuous_id])
        altered = replace(normalized, assignment=assignment)
        with self.assertRaisesRegex(ValueError, "must retain its float type"):
            accepted_assignment_document(model, altered, policy, "1" * 64)

    def test_invalid_assignment_does_not_publish_or_overwrite_output(self):
        input_path, _, _, _, _, _, _, _, _, valid_document = self.prepare("cycle")
        invalid = json.loads(json.dumps(valid_document))
        invalid["normalization"]["assignment"]["r_0_0_0"] = 0
        with tempfile.TemporaryDirectory(prefix="cgshop-native-write-") as directory:
            envelope_path = Path(directory) / "invalid.json"
            output_path = Path(directory) / "must-not-exist.json"
            envelope_path.write_text(json.dumps(invalid), encoding="utf-8")
            result = self.invoke(input_path, envelope_path, output_path)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(output_path.exists())

            existing_path = Path(directory) / "existing.json"
            existing_path.write_text("sentinel", encoding="utf-8")
            valid_envelope_path = Path(directory) / "valid.json"
            valid_envelope_path.write_text(
                json.dumps(valid_document), encoding="utf-8"
            )
            result = self.invoke(input_path, valid_envelope_path, existing_path)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(existing_path.read_text(encoding="utf-8"), "sentinel")


if __name__ == "__main__":
    unittest.main()
