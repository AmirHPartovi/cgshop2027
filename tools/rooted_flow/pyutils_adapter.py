"""Narrow official pyutils27 feasibility-checking adapter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .decoder import DecodedResult
from .graph import RootedFlowInstance


@dataclass(frozen=True)
class OfficialCheckResult:
    status: str
    errors: tuple[str, ...]
    optimality_claim: str


def official_feasibility_check(
    instance: RootedFlowInstance,
    result: DecodedResult,
) -> OfficialCheckResult:
    try:
        import importlib.metadata as metadata
        distribution_version = metadata.version("cgshop2027-pyutils")
        from cgshop2027_pyutils.schemas import CGSHOP2027Solution
    except Exception as error:
        return OfficialCheckResult(
            "INDETERMINATE",
            (f"official pyutils unavailable: {type(error).__name__}: {error}",),
            "NOT_AN_OPTIMALITY_CERTIFICATE",
        )
    if distribution_version != "0.2.0":
        return OfficialCheckResult(
            "INDETERMINATE",
            (f"unexpected pyutils distribution version: {distribution_version}",),
            "NOT_AN_OPTIMALITY_CERTIFICATE",
        )
    tours = [
        {"x": [point[0] for point in tour.points], "y": [point[1] for point in tour.points]}
        for tour in result.tours
    ]
    try:
        solution = CGSHOP2027Solution(instance_uid=instance.instance_identity, tours=tours)
    except Exception as error:
        return OfficialCheckResult(
            "INVALID",
            (f"official solution schema rejected: {type(error).__name__}: {error}",),
            "NOT_AN_OPTIMALITY_CERTIFICATE",
        )

    # Exact instance object construction and live file validation require the
    # canonical official instance JSON; P2 exposes this as an integration point.
    return OfficialCheckResult(
        "INDETERMINATE",
        ("official_solution_schema_constructed_but_instance_object_unavailable",),
        "NOT_AN_OPTIMALITY_CERTIFICATE",
    )
