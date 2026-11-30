#!/usr/bin/env python3
"""Integration tests against the installed official CG:SHOP verifier."""

import hashlib
import io
import sys
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cgshop2027_pyutils.grid import rasterize, rasterize_ring  # noqa: E402
from cgshop2027_pyutils.io import read_instance, read_solution  # noqa: E402
from cgshop2027_pyutils.schemas import CGSHOP2027Solution, CutterTour  # noqa: E402
from cgshop2027_pyutils.verify import check_for_errors  # noqa: E402
from tools.rooted_flow import (  # noqa: E402
    AssignmentError,
    DecodedResult,
    DecodedTour,
    RootedFlowInstance,
    UnitGraph,
    build_general_integer,
    decode_assignment,
    official_feasibility_check,
    NormalizationPolicy,
    normalize_assignment,
    verify_decoded_result,
)


INSTANCE_PATH = ROOT / "tests/fixtures/instances/tiny-square.instance.json"


def canonical_rooted_flow_instance(path=INSTANCE_PATH):
    source_bytes = path.read_bytes()
    official = read_instance(io.BytesIO(source_bytes))
    target_cells = frozenset(rasterize(official.region_to_cover).cells())
    center_x, center_y = official.cutter_center
    cutter_offsets = frozenset(
        rasterize_ring(official.cutter)
        .translated(-center_x, -center_y)
        .cells()
    )
    instance = RootedFlowInstance(
        instance_identity=official.instance_uid,
        source_sha256=hashlib.sha256(source_bytes).hexdigest(),
        robots=official.number_of_cutters,
        target_cells=target_cells,
        cutter_offsets=cutter_offsets,
    )
    return official, instance


def valid_assignment_and_model(instance):
    graph = UnitGraph.from_instance(instance)
    model = build_general_integer(instance)
    assignment = {variable_id: 0 for variable_id in model.variables}
    cycle = (
        ((0, 0), (1, 0)),
        ((1, 0), (1, 1)),
        ((1, 1), (0, 1)),
        ((0, 1), (0, 0)),
    )
    visited = {point for arc in cycle for point in arc}
    for vertex in graph.vertices:
        assignment[f"y_0_{vertex[0]}_{vertex[1]}"] = int(vertex in visited)
    assignment["r_0_0_0"] = 1
    assignment["S_0"] = 4
    assignment["s_0_0_0"] = 4
    assignment["L"] = 4
    flow_supply = {cycle[0]: 3, cycle[1]: 2, cycle[2]: 1}
    for arc in graph.arcs:
        key = f"{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"
        if (arc.tail, arc.head) in cycle:
            assignment[f"w_0_{key}"] = 1
            assignment[f"x_0_{key}"] = 1
            assignment[f"f_0_{key}"] = flow_supply.get((arc.tail, arc.head), 0)
    return model, assignment


def valid_decoded_result(instance):
    model, assignment = valid_assignment_and_model(instance)
    return decode_assignment(model, assignment, instance)


class OfficialVerifierBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.official_instance, cls.rooted_instance = canonical_rooted_flow_instance()
        cls.valid_result = valid_decoded_result(cls.rooted_instance)

    def test_valid_decoded_result_is_accepted_and_round_trips_with_official_reader(self):
        local = verify_decoded_result(self.rooted_instance, self.valid_result)
        self.assertEqual(local.status, "VALID")
        result = official_feasibility_check(
            INSTANCE_PATH, self.rooted_instance, self.valid_result
        )
        self.assertEqual(result.status, "VERIFIED")
        self.assertEqual(result.errors, ())
        self.assertEqual(result.canonical_instance_uid, "tiny-square")
        self.assertEqual(result.source_sha256, self.rooted_instance.source_sha256)
        self.assertEqual(result.official_objective, local.objective)
        self.assertEqual(result.local_objective, local.objective)
        self.assertEqual(result.distribution_version, "0.2.0")
        self.assertEqual(result.module_version, "0.1.0")

        tour = self.valid_result.tours[0]
        points = tour.points[:-1]
        solution = CGSHOP2027Solution(
            instance_uid=self.official_instance.instance_uid,
            tours=[
                CutterTour(
                    x=[point[0] for point in points],
                    y=[point[1] for point in points],
                )
            ],
        )
        parsed = read_solution(io.BytesIO(solution.model_dump_json().encode("utf-8")))
        self.assertEqual(check_for_errors(self.official_instance, parsed), [])
        self.assertEqual(parsed.max_tour_length, 4)

    def test_normalized_assignment_passes_local_and_official_verifiers(self):
        model, raw = valid_assignment_and_model(self.rooted_instance)
        policy = NormalizationPolicy(solver_feasibility_tolerance=0.0)
        normalized = normalize_assignment(
            model,
            {variable_id: float(value) for variable_id, value in raw.items()},
            solver_objective=4.0,
            policy=policy,
        )
        self.assertEqual(normalized.status, "ACCEPTED")
        decoded = decode_assignment(
            model,
            normalized.assignment,
            self.rooted_instance,
            feasibility_tolerance=policy.solver_feasibility_tolerance,
            objective_tolerance=policy.objective_tolerance,
        )
        self.assertEqual(verify_decoded_result(self.rooted_instance, decoded).status, "VALID")
        official = official_feasibility_check(
            INSTANCE_PATH,
            self.rooted_instance,
            decoded,
        )
        self.assertEqual(official.status, "VERIFIED")
        self.assertEqual(official.official_objective, decoded.objective)

    def test_rejected_normalization_cannot_reach_official_verification(self):
        model, raw = valid_assignment_and_model(self.rooted_instance)
        raw["y_0_0_0"] = 0.0
        normalized = normalize_assignment(
            model,
            raw,
            policy=NormalizationPolicy(solver_feasibility_tolerance=0.0),
        )
        self.assertEqual(normalized.status, "REJECTED")
        self.assertIsNone(normalized.assignment)
        with self.assertRaises(AssignmentError):
            decode_assignment(model, raw, self.rooted_instance)

    def test_official_checker_rejects_uncovered_targets(self):
        invalid = DecodedResult(
            instance_identity=self.valid_result.instance_identity,
            source_sha256=self.valid_result.source_sha256,
            tours=(
                DecodedTour(
                    0,
                    ((10, 10), (11, 10), (11, 11), (10, 11), (10, 10)),
                    4,
                ),
            ),
            objective=4,
        )
        result = official_feasibility_check(
            INSTANCE_PATH, self.rooted_instance, invalid
        )
        self.assertEqual(result.status, "REJECTED")
        self.assertTrue(any("not covered" in error for error in result.errors))

    def test_official_schema_rejects_non_orthogonal_route(self):
        invalid = DecodedResult(
            instance_identity=self.valid_result.instance_identity,
            source_sha256=self.valid_result.source_sha256,
            tours=(DecodedTour(0, ((0, 0), (2, 2), (0, 0)), 8),),
            objective=8,
        )
        result = official_feasibility_check(
            INSTANCE_PATH, self.rooted_instance, invalid
        )
        self.assertEqual(result.status, "REJECTED")
        self.assertTrue(
            any("not orthogonal" in error for error in result.errors)
        )

    def test_missing_canonical_source_is_indeterminate(self):
        result = official_feasibility_check(
            None, self.rooted_instance, self.valid_result
        )
        self.assertEqual(result.status, "INDETERMINATE")
        self.assertNotEqual(result.status, "VERIFIED")

    def test_uid_and_source_provenance_mismatches_are_indeterminate(self):
        wrong_uid_instance = replace(
            self.rooted_instance, instance_identity="not-the-canonical-uid"
        )
        uid_result = official_feasibility_check(
            INSTANCE_PATH, wrong_uid_instance, self.valid_result
        )
        self.assertEqual(uid_result.status, "INDETERMINATE")
        self.assertTrue(any("UID" in error for error in uid_result.errors))

        wrong_hash_instance = replace(
            self.rooted_instance, source_sha256="1" * 64
        )
        hash_result = official_feasibility_check(
            INSTANCE_PATH, wrong_hash_instance, self.valid_result
        )
        self.assertEqual(hash_result.status, "INDETERMINATE")
        self.assertTrue(any("SHA-256" in error for error in hash_result.errors))

        wrong_result = replace(self.valid_result, source_sha256="2" * 64)
        decoded_hash_result = official_feasibility_check(
            INSTANCE_PATH, self.rooted_instance, wrong_result
        )
        self.assertEqual(decoded_hash_result.status, "INDETERMINATE")

    def test_unavailable_file_and_ir_geometry_mismatch_are_indeterminate(self):
        missing_path = INSTANCE_PATH.with_name("does-not-exist.instance.json")
        missing = official_feasibility_check(
            missing_path, self.rooted_instance, self.valid_result
        )
        self.assertEqual(missing.status, "INDETERMINATE")

        wrong_geometry = replace(
            self.rooted_instance,
            target_cells=frozenset({(99, 99)}),
        )
        mismatch = official_feasibility_check(
            INSTANCE_PATH, wrong_geometry, self.valid_result
        )
        self.assertEqual(mismatch.status, "INDETERMINATE")
        self.assertTrue(any("target cells" in error for error in mismatch.errors))

    def test_official_and_independent_objectives_must_match(self):
        wrong_objective = replace(self.valid_result, objective=5)
        result = official_feasibility_check(
            INSTANCE_PATH, self.rooted_instance, wrong_objective
        )
        self.assertEqual(result.status, "OBJECTIVE_MISMATCH")
        self.assertEqual(result.official_objective, 4)
        self.assertEqual(result.local_objective, 4)
        self.assertTrue(result.errors)


if __name__ == "__main__":
    unittest.main()
