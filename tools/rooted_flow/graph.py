"""Exact finite-grid graph and coverage construction for rooted-flow models."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Iterable, Iterator, Mapping


Point = tuple[int, int]


@dataclass(frozen=True)
class RootedFlowInstance:
    instance_identity: str
    source_sha256: str
    robots: int
    target_cells: frozenset[Point]
    cutter_offsets: frozenset[Point]
    region_bounds: tuple[int, int, int, int] | None = None
    cutter_relative_bounds: tuple[int, int, int, int] | None = None
    center_domain_bounds: tuple[int, int, int, int] | None = None
    allow_empty_identity: bool = False

    def __post_init__(self) -> None:
        if (not isinstance(self.instance_identity, str) or
                (not self.instance_identity and not self.allow_empty_identity)):
            raise ValueError("instance identity must be a nonempty string")
        if not isinstance(self.source_sha256, str) or len(self.source_sha256) != 64:
            raise ValueError("source SHA-256 must contain 64 hexadecimal characters")
        int(self.source_sha256, 16)
        if type(self.robots) is not int or self.robots < 1:
            raise ValueError("robots must be a positive integer")
        if not self.target_cells:
            raise ValueError("target cells must be nonempty")
        if not self.cutter_offsets:
            raise ValueError("cutter offsets must be nonempty")
        for point in self.target_cells:
            if type(point) is not tuple or len(point) != 2:
                raise ValueError("target points must be integer 2-tuples")
            if type(point[0]) is not int or type(point[1]) is not int:
                raise ValueError("target coordinates must be exact integers")
        for point in self.cutter_offsets:
            if type(point) is not tuple or len(point) != 2:
                raise ValueError("cutter offsets must be integer 2-tuples")
            if type(point[0]) is not int or type(point[1]) is not int:
                raise ValueError("cutter offset coordinates must be exact integers")


@dataclass(frozen=True)
class MovementArc:
    tail: Point
    head: Point
    length: int = 1

    def __post_init__(self) -> None:
        if abs(self.tail[0] - self.head[0]) + abs(self.tail[1] - self.head[1]) != 1:
            raise ValueError("movement arc must be exactly one unit lattice move")
        if self.length != 1:
            raise ValueError("unit movement arc length must be exactly 1")


@dataclass(frozen=True)
class UnitGraph:
    vertices: tuple[Point, ...]
    arcs: tuple[MovementArc, ...]
    coverage: tuple[tuple[Point, ...], ...]
    diameter: int
    upper_bound: int
    target_cells: tuple[Point, ...]
    cutter_offsets: tuple[Point, ...]
    _outgoing_index: Mapping[Point, tuple[MovementArc, ...]] = field(
        init=False, repr=False, compare=False, hash=False
    )
    _incoming_index: Mapping[Point, tuple[MovementArc, ...]] = field(
        init=False, repr=False, compare=False, hash=False
    )

    def __post_init__(self) -> None:
        outgoing: dict[Point, list[MovementArc]] = {vertex: [] for vertex in self.vertices}
        incoming: dict[Point, list[MovementArc]] = {vertex: [] for vertex in self.vertices}
        for arc in self.arcs:
            outgoing.setdefault(arc.tail, []).append(arc)
            incoming.setdefault(arc.head, []).append(arc)
        object.__setattr__(
            self,
            "_outgoing_index",
            MappingProxyType({vertex: tuple(arcs) for vertex, arcs in outgoing.items()}),
        )
        object.__setattr__(
            self,
            "_incoming_index",
            MappingProxyType({vertex: tuple(arcs) for vertex, arcs in incoming.items()}),
        )

    @classmethod
    def from_instance(cls, instance: RootedFlowInstance) -> "UnitGraph":
        target = instance.target_cells
        cutter = instance.cutter_offsets
        rx0 = min(p[0] for p in target)
        rx1 = max(p[0] for p in target)
        ry0 = min(p[1] for p in target)
        ry1 = max(p[1] for p in target)
        cx0 = min(p[0] for p in cutter)
        cx1 = max(p[0] for p in cutter)
        cy0 = min(p[1] for p in cutter)
        cy1 = max(p[1] for p in cutter)
        qx0 = rx0 - cx1
        qx1 = rx1 - cx0
        qy0 = ry0 - cy1
        qy1 = ry1 - cy0
        vertices = tuple(
            (x, y)
            for y in range(qy0, qy1 + 1)
            for x in range(qx0, qx1 + 1)
        )
        vertex_set = set(vertices)
        arcs_list: list[MovementArc] = []
        for tail in vertices:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                head = (tail[0] + dx, tail[1] + dy)
                if head in vertex_set:
                    arcs_list.append(MovementArc(tail, head))
        arcs = tuple(arcs_list)

        coverage_by_target: list[tuple[Point, ...]] = []
        for p in sorted(target):
            incidents = tuple(
                sorted(
                    {(p[0] - cx, p[1] - cy) for cx, cy in cutter},
                    key=lambda q: (q[1], q[0]),
                )
            )
            if not incidents:
                raise ValueError(f"target cell {p} has no candidate coverage center")
            coverage_by_target.append(incidents)
        nx = qx1 - qx0 + 1
        ny = qy1 - qy0 + 1
        diameter = (nx - 1) + (ny - 1)
        upper_bound = len(target) * diameter
        return cls(
            vertices=vertices,
            arcs=arcs,
            coverage=tuple(coverage_by_target),
            diameter=diameter,
            upper_bound=upper_bound,
            target_cells=tuple(sorted(target)),
            cutter_offsets=tuple(sorted(cutter)),
        )

    @property
    def vertex_count(self) -> int:
        return len(self.vertices)

    @property
    def arc_count(self) -> int:
        return len(self.arcs)

    def outgoing(self, vertex: Point) -> tuple[MovementArc, ...]:
        return self._outgoing_index.get(vertex, ())

    def incoming(self, vertex: Point) -> tuple[MovementArc, ...]:
        return self._incoming_index.get(vertex, ())

    def edge_sweep_coverage(self, arc: MovementArc) -> frozenset[tuple[int, int]]:
        """Exact endpoint union coverage: O(C0 union) per synthetic edge."""
        tail, head = arc.tail, arc.head
        result: set[tuple[int, int]] = set()
        for offset in self.cutter_offsets:
            result.add((tail[0] + offset[0], tail[1] + offset[1]))
            result.add((head[0] + offset[0], head[1] + offset[1]))
        return frozenset(result)
