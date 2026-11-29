"""Independent route-level verifier and pinned pyutils adapter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping

from .decoder import DecodedResult
from .graph import RootedFlowInstance


@dataclass(frozen=True)
class VerificationResult:
    status: str
    errors: tuple[str, ...]
    objective: int | None
    total_tour_length: int | None


def verify_decoded_result(
    instance: RootedFlowInstance,
    result: DecodedResult,
) -> VerificationResult:
    if result.instance_identity != instance.instance_identity:
        return VerificationResult("INVALID", ("instance identity mismatch",), None, None)
    if result.source_sha256 != instance.source_sha256:
        return VerificationResult("INVALID", ("source SHA-256 mismatch",), None, None)
    if len(result.tours) != instance.robots:
        return VerificationResult("INVALID", (f"expected {instance.robots} tours",), None, None)

    errors: list[str] = []
    lengths: list[int] = []
    swept: set[tuple[int, int]] = set()
    for tour in result.tours:
        if not tour.points:
            errors.append(f"robot {tour.robot} has no points")
            continue
        length = 0
        points = tour.points
        for point in points:
            if type(point) is not tuple or len(point) != 2:
                errors.append(f"robot {tour.robot} has invalid point {point}")
                continue
            if type(point[0]) is not int or type(point[1]) is not int:
                errors.append(f"robot {tour.robot} has non-integer coordinate")
        for start, end in zip(points, points[1:] + (points[0],)):
            dx = end[0] - start[0]
            dy = end[1] - start[1]
            if dx != 0 and dy != 0:
                errors.append(f"robot {tour.robot} has diagonal edge")
            length += abs(dx) + abs(dy)
            x, y = start
            sx = 1 if end[0] > start[0] else -1 if end[0] < start[0] else 0
            sy = 1 if end[1] > start[1] else -1 if end[1] < start[1] else 0
            for _ in range(abs(dx) + abs(dy)):
                for offset in instance.cutter_offsets:
                    swept.add((x + offset[0], y + offset[1]))
                x += sx
                y += sy
            for offset in instance.cutter_offsets:
                swept.add((end[0] + offset[0], end[1] + offset[1]))
        if length != tour.length:
            errors.append(f"robot {tour.robot} recomputed length {length} differs from {tour.length}")
        lengths.append(length)

    missing = instance.target_cells - swept
    if missing:
        errors.append(f"uncovered target cells: {sorted(missing)}")
    objective = max(lengths, default=0)
    if objective != result.objective:
        errors.append(f"decoded objective {result.objective} differs from recomputed objective {objective}")
    if errors:
        return VerificationResult("INVALID", tuple(sorted(errors)), objective, sum(lengths))
    return VerificationResult("VALID", (), objective, sum(lengths))


def verify_official_pyutils(
    instance: RootedFlowInstance,
    result: DecodedResult,
) -> VerificationResult:
    try:
        from cgshop2027_pyutils.io import read_instance
        from cgshop2027_pyutils.schemas import CGSHOP2027Solution
        from cgshop2027_pyutils.verify import check_for_errors
    except Exception as error:
        return VerificationResult("INDETERMINATE", (f"pyutils import unavailable: {type(error).__name__}",), None, None)

    tours = []
    for tour in result.tours:
        tours.append({"x": [p[0] for p in tour.points], "y": [p[1] for p in tour.points]})
    try:
        solution = CGSHOP2027Solution(
            instance_uid=instance.instance_identity,
            tours=tours,
        )
    except Exception as error:
        return VerificationResult("INVALID", (f"official solution schema rejected: {type(error).__name__}: {error}",), None, None)

    try:
        import importlib.metadata as metadata
        if metadata.version("cgshop2027-pyutils") != "0.2.0":
            return VerificationResult("INDETERMINATE", ("distribution version does not match pinned 0.2.0",), None, None)
    except Exception:
        pass

    # No instance JSON object is constructed here because P2 has no official instance file.
    # This adapter contract reports that live verification cannot be completed.
    return VerificationResult(
        "INDETERMINATE",
        ("official instance object is unavailable; exact official feasibility integration requires a canonical instance object",),
        None,
        None,
    )
