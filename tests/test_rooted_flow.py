#!/usr/bin/env -B
"""Tests for the solver-independent rooted-flow implementation."""

import csv
import hashlib
import json
import sys
import unittest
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
