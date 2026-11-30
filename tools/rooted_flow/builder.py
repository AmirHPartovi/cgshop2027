"""General-integer and binary-expanded rooted-flow model builders."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .graph import MovementArc, RootedFlowInstance, UnitGraph
from .ir import Constraint, LinearModel, Objective, Variable


SPEC_VERSION = "A5-03-P1B-v1"


def _aggregate_coefficients(entries: Iterable[tuple[str, int]]) -> dict[str, int]:
    result: dict[str, int] = {}
    for variable_id, coefficient in entries:
        if not variable_id:
            raise ValueError("variable ID must be nonempty")
        result[variable_id] = result.get(variable_id, 0) + coefficient
    return {key: value for key, value in sorted(result.items()) if value != 0}


def _vid_y(robot: int, vertex: tuple[int, int]) -> str:
    return f"y_{robot}_{vertex[0]}_{vertex[1]}"


def _vid_r(robot: int, vertex: tuple[int, int]) -> str:
    return f"r_{robot}_{vertex[0]}_{vertex[1]}"


def _vid_w(robot: int, arc: MovementArc) -> str:
    return f"w_{robot}_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"


def _vid_x(robot: int, arc: MovementArc) -> str:
    return f"x_{robot}_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"


def _vid_z(robot: int, arc: MovementArc, bit: int) -> str:
    return f"z_{robot}_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}_{bit}"


def _vid_f(robot: int, arc: MovementArc) -> str:
    return f"f_{robot}_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}"


def _vid_s(robot: int, vertex: tuple[int, int]) -> str:
    return f"s_{robot}_{vertex[0]}_{vertex[1]}"


def _vid_S(robot: int) -> str:
    return f"S_{robot}"


def _vid_L() -> str:
    return "L"


def _add_constraint(
    constraints: dict[str, Constraint],
    identifier: str,
    family: str,
    index: tuple,
    coefficients: Iterable[tuple[str, int]],
    sense: str,
    rhs: int,
    metadata: dict | None = None,
) -> None:
    if identifier in constraints:
        raise ValueError(f"duplicate constraint identifier: {identifier}")
    constraints[identifier] = Constraint(
        identifier=identifier,
        family=family,
        index=index,
        coefficients=_aggregate_coefficients(coefficients),
        sense=sense,
        rhs=rhs,
        metadata=metadata or {},
    )


def _base_model(
    instance: RootedFlowInstance,
    graph: UnitGraph,
) -> tuple[dict[str, Variable], dict[str, Constraint], str]:
    variables: dict[str, Variable] = {}
    constraints: dict[str, Constraint] = {}
    U = graph.upper_bound
    k = instance.robots
    N = graph.vertex_count
    return variables, constraints, _vid_L()


def build_general_integer(instance: RootedFlowInstance) -> LinearModel:
    graph = UnitGraph.from_instance(instance)
    k = instance.robots
    N = graph.vertex_count
    U = graph.upper_bound
    variables: dict[str, Variable] = {}
    constraints: dict[str, Constraint] = {}

    for i in range(k):
        for v in graph.vertices:
            variables[_vid_y(i, v)] = Variable(_vid_y(i, v), "y", (i, v), "binary", 0, 1)
            variables[_vid_r(i, v)] = Variable(_vid_r(i, v), "r", (i, v), "binary", 0, 1)
            variables[_vid_s(i, v)] = Variable(_vid_s(i, v), "s", (i, v), "continuous", 0, N)
        variables[_vid_S(i)] = Variable(_vid_S(i), "S", (i,), "continuous", 1, N)
        for arc in graph.arcs:
            variables[_vid_w(i, arc)] = Variable(_vid_w(i, arc), "w", (i, arc.tail, arc.head), "binary", 0, 1)
            variables[_vid_x(i, arc)] = Variable(_vid_x(i, arc), "x", (i, arc.tail, arc.head), "general_integer", 0, U)
            variables[_vid_f(i, arc)] = Variable(_vid_f(i, arc), "f", (i, arc.tail, arc.head), "continuous", 0, N - 1)
    variables[_vid_L()] = Variable(_vid_L(), "L", (), "continuous", 0, U)

    for target_index, p in enumerate(graph.target_cells):
        coefficients: list[tuple[str, int]] = []
        incident_vertices = graph.coverage[target_index]
        for i in range(k):
            for v in incident_vertices:
                coefficients.append((_vid_y(i, v), 1))
        _add_constraint(
            constraints,
            f"coverage_{target_index}",
            "coverage",
            (target_index,),
            coefficients,
            ">=",
            1,
        )

    for i in range(k):
        _add_constraint(
            constraints,
            f"root_selection_{i}",
            "root_selection",
            (i,),
            [(_vid_r(i, v), 1) for v in graph.vertices],
            "=",
            1,
        )
        for v in graph.vertices:
            _add_constraint(
                constraints,
                f"root_to_visited_{i}_{v[0]}_{v[1]}",
                "root_to_visited_linking",
                (i, v),
                [(_vid_r(i, v), 1), (_vid_y(i, v), -1)],
                "<=",
                0,
            )

        if graph.arcs:
            for v in graph.vertices:
                terms: list[tuple[str, int]] = []
                for arc in graph.outgoing(v):
                    terms.append((_vid_x(i, arc), 1))
                for arc in graph.incoming(v):
                    terms.append((_vid_x(i, arc), -1))
                _add_constraint(
                    constraints,
                    f"euler_balance_{i}_{v[0]}_{v[1]}",
                    "euler_balance",
                    (i, v),
                    terms,
                    "=",
                    0,
                )

        for arc in graph.arcs:
            w = _vid_w(i, arc)
            x = _vid_x(i, arc)
            tail = arc.tail
            head = arc.head
            _add_constraint(
                constraints,
                f"arc_activation_{i}_{tail[0]}_{tail[1]}__{head[0]}_{head[1]}_01",
                "arc_activation",
                (i, tail, head, 0),
                [(w, 1), (x, -1)],
                "<=",
                0,
            )
            _add_constraint(
                constraints,
                f"arc_activation_{i}_{tail[0]}_{tail[1]}__{head[0]}_{head[1]}_02",
                "arc_activation",
                (i, tail, head, 1),
                [(x, 1), (w, -U)],
                "<=",
                0,
            )
            _add_constraint(
                constraints,
                f"arc_endpoint_linking_{i}_{tail[0]}_{tail[1]}__{head[0]}_{head[1]}_tail",
                "arc_endpoint_linking",
                (i, tail, head, "tail"),
                [(w, 1), (_vid_y(i, tail), -1)],
                "<=",
                0,
            )
            _add_constraint(
                constraints,
                f"arc_endpoint_linking_{i}_{tail[0]}_{tail[1]}__{head[0]}_{head[1]}_head",
                "arc_endpoint_linking",
                (i, tail, head, "head"),
                [(w, 1), (_vid_y(i, head), -1)],
                "<=",
                0,
            )

        for v in graph.vertices:
            terms = [(_vid_y(i, v), 1), (_vid_r(i, v), -1)]
            for arc in graph.outgoing(v):
                terms.append((_vid_w(i, arc), -1))
            for arc in graph.incoming(v):
                terms.append((_vid_w(i, arc), -1))
            _add_constraint(
                constraints,
                f"visited_support_{i}_{v[0]}_{v[1]}",
                "visited_support",
                (i, v),
                terms,
                "<=",
                0,
            )

            _add_constraint(
                constraints,
                f"root_supply_linearization_{i}_{v[0]}_{v[1]}_01",
                "root_supply_linearization",
                (i, v, 0),
                [(_vid_s(i, v), 1), (_vid_r(i, v), -N)],
                "<=",
                0,
            )
            _add_constraint(
                constraints,
                f"root_supply_linearization_{i}_{v[0]}_{v[1]}_02",
                "root_supply_linearization",
                (i, v, 1),
                [(_vid_s(i, v), 1), (_vid_S(i), -1)],
                "<=",
                0,
            )
            _add_constraint(
                constraints,
                f"root_supply_linearization_{i}_{v[0]}_{v[1]}_03",
                "root_supply_linearization",
                (i, v, 2),
                [(_vid_s(i, v), 1), (_vid_S(i), -1), (_vid_r(i, v), N)],
                ">=",
                -N,
            )

            incoming_terms = [(_vid_f(i, arc), 1) for arc in graph.incoming(v)]
            outgoing_terms = [(_vid_f(i, arc), -1) for arc in graph.outgoing(v)]
            terms = incoming_terms + outgoing_terms + [(_vid_y(i, v), -1), (_vid_s(i, v), 1)]
            _add_constraint(
                constraints,
                f"flow_conservation_{i}_{v[0]}_{v[1]}",
                "flow_conservation",
                (i, v),
                terms,
                "=",
                0,
            )

        _add_constraint(
            constraints,
            f"root_supply_definition_{i}",
            "root_supply_definition",
            (i,),
            [(_vid_S(i), 1)] + [(_vid_y(i, v), -1) for v in graph.vertices],
            "=",
            0,
        )

        for arc in graph.arcs:
            _add_constraint(
                constraints,
                f"flow_capacity_{i}_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}",
                "flow_capacity",
                (i, arc.tail, arc.head),
                [(_vid_f(i, arc), 1), (_vid_w(i, arc), -(N - 1))],
                "<=",
                0,
            )

        _add_constraint(
            constraints,
            f"makespan_{i}",
            "makespan",
            (i,),
            [(_vid_x(i, arc), 1) for arc in graph.arcs] + [(_vid_L(), -1)],
            "<=",
            0,
        )

    objective_coefficients = {_vid_L(): 1}
    model = LinearModel(
        formulation="general_integer",
        instance_identity=instance.instance_identity,
        source_sha256=instance.source_sha256,
        specification_version=SPEC_VERSION,
        variables=variables,
        constraints=constraints,
        objective=Objective("minimize", objective_coefficients, 0, {"identifier": "official_maximum_tour_length"}),
        metadata={"N": N, "A": graph.arc_count, "U": U, "k": k, "specification": "RF-C1..RF-C11"},
        allow_empty_instance_identity=instance.allow_empty_identity,
    )
    model.validate()
    return model


def build_binary_expanded(instance: RootedFlowInstance) -> LinearModel:
    graph = UnitGraph.from_instance(instance)
    k = instance.robots
    N = graph.vertex_count
    U = graph.upper_bound
    B = U.bit_length()
    variables: dict[str, Variable] = {}
    constraints: dict[str, Constraint] = {}

    for i in range(k):
        for v in graph.vertices:
            variables[_vid_y(i, v)] = Variable(_vid_y(i, v), "y", (i, v), "binary", 0, 1)
            variables[_vid_r(i, v)] = Variable(_vid_r(i, v), "r", (i, v), "binary", 0, 1)
            variables[_vid_s(i, v)] = Variable(_vid_s(i, v), "s", (i, v), "continuous", 0, N)
        variables[_vid_S(i)] = Variable(_vid_S(i), "S", (i,), "continuous", 1, N)
        for arc in graph.arcs:
            variables[_vid_w(i, arc)] = Variable(_vid_w(i, arc), "w", (i, arc.tail, arc.head), "binary", 0, 1)
            variables[_vid_f(i, arc)] = Variable(_vid_f(i, arc), "f", (i, arc.tail, arc.head), "continuous", 0, N - 1)
            if U > 0:
                for bit in range(B):
                    variables[_vid_z(i, arc, bit)] = Variable(
                        _vid_z(i, arc, bit),
                        "z",
                        (i, arc.tail, arc.head, bit),
                        "binary",
                        0,
                        1,
                    )
    variables[_vid_L()] = Variable(_vid_L(), "L", (), "continuous", 0, U)

    def weighted_x(i: int, arc: MovementArc) -> list[tuple[str, int]]:
        if U == 0:
            return []
        return [(_vid_z(i, arc, bit), 1 << bit) for bit in range(B)]

    for target_index, p in enumerate(graph.target_cells):
        coefficients: list[tuple[str, int]] = []
        for i in range(k):
            for v in graph.coverage[target_index]:
                coefficients.append((_vid_y(i, v), 1))
        _add_constraint(constraints, f"coverage_{target_index}", "coverage", (target_index,), coefficients, ">=", 1)

    for i in range(k):
        _add_constraint(constraints, f"root_selection_{i}", "root_selection", (i,), [(_vid_r(i, v), 1) for v in graph.vertices], "=", 1)
        for v in graph.vertices:
            _add_constraint(constraints, f"root_to_visited_{i}_{v[0]}_{v[1]}", "root_to_visited_linking", (i, v), [(_vid_r(i, v), 1), (_vid_y(i, v), -1)], "<=", 0)

        if graph.arcs:
            for v in graph.vertices:
                terms: list[tuple[str, int]] = []
                for arc in graph.outgoing(v):
                    terms.extend(weighted_x(i, arc))
                for arc in graph.incoming(v):
                    terms.extend((variable_id, -coefficient) for variable_id, coefficient in weighted_x(i, arc))
                _add_constraint(constraints, f"euler_balance_{i}_{v[0]}_{v[1]}", "euler_balance", (i, v), terms, "=", 0)

        for arc in graph.arcs:
            w = _vid_w(i, arc)
            x_terms = weighted_x(i, arc)
            tail, head = arc.tail, arc.head
            _add_constraint(
                constraints,
                f"arc_activation_{i}_{tail[0]}_{tail[1]}__{head[0]}_{head[1]}_01",
                "arc_activation",
                (i, tail, head, 0),
                [(w, 1)] + [(variable_id, -coefficient) for variable_id, coefficient in x_terms],
                "<=",
                0,
            )
            _add_constraint(
                constraints,
                f"arc_activation_{i}_{tail[0]}_{tail[1]}__{head[0]}_{head[1]}_02",
                "arc_activation",
                (i, tail, head, 1),
                x_terms + [(w, -U)],
                "<=",
                0,
            )
            _add_constraint(
                constraints,
                f"arc_endpoint_linking_{i}_{tail[0]}_{tail[1]}__{head[0]}_{head[1]}_tail",
                "arc_endpoint_linking",
                (i, tail, head, "tail"),
                [(w, 1), (_vid_y(i, tail), -1)],
                "<=",
                0,
            )
            _add_constraint(
                constraints,
                f"arc_endpoint_linking_{i}_{tail[0]}_{tail[1]}__{head[0]}_{head[1]}_head",
                "arc_endpoint_linking",
                (i, tail, head, "head"),
                [(w, 1), (_vid_y(i, head), -1)],
                "<=",
                0,
            )
            if U > 0 and ((1 << B) - 1) > U:
                _add_constraint(
                    constraints,
                    f"binary_upper_bound_{i}_{tail[0]}_{tail[1]}__{head[0]}_{head[1]}",
                    "binary_upper_bound",
                    (i, tail, head),
                    x_terms,
                    "<=",
                    U,
                )

        for v in graph.vertices:
            terms = [(_vid_y(i, v), 1), (_vid_r(i, v), -1)]
            for arc in graph.outgoing(v):
                terms.append((_vid_w(i, arc), -1))
            for arc in graph.incoming(v):
                terms.append((_vid_w(i, arc), -1))
            _add_constraint(constraints, f"visited_support_{i}_{v[0]}_{v[1]}", "visited_support", (i, v), terms, "<=", 0)

            _add_constraint(constraints, f"root_supply_linearization_{i}_{v[0]}_{v[1]}_01", "root_supply_linearization", (i, v, 0), [(_vid_s(i, v), 1), (_vid_r(i, v), -N)], "<=", 0)
            _add_constraint(constraints, f"root_supply_linearization_{i}_{v[0]}_{v[1]}_02", "root_supply_linearization", (i, v, 1), [(_vid_s(i, v), 1), (_vid_S(i), -1)], "<=", 0)
            _add_constraint(constraints, f"root_supply_linearization_{i}_{v[0]}_{v[1]}_03", "root_supply_linearization", (i, v, 2), [(_vid_s(i, v), 1), (_vid_S(i), -1), (_vid_r(i, v), N)], ">=", -N)

            terms = [(_vid_f(i, arc), 1) for arc in graph.incoming(v)]
            terms += [(_vid_f(i, arc), -1) for arc in graph.outgoing(v)]
            terms += [(_vid_y(i, v), -1), (_vid_s(i, v), 1)]
            _add_constraint(constraints, f"flow_conservation_{i}_{v[0]}_{v[1]}", "flow_conservation", (i, v), terms, "=", 0)

        _add_constraint(
            constraints,
            f"root_supply_definition_{i}",
            "root_supply_definition",
            (i,),
            [(_vid_S(i), 1)] + [(_vid_y(i, v), -1) for v in graph.vertices],
            "=",
            0,
        )

        for arc in graph.arcs:
            _add_constraint(
                constraints,
                f"flow_capacity_{i}_{arc.tail[0]}_{arc.tail[1]}__{arc.head[0]}_{arc.head[1]}",
                "flow_capacity",
                (i, arc.tail, arc.head),
                [(_vid_f(i, arc), 1), (_vid_w(i, arc), -(N - 1))],
                "<=",
                0,
            )

        makespan_terms = [(_vid_z(i, arc, bit), 1 << bit) for arc in graph.arcs for bit in range(B)] if U > 0 else []
        makespan_terms.append((_vid_L(), -1))
        _add_constraint(constraints, f"makespan_{i}", "makespan", (i,), makespan_terms, "<=", 0)

    model = LinearModel(
        formulation="binary_expanded",
        instance_identity=instance.instance_identity,
        source_sha256=instance.source_sha256,
        specification_version=SPEC_VERSION,
        variables=variables,
        constraints=constraints,
        objective=Objective("minimize", {_vid_L(): 1}, 0, {"identifier": "official_maximum_tour_length"}),
        metadata={"N": N, "A": graph.arc_count, "U": U, "B": B, "k": k, "specification": "RF-C1..RF-C11 binary"},
        allow_empty_instance_identity=instance.allow_empty_identity,
    )
    model.validate()
    return model
