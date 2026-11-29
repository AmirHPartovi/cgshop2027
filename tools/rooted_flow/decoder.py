"""Deterministic decoder for rooted-flow solver-independent assignments."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .graph import MovementArc, RootedFlowInstance, UnitGraph
from .ir import LinearModel
from .builder import _vid_y, _vid_r, _vid_w, _vid_x, _vid_z, _vid_L


@dataclass(frozen=True)
class DecodedTour:
    robot: int
    points: tuple[tuple[int, int], ...]
    length: int


@dataclass(frozen=True)
class DecodedResult:
    instance_identity: str
    source_sha256: str
    tours: tuple[DecodedTour, ...]
    objective: int


class AssignmentError(ValueError):
    pass


def _binary(value: object, identifier: str) -> int:
    if type(value) is not int or value not in (0, 1):
        raise AssignmentError(f"{identifier} must be a binary integer")
    return value


def _integer(value: object, identifier: str, lower: int, upper: int) -> int:
    if type(value) is not int:
        raise AssignmentError(f"{identifier} must be an exact integer")
    if value < lower or value > upper:
        raise AssignmentError(f"{identifier}={value} is outside [{lower},{upper}]")
    return value


def _hierholzer(root: tuple[int, int], adjacency: dict[tuple[int, int], list[tuple[int, int]]]) -> list[tuple[int, int]]:
    remaining = {vertex: sorted(edges, key=lambda p: (p[1], p[0])) for vertex, edges in adjacency.items()}
    stack = [root]
    circuit: list[tuple[int, int]] = []
    while stack:
        vertex = stack[-1]
        if remaining.get(vertex):
            head = remaining[vertex].pop(0)
            stack.append(head)
        else:
            circuit.append(stack.pop())
    circuit.reverse()
    if len(circuit) < 2:
        return [root]
    return circuit


def decode_assignment(
    model: LinearModel,
    assignment: Mapping[str, int | float],
    instance: RootedFlowInstance,
) -> DecodedResult:
    graph = UnitGraph.from_instance(instance)
    k = instance.robots
    N = graph.vertex_count

    missing = set(model.variables) - set(assignment)
    extra = set(assignment) - set(model.variables)
    if missing:
        raise AssignmentError(f"assignment is missing variables: {sorted(missing)}")
    if extra:
        raise AssignmentError(f"assignment contains unknown variables: {sorted(extra)}")

    decoded_x: dict[tuple[int, MovementArc], int] = {}
    tours: list[DecodedTour] = []

    for variable_id, variable in model.variables.items():
        value = assignment[variable_id]
        if variable.domain == "binary":
            _binary(value, variable_id)
        elif variable.domain == "general_integer":
            upper = variable.upper_bound
            if upper is None:
                raise AssignmentError(f"general-integer variable {variable_id} lacks an upper bound")
            _integer(value, variable_id, variable.lower_bound, upper)
        else:
            if type(value) is not int:
                raise AssignmentError(f"continuous variable {variable_id} must be supplied as an exact integer")
            upper = variable.upper_bound
            if upper is None:
                raise AssignmentError(f"continuous variable {variable_id} lacks an upper bound")
            _integer(value, variable_id, variable.lower_bound, upper)

    # Independently validate the explicit assignment against every frozen IR row.
    for constraint_id, constraint in sorted(model.constraints.items()):
        left = sum(coefficient * assignment[variable_id] for variable_id, coefficient in constraint.coefficients.items())
        if constraint.sense == "=" and left != constraint.rhs:
            raise AssignmentError(f"constraint {constraint_id} equality fails: left={left}, rhs={constraint.rhs}")
        if constraint.sense == "<=" and left > constraint.rhs:
            raise AssignmentError(f"constraint {constraint_id} inequality fails: left={left}, rhs={constraint.rhs}")
        if constraint.sense == ">=" and left < constraint.rhs:
            raise AssignmentError(f"constraint {constraint_id} inequality fails: left={left}, rhs={constraint.rhs}")

    for i in range(k):
        roots = [v for v in graph.vertices if _binary(assignment[_vid_r(i, v)], _vid_r(i, v)) == 1]
        if len(roots) != 1:
            raise AssignmentError(f"robot {i} must have exactly one root")
        root = roots[0]
        visited = {v for v in graph.vertices if _binary(assignment[_vid_y(i, v)], _vid_y(i, v)) == 1}
        if root not in visited:
            raise AssignmentError(f"robot {i} root is not visited")

        support: set[MovementArc] = set()
        adjacency: dict[tuple[int, int], list[tuple[int, int]]] = {v: [] for v in graph.vertices}
        reverse_support: set[tuple[int, int]] = set()
        in_support_edges: dict[tuple[int, int], int] = {}

        for arc in graph.arcs:
            w = _binary(assignment[_vid_w(i, arc)], _vid_w(i, arc))
            if model.formulation == "general_integer":
                x = _integer(assignment[_vid_x(i, arc)], _vid_x(i, arc), 0, graph.upper_bound)
            else:
                bits = []
                if graph.upper_bound > 0:
                    B = graph.upper_bound.bit_length()
                    for bit in range(B):
                        z = _binary(assignment[_vid_z(i, arc, bit)], _vid_z(i, arc, bit))
                        bits.append(z)
                x = sum((1 << bit) * value for bit, value in enumerate(bits))
                if x > graph.upper_bound:
                    raise AssignmentError(f"binary encoding for robot {i} arc {arc} exceeds U")
            if (w == 1 and x == 0) or (w == 0 and x != 0):
                raise AssignmentError(f"activation mismatch for robot {i} arc {arc}")
            if x > 0:
                support.add(arc)
                reverse_support.add((arc.tail, arc.head))
                for _ in range(x):
                    adjacency[arc.tail].append(arc.head)
                in_support_edges[(arc.tail, arc.head)] = in_support_edges.get((arc.tail, arc.head), 0) + x
                if arc.tail not in visited or arc.head not in visited:
                    raise AssignmentError(f"positive arc has an unvisited endpoint for robot {i}")
            decoded_x[(i, arc)] = x

        # Euler balance.
        for v in graph.vertices:
            out_count = sum(decoded_x[(i, arc)] for arc in graph.outgoing(v))
            in_count = sum(decoded_x[(i, arc)] for arc in graph.incoming(v))
            if out_count != in_count:
                raise AssignmentError(f"Euler balance fails at robot {i} vertex {v}")

        # Visited vertices and root reachability through the used-arc support.
        active_adj = {v: [] for v in graph.vertices}
        for arc in support:
            active_adj[arc.tail].append(arc.head)
        reached = {root}
        stack = [root]
        while stack:
            v = stack.pop()
            for head in active_adj[v]:
                if head not in reached:
                    reached.add(head)
                    stack.append(head)
        if not visited.issubset(reached):
            raise AssignmentError(f"robot {i} has visited vertices disconnected from its root")

        circuit = _hierholzer(root, adjacency)
        if not support:
            circuit = [root]
        if len(circuit) == 0:
            raise AssignmentError(f"robot {i} produced an empty traversal")
        if circuit[0] != root or circuit[-1] != root:
            raise AssignmentError(f"robot {i} circuit does not close at its root")

        # Verify the circuit consumed every arc multiplicity exactly.
        consumed: dict[tuple[int, int], int] = {}
        for start, end in zip(circuit, circuit[1:]):
            consumed[(start, end)] = consumed.get((start, end), 0) + 1
        if consumed != in_support_edges:
            raise AssignmentError(f"robot {i} Euler circuit does not consume the selected multiplicities")

        length = sum(abs(end[0] - start[0]) + abs(end[1] - start[1]) for start, end in zip(circuit, circuit[1:]))
        # Add implicit return only if the circuit already omits it.
        # Hierholzer returns the closed sequence, so circuit[-1]==circuit[0].
        points = tuple(circuit)
        tours.append(DecodedTour(i, points, length))

    objective = max((tour.length for tour in tours), default=0)
    if _vid_L() in assignment:
        L = assignment[_vid_L()]
        if type(L) is not int:
            raise AssignmentError("L must be an exact integer")
        if L != objective:
            raise AssignmentError(f"L={L} does not equal decoded objective {objective}")
    return DecodedResult(
        instance_identity=model.instance_identity,
        source_sha256=model.source_sha256,
        tours=tuple(tours),
        objective=objective,
    )
