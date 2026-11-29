"""Narrow pinned official pyutils synthetic verifier adapter."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class OfficialSyntheticResult:
    status: str
    errors: tuple[str, ...]


def check_official_synthetic(instance_object: object, solution_object: object) -> OfficialSyntheticResult:
    try:
        from cgshop2027_pyutils.verify import check_for_errors
    except Exception as error:
        return OfficialSyntheticResult("INDETERMINATE", (f"{type(error).__name__}: {error}",))
    try:
        errors = check_for_errors(instance_object, solution_object)
    except Exception as error:
        return OfficialSyntheticResult("INDETERMINATE", (f"{type(error).__name__}: {error}",))
    if errors:
        return OfficialSyntheticResult("INVALID", tuple(errors))
    return OfficialSyntheticResult("VALID", ())
