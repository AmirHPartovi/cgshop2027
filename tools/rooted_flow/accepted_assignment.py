"""Create the explicit handoff document for native decoding.

The caller must pass the result returned by ``normalize_assignment`` and the
native model fingerprint for the same canonical model.
"""

from __future__ import annotations

import math
import re
from typing import Any

from .ir import LinearModel
from .normalization import AssignmentNormalizationResult, NormalizationPolicy


_CONTRACT = "cgshop2027-rooted-flow-accepted-assignment"
_FINGERPRINT = re.compile(r"[0-9a-f]{64}\Z")


def accepted_assignment_document(
    model: LinearModel,
    normalized: AssignmentNormalizationResult,
    policy: NormalizationPolicy,
    model_fingerprint: str,
) -> dict[str, Any]:
    """Build the native decoder envelope only from an accepted normalized result."""
    if normalized.status != "ACCEPTED":
        raise ValueError(
            f"native decoding requires ACCEPTED normalization, got {normalized.status}"
        )
    if normalized.assignment is None or normalized.objective_value is None:
        raise ValueError("accepted normalization is missing its assignment or objective")
    if normalized.errors:
        raise ValueError("accepted normalization unexpectedly contains diagnostics")
    if not isinstance(model_fingerprint, str) or not _FINGERPRINT.fullmatch(model_fingerprint):
        raise ValueError("native model fingerprint must be 64 lowercase hexadecimal characters")
    if set(normalized.assignment) != set(model.variables):
        raise ValueError("accepted normalized assignment is incomplete or contains unknown variables")

    if type(normalized.objective_value) not in (int, float):
        raise ValueError("accepted normalized objective must be numeric")
    try:
        objective = float(normalized.objective_value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("accepted normalized objective must be finite") from None
    if not math.isfinite(objective):
        raise ValueError("accepted normalized objective must be finite")
    for variable_id, variable in model.variables.items():
        value = normalized.assignment[variable_id]
        if variable.domain in {"binary", "general_integer"}:
            if type(value) is not int:
                raise ValueError(f"normalized discrete variable {variable_id} is not an integer")
        elif type(value) not in (int, float):
            raise ValueError(f"normalized continuous variable {variable_id} is not numeric")
        if variable.domain == "continuous" and type(value) is not float:
            raise ValueError(
                f"normalized continuous variable {variable_id} must retain its float type"
            )
        if type(value) is float and not math.isfinite(value):
            raise ValueError(f"normalized variable {variable_id} is not finite")
        numeric = value
        if numeric < variable.lower_bound or (
            variable.upper_bound is not None and numeric > variable.upper_bound
        ):
            raise ValueError(f"normalized variable {variable_id} violates its bounds")

    return {
        "contract": _CONTRACT,
        "version": 1,
        "normalizer": "tools.rooted_flow.normalization.normalize_assignment",
        "model_fingerprint": model_fingerprint,
        "instance_identity": model.instance_identity,
        "source_sha256": model.source_sha256,
        "normalization": {
            "status": normalized.status,
            "objective_value": normalized.objective_value,
            "errors": list(normalized.errors),
            "policy": {
                "integrality_tolerance": policy.integrality_tolerance,
                "bound_tolerance": policy.bound_tolerance,
                "solver_feasibility_tolerance": policy.solver_feasibility_tolerance,
                "objective_tolerance": policy.objective_tolerance,
            },
            "assignment": dict(normalized.assignment),
        },
    }
