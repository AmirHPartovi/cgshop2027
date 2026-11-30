"""Guarded normalization of raw solver values into rooted-flow IR assignments."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from numbers import Real
from types import MappingProxyType
from typing import Literal

from .ir import LinearModel


_MAX_DIAGNOSTICS = 20
_MAX_DIAGNOSTIC_LENGTH = 500


@dataclass(frozen=True)
class NormalizationPolicy:
    integrality_tolerance: float = 1e-6
    bound_tolerance: float = 1e-8
    solver_feasibility_tolerance: float | None = None
    objective_tolerance: float = 1e-7

    def __post_init__(self) -> None:
        for name in (
            "integrality_tolerance",
            "bound_tolerance",
            "objective_tolerance",
        ):
            _validate_tolerance(name, getattr(self, name))
        if self.integrality_tolerance >= 0.5:
            raise ValueError("integrality_tolerance must be less than 0.5")
        if self.solver_feasibility_tolerance is not None:
            _validate_tolerance(
                "solver_feasibility_tolerance",
                self.solver_feasibility_tolerance,
            )


@dataclass(frozen=True)
class AssignmentNormalizationResult:
    status: Literal["ACCEPTED", "REJECTED", "INDETERMINATE"]
    assignment: Mapping[str, int | float] | None
    objective_value: int | float | None
    errors: tuple[str, ...]


def _validate_tolerance(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite nonnegative number")
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"{name} must be a finite nonnegative number") from None
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{name} must be a finite nonnegative number")


def _finite_real(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _bounded_errors(errors: list[str]) -> tuple[str, ...]:
    result = tuple(
        error[:_MAX_DIAGNOSTIC_LENGTH]
        + ("..." if len(error) > _MAX_DIAGNOSTIC_LENGTH else "")
        for error in errors[:_MAX_DIAGNOSTICS]
    )
    if len(errors) > _MAX_DIAGNOSTICS:
        return result + (f"{len(errors) - _MAX_DIAGNOSTICS} further errors omitted",)
    return result


def _linear_value(coefficients: Mapping[str, int], assignment: Mapping[str, int | float]) -> int | float:
    terms = [
        coefficient * assignment[variable_id]
        for variable_id, coefficient in sorted(coefficients.items())
    ]
    if all(type(term) is int for term in terms):
        return sum(terms)
    try:
        return math.fsum(float(term) for term in terms)
    except (OverflowError, ValueError):
        return math.inf


def normalize_assignment(
    model: LinearModel,
    raw_values: Mapping[str, object],
    *,
    solver_objective: object | None = None,
    policy: NormalizationPolicy | None = None,
) -> AssignmentNormalizationResult:
    """Normalize solver values without weakening discrete or IR semantics.

    Continuous values are preserved as floats. The solver's row-feasibility
    tolerance must be supplied in ``policy`` when nonzero row residuals are to
    be accepted; it is never inferred from integrality or bound tolerances.
    """
    selected_policy = policy or NormalizationPolicy()
    model_variable_ids = set(model.variables)
    supplied_keys = set(raw_values)
    unknown = sorted((repr(key) for key in supplied_keys - model_variable_ids))
    missing = sorted(model_variable_ids - supplied_keys)
    if unknown:
        return AssignmentNormalizationResult(
            "REJECTED",
            None,
            None,
            _bounded_errors([f"unknown assignment variables: {unknown[:10]}"]),
        )
    if missing:
        return AssignmentNormalizationResult(
            "INDETERMINATE",
            None,
            None,
            _bounded_errors([f"assignment is missing variables: {missing[:10]}"]),
        )

    normalized: dict[str, int | float] = {}
    errors: list[str] = []
    for variable_id, variable in sorted(model.variables.items()):
        value = _finite_real(raw_values[variable_id])
        if value is None:
            errors.append(f"{variable_id} is not a finite real solver value")
            continue

        if value < variable.lower_bound:
            if variable.lower_bound - value <= selected_policy.bound_tolerance:
                value = float(variable.lower_bound)
            else:
                errors.append(
                    f"{variable_id}={value!r} is below lower bound "
                    f"{variable.lower_bound} by more than bound tolerance"
                )
                continue
        if variable.upper_bound is not None and value > variable.upper_bound:
            if value - variable.upper_bound <= selected_policy.bound_tolerance:
                value = float(variable.upper_bound)
            else:
                errors.append(
                    f"{variable_id}={value!r} is above upper bound "
                    f"{variable.upper_bound} by more than bound tolerance"
                )
                continue

        if variable.domain in {"binary", "general_integer"}:
            nearest_integer = round(value)
            if abs(value - nearest_integer) > selected_policy.integrality_tolerance:
                errors.append(
                    f"{variable_id}={value!r} is not within integrality tolerance "
                    f"of an integer"
                )
                continue
            integer_value = int(nearest_integer)
            if (
                integer_value < variable.lower_bound
                or variable.upper_bound is not None
                and integer_value > variable.upper_bound
            ):
                errors.append(f"{variable_id} normalized value violates its bounds")
                continue
            if variable.domain == "binary" and integer_value not in (0, 1):
                errors.append(f"{variable_id} normalized binary value is not 0 or 1")
                continue
            normalized[variable_id] = integer_value
        else:
            if value < variable.lower_bound or (
                variable.upper_bound is not None and value > variable.upper_bound
            ):
                errors.append(f"{variable_id} normalized continuous value violates its bounds")
                continue
            normalized[variable_id] = value

    if errors:
        return AssignmentNormalizationResult(
            "REJECTED", None, None, _bounded_errors(errors)
        )

    rejected_rows: list[str] = []
    indeterminate_rows: list[str] = []
    for constraint_id, constraint in sorted(model.constraints.items()):
        left = _linear_value(constraint.coefficients, normalized)
        if not math.isfinite(float(left)):
            rejected_rows.append(f"{constraint_id} has a non-finite normalized row value")
            continue
        if constraint.sense == "=":
            violation = abs(left - constraint.rhs)
        elif constraint.sense == "<=":
            violation = max(0, left - constraint.rhs)
        else:
            violation = max(0, constraint.rhs - left)
        if violation == 0:
            continue
        if selected_policy.solver_feasibility_tolerance is None:
            indeterminate_rows.append(
                f"{constraint_id} has residual {violation!r}; solver feasibility "
                "tolerance was not supplied"
            )
        elif violation > selected_policy.solver_feasibility_tolerance:
            rejected_rows.append(
                f"{constraint_id} residual {violation!r} exceeds solver feasibility "
                f"tolerance {selected_policy.solver_feasibility_tolerance!r}"
            )
    if rejected_rows:
        return AssignmentNormalizationResult(
            "REJECTED", None, None, _bounded_errors(rejected_rows)
        )
    if indeterminate_rows:
        return AssignmentNormalizationResult(
            "INDETERMINATE", None, None, _bounded_errors(indeterminate_rows)
        )

    objective_terms = {
        variable_id: coefficient
        for variable_id, coefficient in model.objective.coefficients.items()
    }
    objective_value = (
        _linear_value(objective_terms, normalized) + model.objective.constant
    )
    if not math.isfinite(float(objective_value)):
        return AssignmentNormalizationResult(
            "REJECTED", None, None, ("normalized objective is non-finite",)
        )

    if solver_objective is not None:
        reported_objective = _finite_real(solver_objective)
        if reported_objective is None:
            return AssignmentNormalizationResult(
                "REJECTED",
                None,
                None,
                ("solver objective is not a finite real number",),
            )
        if abs(reported_objective - objective_value) > selected_policy.objective_tolerance:
            return AssignmentNormalizationResult(
                "REJECTED",
                None,
                None,
                (
                    f"solver objective {reported_objective!r} differs from "
                    f"recomputed objective {objective_value!r} by more than "
                    f"{selected_policy.objective_tolerance!r}",
                ),
            )

    return AssignmentNormalizationResult(
        "ACCEPTED",
        MappingProxyType(dict(sorted(normalized.items()))),
        objective_value,
        (),
    )
