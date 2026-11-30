#!/usr/bin/env -B
"""Tests for the solver-independent rooted-flow implementation."""

import csv
import hashlib
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.rooted_flow import (  # noqa: E402
    AssignmentError,
    RootedFlowInstance,
    UnitGraph,
    build_binary_expanded,
    build_general_integer,
    decode_assignment,
    NormalizationPolicy,
    normalize_assignment,
    reconcile_with_canonical,
    verify_decoded_result,
)


def instance(name="tiny", targets=((0, 0),), cutter=((0, 0),), k=1):
    return RootedFlowInstance(
        instance_identity=name,
        source_sha256="0" * 64,
        robots=k,
        target_cells=frozenset(targets),
        cutter_offsets=frozenset(cutter),
    )


def exhaustive_coverage(inst, graph):
    cutter = inst.cutter_offsets
    return tuple(
        tuple(
            sorted(
                (
                    vertex
                    for vertex in graph.vertices
                    if (target[0] - vertex[0], target[1] - vertex[1]) in cutter
                ),
                key=lambda point: (point[1], point[0]),
            )
        )
        for target in sorted(inst.target_cells)
    )


def graph_fingerprint(graph):
    payload = {
        "vertices": graph.vertices,
        "arcs": tuple((arc.tail, arc.head) for arc in graph.arcs),
        "coverage": graph.coverage,
        "N": graph.vertex_count,
        "A": graph.arc_count,
        "D": graph.diameter,
        "U": graph.upper_bound,
    }
    return hashlib.sha256(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def line_three_assignment(model):
    inst = instance(targets=((0, 0), (1, 0), (2, 0)))
    graph = UnitGraph.from_instance(inst)
    assignment = {variable_id: 0 for variable_id in model.variables}
    for vertex in graph.vertices:
        assignment[f"y_0_{vertex[0]}_{vertex[1]}"] = 1
    assignment["r_0_1_0"] = 1
    assignment["S_0"] = 3
    assignment["s_0_1_0"] = 3
    assignment["L"] = 4
    fractional_flow = {
        ((1, 0), (0, 0)): 1.5,
        ((0, 0), (1, 0)): 0.5,
        ((1, 0), (2, 0)): 1.5,
        ((2, 0), (1, 0)): 0.5,
    }
    for arc in graph.arcs:
        suffix = (
            f"{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"
        )
        assignment[f"w_0_{suffix}"] = 1
        assignment[f"f_0_{suffix}"] = fractional_flow[(arc.tail, arc.head)]
        if model.formulation == "general_integer":
            assignment[f"x_0_{suffix}"] = 1
        else:
            for bit in range(graph.upper_bound.bit_length()):
                assignment[f"z_0_{suffix}_{bit}"] = int(bit == 0)
    return inst, assignment


class AssignmentNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.inst = instance(targets=((0, 0), (1, 0), (2, 0)))
        self.model = build_general_integer(self.inst)
        self.inst, self.assignment = line_three_assignment(self.model)

    def test_exact_and_near_integral_values_normalize_only_discrete_domains(self):
        raw = dict(self.assignment)
        raw["y_0_0_0"] = 1.0 - 0.5e-6
        raw["x_0_1_0__0_0"] = 1.0 + 0.5e-6
        result = normalize_assignment(
            self.model,
            raw,
            policy=NormalizationPolicy(solver_feasibility_tolerance=0.0),
        )
        self.assertEqual(result.status, "ACCEPTED")
        self.assertEqual(result.assignment["y_0_0_0"], 1)
        self.assertEqual(result.assignment["x_0_1_0__0_0"], 1)
        self.assertEqual(result.assignment["f_0_0_0__1_0"], 0.5)
        self.assertIs(type(result.assignment["f_0_0_0__1_0"]), float)

    def test_fractional_binary_and_general_integer_values_are_rejected(self):
        raw = dict(self.assignment)
        raw["y_0_0_0"] = 0.5
        result = normalize_assignment(self.model, raw)
        self.assertEqual(result.status, "REJECTED")
        self.assertIsNone(result.assignment)

        raw = dict(self.assignment)
        raw["x_0_1_0__0_0"] = 1.5
        result = normalize_assignment(self.model, raw)
        self.assertEqual(result.status, "REJECTED")
        self.assertTrue(any("integrality tolerance" in error for error in result.errors))

    def test_bound_tolerance_is_independent_of_integrality_tolerance(self):
        raw = dict(self.assignment)
        raw["y_0_0_0"] = 1.0 + 0.5e-8
        accepted = normalize_assignment(self.model, raw)
        self.assertEqual(accepted.status, "ACCEPTED")
        self.assertEqual(accepted.assignment["y_0_0_0"], 1)

        raw["y_0_0_0"] = 1.0 + 2e-8
        rejected = normalize_assignment(self.model, raw)
        self.assertEqual(rejected.status, "REJECTED")
        self.assertTrue(any("upper bound" in error for error in rejected.errors))

        raw["y_0_0_0"] = -2e-8
        rejected = normalize_assignment(self.model, raw)
        self.assertEqual(rejected.status, "REJECTED")
        self.assertTrue(any("lower bound" in error for error in rejected.errors))

    def test_nonfinite_values_are_rejected(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                raw = dict(self.assignment)
                raw["f_0_0_0__1_0"] = value
                result = normalize_assignment(self.model, raw)
                self.assertEqual(result.status, "REJECTED")
                self.assertIsNone(result.assignment)

    def test_invalid_tolerances_are_rejected_without_overflow(self):
        for value in (float("nan"), float("inf"), -1, 10**1000):
            with self.subTest(value=repr(value)[:20]):
                with self.assertRaises(ValueError):
                    NormalizationPolicy(integrality_tolerance=value)
        with self.assertRaises(ValueError):
            decode_assignment(
                self.model,
                self.assignment,
                self.inst,
                feasibility_tolerance=10**1000,
            )

    def test_missing_and_unknown_values_have_distinct_result_states(self):
        raw = dict(self.assignment)
        raw.pop("L")
        self.assertEqual(normalize_assignment(self.model, raw).status, "INDETERMINATE")

        raw = dict(self.assignment)
        raw["unknown"] = 0
        self.assertEqual(normalize_assignment(self.model, raw).status, "REJECTED")

    def test_reordered_input_mapping_has_identical_normalized_output(self):
        forward = normalize_assignment(
            self.model,
            self.assignment,
            policy=NormalizationPolicy(solver_feasibility_tolerance=0.0),
        )
        reverse = normalize_assignment(
            self.model,
            dict(reversed(tuple(self.assignment.items()))),
            policy=NormalizationPolicy(solver_feasibility_tolerance=0.0),
        )
        self.assertEqual(forward.status, "ACCEPTED")
        self.assertEqual(dict(forward.assignment), dict(reverse.assignment))
        self.assertEqual(tuple(forward.assignment), tuple(reverse.assignment))

    def test_row_feasibility_is_not_inferred_from_integrality_tolerance(self):
        raw = dict(self.assignment)
        raw["f_0_0_0__1_0"] += 1e-5
        unknown = normalize_assignment(self.model, raw)
        self.assertEqual(unknown.status, "INDETERMINATE")
        rejected = normalize_assignment(
            self.model,
            raw,
            policy=NormalizationPolicy(solver_feasibility_tolerance=1e-6),
        )
        self.assertEqual(rejected.status, "REJECTED")
        accepted = normalize_assignment(
            self.model,
            raw,
            policy=NormalizationPolicy(solver_feasibility_tolerance=1e-4),
        )
        self.assertEqual(accepted.status, "ACCEPTED")

    def test_objective_is_recomputed_and_compared_with_its_own_tolerance(self):
        accepted = normalize_assignment(
            self.model,
            self.assignment,
            solver_objective=4.0 + 0.5e-7,
            policy=NormalizationPolicy(
                solver_feasibility_tolerance=0.0,
                objective_tolerance=1e-7,
            ),
        )
        self.assertEqual(accepted.status, "ACCEPTED")
        self.assertEqual(accepted.objective_value, 4)

        rejected = normalize_assignment(
            self.model,
            self.assignment,
            solver_objective=4.0 + 2e-7,
            policy=NormalizationPolicy(
                solver_feasibility_tolerance=0.0,
                objective_tolerance=1e-7,
            ),
        )
        self.assertEqual(rejected.status, "REJECTED")
        self.assertTrue(any("solver objective" in error for error in rejected.errors))

    def test_general_and_binary_multiplicities_normalize_equivalently(self):
        graph = UnitGraph.from_instance(self.inst)
        general_model = build_general_integer(self.inst)
        binary_model = build_binary_expanded(self.inst)
        _, general_raw = line_three_assignment(general_model)
        _, binary_raw = line_three_assignment(binary_model)
        policy = NormalizationPolicy(solver_feasibility_tolerance=0.0)
        general = normalize_assignment(general_model, general_raw, policy=policy)
        binary = normalize_assignment(binary_model, binary_raw, policy=policy)
        self.assertEqual(general.status, "ACCEPTED")
        self.assertEqual(binary.status, "ACCEPTED")
        for arc in graph.arcs:
            suffix = (
                f"{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"
            )
            general_multiplicity = general.assignment[f"x_0_{suffix}"]
            binary_multiplicity = sum(
                (1 << bit) * binary.assignment[f"z_0_{suffix}_{bit}"]
                for bit in range(graph.upper_bound.bit_length())
            )
            self.assertEqual(general_multiplicity, binary_multiplicity)
        self.assertEqual(general.objective_value, binary.objective_value)

    def test_normalized_general_and_binary_assignments_decode_identically(self):
        decoded_results = []
        for builder in (build_general_integer, build_binary_expanded):
            model = builder(self.inst)
            _, raw = line_three_assignment(model)
            normalized = normalize_assignment(
                model,
                raw,
                policy=NormalizationPolicy(solver_feasibility_tolerance=0.0),
            )
            self.assertEqual(normalized.status, "ACCEPTED")
            decoded = decode_assignment(
                model,
                normalized.assignment,
                self.inst,
                feasibility_tolerance=0.0,
                objective_tolerance=1e-7,
            )
            self.assertEqual(verify_decoded_result(self.inst, decoded).status, "VALID")
            decoded_results.append(decoded)
        self.assertEqual(decoded_results[0].objective, decoded_results[1].objective)
        self.assertEqual(
            decoded_results[0].tours[0].points,
            decoded_results[1].tours[0].points,
        )
        self.assertEqual(decoded_results[0].objective, 4)

    def test_continuous_row_residual_uses_only_supplied_solver_tolerance(self):
        raw = dict(self.assignment)
        raw["f_0_0_0__1_0"] += 1e-5
        policy = NormalizationPolicy(solver_feasibility_tolerance=1e-4)
        normalized = normalize_assignment(self.model, raw, policy=policy)
        self.assertEqual(normalized.status, "ACCEPTED")
        decoded = decode_assignment(
            self.model,
            normalized.assignment,
            self.inst,
            feasibility_tolerance=policy.solver_feasibility_tolerance,
        )
        self.assertEqual(verify_decoded_result(self.inst, decoded).status, "VALID")
        with self.assertRaises(AssignmentError):
            decode_assignment(
                self.model,
                normalized.assignment,
                self.inst,
                feasibility_tolerance=1e-6,
            )


class GraphConstructionTests(unittest.TestCase):
    def test_adjacency_matches_full_scan_and_partitions_arcs(self):
        inst = instance(
            targets=((-2, 0), (0, 0), (1, 2)),
            cutter=((0, 0), (1, -1), (2, 1)),
        )
        graph = UnitGraph.from_instance(inst)
        outgoing_arcs = []
        incoming_arcs = []
        for vertex in graph.vertices:
            outgoing = tuple(arc for arc in graph.arcs if arc.tail == vertex)
            incoming = tuple(arc for arc in graph.arcs if arc.head == vertex)
            self.assertEqual(graph.outgoing(vertex), outgoing)
            self.assertEqual(graph.incoming(vertex), incoming)
            self.assertLessEqual(len(outgoing), 4)
            self.assertLessEqual(len(incoming), 4)
            outgoing_arcs.extend(outgoing)
            incoming_arcs.extend(incoming)
        self.assertEqual(Counter(outgoing_arcs), Counter(graph.arcs))
        self.assertEqual(Counter(incoming_arcs), Counter(graph.arcs))

    def test_vertex_queries_do_not_rescan_the_arc_sequence(self):
        class CountingArcs(tuple):
            iterations = 0

            def __iter__(self):
                type(self).iterations += 1
                return super().__iter__()

        source = UnitGraph.from_instance(
            instance(targets=((0, 0), (2, 1)), cutter=((0, 0), (1, 0)))
        )
        counted_arcs = CountingArcs(source.arcs)
        graph = UnitGraph(
            source.vertices,
            counted_arcs,
            source.coverage,
            source.diameter,
            source.upper_bound,
            source.target_cells,
            source.cutter_offsets,
        )
        CountingArcs.iterations = 0
        for vertex in graph.vertices:
            graph.outgoing(vertex)
            graph.incoming(vertex)
        self.assertEqual(CountingArcs.iterations, 0)

    def test_adjacency_order_is_deterministic(self):
        inst = instance(targets=((0, 0), (2, 1)), cutter=((0, 0), (1, 0)))
        first = UnitGraph.from_instance(inst)
        second = UnitGraph.from_instance(inst)
        self.assertEqual(first.vertices, second.vertices)
        self.assertEqual(first.arcs, second.arcs)
        for vertex in first.vertices:
            self.assertEqual(first.outgoing(vertex), second.outgoing(vertex))
            self.assertEqual(first.incoming(vertex), second.incoming(vertex))

    def test_direct_coverage_matches_exhaustive_oracle(self):
        fixtures = (
            instance("coverage-singleton"),
            instance(
                "coverage-rectangle",
                targets=tuple((x, y) for y in range(-1, 2) for x in range(2)),
                cutter=((0, 0), (1, 0), (0, 1)),
            ),
            instance(
                "coverage-sparse",
                targets=((-3, 2), (0, -1), (4, 3)),
                cutter=((-1, 0), (0, 2), (2, -2)),
            ),
            instance(
                "coverage-nonconvex",
                targets=((-1, 0), (0, 0), (1, 0), (0, 1), (0, -1)),
                cutter=((0, 0), (2, -1), (-1, 1)),
            ),
            instance(
                "coverage-asymmetric",
                targets=((-2, -1), (1, 2), (3, 0)),
                cutter=((-2, 1), (1, 0), (2, -1), (0, 3)),
            ),
            instance(
                "coverage-translated",
                targets=((5, -7), (8, -4), (7, -9)),
                cutter=((-2, 1), (1, 0), (2, -1), (0, 3)),
            ),
        )
        for inst in fixtures:
            with self.subTest(instance=inst.instance_identity):
                graph = UnitGraph.from_instance(inst)
                self.assertEqual(graph.coverage, exhaustive_coverage(inst, graph))
                self.assertEqual(graph.coverage, UnitGraph.from_instance(inst).coverage)

    def test_preoptimization_graph_and_model_fingerprints(self):
        fixtures = (
            (
                instance("singleton", ((0, 0),), ((0, 0),), 1),
                "28e8986f2aa5538ad35bc0efb09c3ad13d0015770414f177f0840cb55f48c85a",
                {
                    "general_integer": "eaccff7ae5cb3f14f6ac8219da5afab7e98dd56e1c1dd4c6daaf08c43e46c459",
                    "binary_expanded": "ac232eba9c7a4079f7117a972fa1fe5900769b714640d9d033ea5b9a3b310bbc",
                },
            ),
            (
                instance(
                    "rectangle",
                    tuple((x, y) for y in range(2) for x in range(3)),
                    ((0, 0), (1, 0)),
                    2,
                ),
                "54c18082b61cd92a82a1f79f2069d248fbbd673c10cebb14922eb3eae25c00fa",
                {
                    "general_integer": "c9aa43bfb73cf4963c9271e4d85ae9cca687406f7413a58fb6e0cd632f172c97",
                    "binary_expanded": "881a8edf33d94f8b5cb29d0d4b65eb02d75608a79161108a6a41a2189bcc55cf",
                },
            ),
            (
                instance(
                    "irregular",
                    ((-2, 0), (0, 0), (1, 2)),
                    ((0, 0), (1, -1), (2, 1)),
                    2,
                ),
                "988e76521858402e21be1d66b08f627cefd569644f3d52618e29bfbf1fa24ccf",
                {
                    "general_integer": "c799e6927313cd2f5fb8308da6ace89b239426b298e575967e8ded869e0ca640",
                    "binary_expanded": "e7a4510bda208bbd3bf1a1cc0dcc690c30e3d09c1f7e7d2a0be007111c7d21dc",
                },
            ),
            (
                instance(
                    "translated",
                    ((5, -7), (7, -7), (8, -5)),
                    ((0, 0), (1, -1), (2, 1)),
                    2,
                ),
                "790f11c95b77b94b0a186bad6328586ad60a3becfb569907baa3376b3083a06d",
                {
                    "general_integer": "d2d1ec67c6027567cb5e6ffecbbb8f621feae9ec2cf56bc6cee8f26b3e7a3827",
                    "binary_expanded": "894b5438a2ae205c50364d27b3a2b9abf3ef83fa580e7ea06f4b80a8e95d878b",
                },
            ),
        )
        for inst, expected_graph_hash, expected_model_hashes in fixtures:
            with self.subTest(instance=inst.instance_identity):
                graph = UnitGraph.from_instance(inst)
                self.assertEqual(graph_fingerprint(graph), expected_graph_hash)
                for builder in (build_general_integer, build_binary_expanded):
                    model = builder(inst)
                    self.assertEqual(model.sha256(), expected_model_hashes[model.formulation])
                    self.assertEqual(reconcile_with_canonical(inst, graph, model)["mismatch"], {})


class IrAndBuilderTests(unittest.TestCase):
    def test_TEST_BIN_Z_SATURATED(self):
        inst = instance(targets=((0, 0),), cutter=((0, 0), (0, 1)), k=1)
        graph = __import__("tools.rooted_flow.graph", fromlist=["UnitGraph"]).UnitGraph.from_instance(inst)
        self.assertEqual(graph.upper_bound, 1)
        model = build_binary_expanded(inst)
        z = [v for v in model.variables.values() if v.family == "z"]
        self.assertEqual(len(z), graph.arc_count)
        upper = [c for c in model.constraints.values() if c.family == "binary_upper_bound"]
        self.assertEqual(upper, [])

    def test_bin_upper_bound_nonsaturated(self):
        inst = instance(targets=((0, 0), (1, 0)), cutter=((0, 0),), k=1)
        graph = __import__("tools.rooted_flow.graph", fromlist=["UnitGraph"]).UnitGraph.from_instance(inst)
        self.assertEqual(graph.upper_bound, 2)
        model = build_binary_expanded(inst)
        z = [v for v in model.variables.values() if v.family == "z"]
        self.assertEqual(len(z), graph.arc_count * 2)
        upper = [c for c in model.constraints.values() if c.family == "binary_upper_bound"]
        self.assertEqual(len(upper), graph.arc_count)

    def test_bin_zero_boundary(self):
        inst = instance(targets=((0, 0),), cutter=((0, 0),), k=1)
        graph = __import__("tools.rooted_flow.graph", fromlist=["UnitGraph"]).UnitGraph.from_instance(inst)
        self.assertEqual(graph.upper_bound, 0)
        model = build_binary_expanded(inst)
        self.assertFalse([v for v in model.variables.values() if v.family == "z"])
        self.assertFalse([c for c in model.constraints.values() if c.family == "binary_upper_bound"])

    def test_TEST_BIN_UPPER_BOUND_SATURATED(self):
        inst = instance(targets=((0, 0),), cutter=((0, 0), (0, 1)), k=1)
        model = build_binary_expanded(inst)
        upper = [c for c in model.constraints.values() if c.family == "binary_upper_bound"]
        self.assertEqual(upper, [])

    def test_ir_validation_and_determinism(self):
        inst = instance()
        model = build_general_integer(inst)
        first = model.canonical_json()
        second = build_general_integer(inst).canonical_json()
        self.assertEqual(first, second)
        self.assertEqual(model.sha256(), build_general_integer(inst).sha256())
        model.validate()

    def test_zero_arc_one_robot_general_and_binary(self):
        inst = instance()
        for model in (build_general_integer(inst), build_binary_expanded(inst)):
            graph = UnitGraph.from_instance(inst)
            self.assertEqual(model.metadata["N"], 1)
            self.assertEqual(model.metadata["A"], 0)
            reconciliation = reconcile_with_canonical(inst, graph, model)
            self.assertEqual(reconciliation["mismatch"], {})

    def test_two_vertex_model_has_no_a1_mismatch(self):
        inst = instance(targets=((0, 0), (1, 0)), k=1)
        graph = UnitGraph.from_instance(inst)
        for model in (build_general_integer(inst), build_binary_expanded(inst)):
            reconciliation = reconcile_with_canonical(inst, graph, model)
            self.assertEqual(reconciliation["mismatch"], {})

    def test_missing_variable_rejection(self):
        inst = instance()
        model = build_general_integer(inst)
        bad = model.constraints.copy()
        from tools.rooted_flow.ir import Constraint
        bad["bad"] = Constraint("bad", "test", (), {"missing": 1}, "=", 0)
        try:
            model.constraints = bad
            model.validate()
        except ValueError:
            pass
        else:
            self.fail("missing variable reference was accepted")


class DecoderAndVerifierTests(unittest.TestCase):
    def test_TEST_DECODER_REPEATED_MULTIPLICITY(self):
        inst = instance(
            targets=((0,0),(1,0),(0,1),(1,1)),
            cutter=((0,0),),
            k=1,
        )
        graph = __import__("tools.rooted_flow.graph", fromlist=["UnitGraph"]).UnitGraph.from_instance(inst)
        for model in (build_general_integer(inst), build_binary_expanded(inst)):
            assignment = {variable_id: 0 for variable_id in model.variables}
            cycle = [
                ((0,0),(1,0)),
                ((1,0),(1,1)),
                ((1,1),(0,1)),
                ((0,1),(0,0)),
            ]
            supply_arcs = {cycle[0]: 3, cycle[1]: 2, cycle[2]: 1}
            for v in graph.vertices:
                assignment[f"y_0_{v[0]}_{v[1]}"] = 1
            assignment["r_0_0_0"] = 1
            assignment["S_0"] = 4
            assignment["s_0_0_0"] = 4
            assignment["L"] = 8
            for arc in graph.arcs:
                w = f"w_0_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"
                f = f"f_0_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"
                if (arc.tail,arc.head) in cycle:
                    assignment[w] = 1
                    if model.formulation == "general_integer":
                        assignment[f"x_0_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"] = 2
                    else:
                        B = graph.upper_bound.bit_length()
                        for bit in range(B):
                            assignment[f"z_0_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}_{bit}"] = 1 if bit==1 else 0
                    assignment[f] = supply_arcs.get((arc.tail,arc.head), 0)
            decoded = decode_assignment(model, assignment, inst)
            self.assertEqual(decoded.objective, 8)
            points = decoded.tours[0].points
            self.assertEqual(points[0], points[-1])
            self.assertEqual(len(points) - 1, 8)
            self.assertEqual(
                Counter(zip(points, points[1:])),
                Counter({edge: 2 for edge in cycle}),
            )
            self.assertEqual(
                points,
                decode_assignment(model, assignment, inst).tours[0].points,
            )

    def test_repeated_multiplicity_omitted_occurrence_rejected(self):
        inst = instance(targets=((0,0),(1,0)), k=1)
        graph = UnitGraph.from_instance(inst)
        model = build_general_integer(inst)
        assignment = {variable_id: 0 for variable_id in model.variables}
        for v in graph.vertices:
            assignment[f"y_0_{v[0]}_{v[1]}"]=1
        assignment["r_0_0_0"]=1
        assignment["S_0"]=2
        assignment["s_0_0_0"]=2
        assignment["L"]=2
        for arc in graph.arcs:
            w=f"w_0_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"
            x=f"x_0_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"
            assignment[w]=1
            assignment[x]=1
        assignment[f"x_0_0_0__1_0"]=0
        with self.assertRaises(AssignmentError):
            decode_assignment(model, assignment, inst)

    def test_repeated_multiplicity_duplicated_occurrence_rejected(self):
        inst = instance(targets=((0,0),(1,0)), k=1)
        graph = UnitGraph.from_instance(inst)
        model = build_general_integer(inst)
        assignment = {variable_id: 0 for variable_id in model.variables}
        for v in graph.vertices:
            assignment[f"y_0_{v[0]}_{v[1]}"]=1
        assignment["r_0_0_0"]=1
        assignment["S_0"]=2
        assignment["s_0_0_0"]=2
        assignment["L"]=2
        for arc in graph.arcs:
            w=f"w_0_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"
            x=f"x_0_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"
            assignment[w]=1
            assignment[x]=1
        assignment[f"x_0_0_0__1_0"]=2
        with self.assertRaises(AssignmentError):
            decode_assignment(model, assignment, inst)
    def assignment_for_stationary(self, model):
        assignment = {variable_id: 0 for variable_id in model.variables}
        graph = UnitGraph.from_instance(instance())
        root = graph.vertices[0]
        i = 0
        assignment[f"y_{i}_{root[0]}_{root[1]}"] = 1
        assignment[f"r_{i}_{root[0]}_{root[1]}"] = 1
        assignment[f"S_{i}"] = 1
        assignment[f"s_{i}_{root[0]}_{root[1]}"] = 1
        assignment["L"] = 0
        return assignment

    def test_stationary_decoder_general_and_binary(self):
        inst = instance()
        for model in (build_general_integer(inst), build_binary_expanded(inst)):
            decoded = decode_assignment(model, self.assignment_for_stationary(model), inst)
            self.assertEqual(decoded.objective, 0)
            self.assertEqual(len(decoded.tours), 1)
            verification = verify_decoded_result(inst, decoded)
            self.assertEqual(verification.status, "VALID")

    def test_two_vertex_cycle_decoder(self):
        inst = instance(targets=((0, 0), (1, 0)), k=1)
        graph = UnitGraph.from_instance(inst)
        for model in (build_general_integer(inst), build_binary_expanded(inst)):
            assignment = {variable_id: 0 for variable_id in model.variables}
            for v in graph.vertices:
                assignment[f"y_0_{v[0]}_{v[1]}"] = 1
            assignment[f"r_0_{graph.vertices[0][0]}_{graph.vertices[0][1]}"] = 1
            assignment["S_0"] = 2
            assignment[f"s_0_{graph.vertices[0][0]}_{graph.vertices[0][1]}"] = 2
            for arc in graph.arcs:
                w = f"w_0_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"
                if model.formulation == "general_integer":
                    x = f"x_0_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"
                    assignment[x] = 1
                else:
                    assignment[f"z_0_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}_0"] = 1
                    assignment[f"z_0_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}_1"] = 0
                assignment[w] = 1
                f = f"f_0_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"
                assignment[f] = 1 if arc.tail[0] == 0 and arc.head[0] == 1 else 0
            assignment["L"] = 2
            decoded = decode_assignment(model, assignment, inst)
            self.assertEqual(decoded.objective, 2)
            self.assertEqual(decoded.tours[0].points, ((0, 0), (1, 0), (0, 0)))
            verification = verify_decoded_result(inst, decoded)
            self.assertEqual(verification.status, "VALID")

    def test_disconnected_component_rejected(self):
        inst = instance(targets=((0, 0), (1, 0)), k=1)
        model = build_general_integer(inst)
        graph = UnitGraph.from_instance(inst)
        assignment = {variable_id: 0 for variable_id in model.variables}
        assignment[f"y_0_0_0"] = 1
        assignment[f"r_0_0_0"] = 1
        assignment["S_0"] = 1
        assignment["s_0_0_0"] = 1
        assignment["L"] = 0
        with self.assertRaises(AssignmentError):
            decode_assignment(model, assignment, inst)


class A1AndTinyExhaustiveTests(unittest.TestCase):
    def test_all_two_vertex_binary_general_counts(self):
        inst = instance(targets=((0, 0), (1, 0)), k=1)
        graph = UnitGraph.from_instance(inst)
        for model in (build_general_integer(inst), build_binary_expanded(inst)):
            result = reconcile_with_canonical(inst, graph, model)
            self.assertEqual(result["mismatch"], {})

    def test_canonical_250_records_reconcile(self):
        records_path = ROOT / "build/maintenance-audit/audit-20261128T225609Z-104abc37/A4-Controlled-Full-Census-20261129T012646Z-411e8632/aggregate/records.jsonl"
        if not records_path.is_file():
            self.skipTest("canonical A4 records unavailable")
        rows = [json.loads(line) for line in records_path.read_text().splitlines()]
        from tools.instance_census.model_counts import count_model_sizes
        for record in rows:
            g = record["geometry"]
            counts = count_model_sizes(record["robots"], g["M"], g["P"], g["Nx"], g["Ny"])
            self.assertEqual(counts.dimensions.vertices, g["N"])
            self.assertEqual(counts.dimensions.directed_arcs, g["A_formula"])
            for representation_name in ("general_integer", "binary_encoded"):
                representation = getattr(counts, representation_name)
                actual = record["model"][representation_name]
                for domain in ("binary", "general_integer", "continuous", "total"):
                    self.assertEqual(representation.variables.__dict__[domain], actual["variables"][domain])
                self.assertEqual(representation.constraints.total_rows, actual["total_rows"])
                self.assertEqual(representation.constraints.total_nonzeros, actual["total_nonzeros"])
                for family_name, family_actual in actual["constraints_by_family"].items():
                    family_expected = getattr(representation.constraints, family_name)
                    self.assertEqual(family_expected.rows, family_actual["rows"])
                    self.assertEqual(family_expected.nonzeros, family_actual["nonzeros"])


if __name__ == "__main__":
    unittest.main()
