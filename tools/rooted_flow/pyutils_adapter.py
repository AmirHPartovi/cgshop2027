"""Verify decoded rooted-flow tours against their original official instance."""

from __future__ import annotations

import hashlib
import importlib.metadata
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .decoder import DecodedResult
from .graph import RootedFlowInstance


_SUPPORTED_DISTRIBUTION_VERSION = "0.2.0"
_MAX_DIAGNOSTIC_LENGTH = 1000
_MAX_CHECKER_ERRORS = 20


@dataclass(frozen=True)
class OfficialCheckResult:
    status: Literal[
        "VERIFIED", "REJECTED", "INDETERMINATE", "OBJECTIVE_MISMATCH"
    ]
    errors: tuple[str, ...]
    optimality_claim: str = "NOT_AN_OPTIMALITY_CERTIFICATE"
    canonical_instance_uid: str | None = None
    source_sha256: str | None = None
    official_objective: int | None = None
    local_objective: int | None = None
    distribution_version: str | None = None
    module_version: str | None = None


def _diagnostic(label: str, error: BaseException) -> str:
    message = str(error).replace("\n", " ")
    if len(message) > _MAX_DIAGNOSTIC_LENGTH:
        message = message[:_MAX_DIAGNOSTIC_LENGTH] + "..."
    return f"{label}: {type(error).__name__}: {message}"


def _indeterminate(
    message: str,
    *,
    source_sha256: str | None = None,
    canonical_instance_uid: str | None = None,
    distribution_version: str | None = None,
    module_version: str | None = None,
) -> OfficialCheckResult:
    return OfficialCheckResult(
        status="INDETERMINATE",
        errors=(message,),
        source_sha256=source_sha256,
        canonical_instance_uid=canonical_instance_uid,
        distribution_version=distribution_version,
        module_version=module_version,
    )


def official_feasibility_check(
    canonical_instance_path: str | Path | None,
    instance: RootedFlowInstance,
    result: DecodedResult,
) -> OfficialCheckResult:
    """Run the pinned official checker on the original serialized instance.

    The rooted-flow instance is only checked against the canonical source; it
    is never used to recreate the official polygon instance passed to pyutils.
    """
    if canonical_instance_path is None:
        return _indeterminate("canonical instance source path is required")

    try:
        source_path = Path(canonical_instance_path).expanduser()
        source_bytes = source_path.read_bytes()
    except (OSError, TypeError, ValueError) as error:
        return _indeterminate(_diagnostic("canonical instance source unavailable", error))
    source_sha256 = hashlib.sha256(source_bytes).hexdigest()

    try:
        distribution_version = importlib.metadata.version("cgshop2027-pyutils")
        import cgshop2027_pyutils
        from cgshop2027_pyutils.grid import rasterize, rasterize_ring
        from cgshop2027_pyutils.io import read_instance
        from cgshop2027_pyutils.schemas import CGSHOP2027Solution, CutterTour
        from cgshop2027_pyutils.verify import check_for_errors
    except Exception as error:
        return _indeterminate(
            _diagnostic("official pyutils unavailable", error),
            source_sha256=source_sha256,
        )
    module_version = getattr(cgshop2027_pyutils, "__version__", None)
    if distribution_version != _SUPPORTED_DISTRIBUTION_VERSION:
        return _indeterminate(
            f"unsupported official pyutils distribution version {distribution_version!r}; "
            f"expected {_SUPPORTED_DISTRIBUTION_VERSION}",
            source_sha256=source_sha256,
            distribution_version=distribution_version,
            module_version=module_version,
        )

    try:
        official_instance = read_instance(io.BytesIO(source_bytes))
    except Exception as error:
        return _indeterminate(
            _diagnostic("official instance reader rejected canonical source", error),
            source_sha256=source_sha256,
            distribution_version=distribution_version,
            module_version=module_version,
        )

    canonical_uid = official_instance.instance_uid
    provenance_errors: list[str] = []
    if instance.instance_identity != canonical_uid:
        provenance_errors.append(
            f"rooted-flow UID {instance.instance_identity!r} does not match canonical UID {canonical_uid!r}"
        )
    if result.instance_identity != canonical_uid:
        provenance_errors.append(
            f"decoded UID {result.instance_identity!r} does not match canonical UID {canonical_uid!r}"
        )
    if instance.source_sha256 != source_sha256:
        provenance_errors.append(
            "rooted-flow source SHA-256 does not match canonical source bytes"
        )
    if result.source_sha256 != source_sha256:
        provenance_errors.append(
            "decoded source SHA-256 does not match canonical source bytes"
        )
    if instance.robots != official_instance.number_of_cutters:
        provenance_errors.append(
            "rooted-flow robot count does not match canonical cutter count"
        )
    try:
        official_targets = frozenset(rasterize(official_instance.region_to_cover).cells())
        center_x, center_y = official_instance.cutter_center
        official_offsets = frozenset(
            rasterize_ring(official_instance.cutter)
            .translated(-center_x, -center_y)
            .cells()
        )
    except Exception as error:
        return _indeterminate(
            _diagnostic("official instance geometry could not be rasterized", error),
            source_sha256=source_sha256,
            canonical_instance_uid=canonical_uid,
            distribution_version=distribution_version,
            module_version=module_version,
        )
    if instance.target_cells != official_targets:
        provenance_errors.append(
            "rooted-flow target cells do not match canonical instance rasterization"
        )
    if instance.cutter_offsets != official_offsets:
        provenance_errors.append(
            "rooted-flow cutter offsets do not match canonical instance rasterization"
        )
    if provenance_errors:
        return OfficialCheckResult(
            status="INDETERMINATE",
            errors=tuple(provenance_errors),
            canonical_instance_uid=canonical_uid,
            source_sha256=source_sha256,
            distribution_version=distribution_version,
            module_version=module_version,
        )

    tours = []
    try:
        for tour in result.tours:
            points = tour.points
            if not points:
                raise ValueError(f"robot {tour.robot} has an empty decoded tour")
            if len(points) > 1:
                if points[0] != points[-1]:
                    raise ValueError(f"robot {tour.robot} decoded tour is not explicitly closed")
                points = points[:-1]
            tours.append(
                CutterTour(
                    x=[point[0] for point in points],
                    y=[point[1] for point in points],
                )
            )
        solution = CGSHOP2027Solution(
            instance_uid=canonical_uid,
            tours=tours,
        )
    except Exception as error:
        return OfficialCheckResult(
            status="REJECTED",
            errors=(_diagnostic("official solution schema rejected decoded route", error),),
            canonical_instance_uid=canonical_uid,
            source_sha256=source_sha256,
            distribution_version=distribution_version,
            module_version=module_version,
        )

    try:
        checker_errors = check_for_errors(official_instance, solution)
    except Exception as error:
        return _indeterminate(
            _diagnostic("official checker failed", error),
            source_sha256=source_sha256,
            canonical_instance_uid=canonical_uid,
            distribution_version=distribution_version,
            module_version=module_version,
        )
    if not isinstance(checker_errors, list) or any(
        not isinstance(error, str) for error in checker_errors
    ):
        return _indeterminate(
            "official checker returned an unexpected result; expected list[str]",
            source_sha256=source_sha256,
            canonical_instance_uid=canonical_uid,
            distribution_version=distribution_version,
            module_version=module_version,
        )
    if checker_errors:
        bounded_errors = tuple(
            error[:_MAX_DIAGNOSTIC_LENGTH]
            + ("..." if len(error) > _MAX_DIAGNOSTIC_LENGTH else "")
            for error in checker_errors[:_MAX_CHECKER_ERRORS]
        )
        if len(checker_errors) > _MAX_CHECKER_ERRORS:
            bounded_errors += (f"{len(checker_errors) - _MAX_CHECKER_ERRORS} further checker errors omitted",)
        return OfficialCheckResult(
            status="REJECTED",
            errors=bounded_errors,
            canonical_instance_uid=canonical_uid,
            source_sha256=source_sha256,
            official_objective=solution.max_tour_length,
            distribution_version=distribution_version,
            module_version=module_version,
        )

    from .verifier import verify_decoded_result

    local = verify_decoded_result(instance, result)
    official_objective = solution.max_tour_length
    if (
        result.objective != official_objective
        or local.objective != official_objective
    ):
        return OfficialCheckResult(
            status="OBJECTIVE_MISMATCH",
            errors=(
                f"official max_tour_length {official_objective} differs from "
                f"decoded objective {result.objective} or locally recomputed objective "
                f"{local.objective}",
            ),
            canonical_instance_uid=canonical_uid,
            source_sha256=source_sha256,
            official_objective=official_objective,
            local_objective=local.objective,
            distribution_version=distribution_version,
            module_version=module_version,
        )
    if local.status != "VALID":
        return OfficialCheckResult(
            status="INDETERMINATE",
            errors=("official checker accepted the route but local verification disagreed",)
            + local.errors[:_MAX_CHECKER_ERRORS],
            canonical_instance_uid=canonical_uid,
            source_sha256=source_sha256,
            official_objective=official_objective,
            local_objective=local.objective,
            distribution_version=distribution_version,
            module_version=module_version,
        )
    return OfficialCheckResult(
        status="VERIFIED",
        errors=(),
        canonical_instance_uid=canonical_uid,
        source_sha256=source_sha256,
        official_objective=official_objective,
        local_objective=local.objective,
        distribution_version=distribution_version,
        module_version=module_version,
    )
