"""Canonical solver-independent linear-model intermediate representation."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Mapping


VALID_DOMAINS = {"binary", "general_integer", "continuous"}
VALID_SENSES = {"=", "<=", ">="}


def _require_int(name: str, value: object, minimum: int | None = None) -> int:
    if type(value) is not int:
        raise ValueError(f"{name} must be an exact integer")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return value


@dataclass(frozen=True)
class Variable:
    identifier: str
    family: str
    index: tuple[Any, ...]
    domain: str
    lower_bound: int
    upper_bound: int | None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.identifier, str) or not self.identifier:
            raise ValueError("variable identifier must be nonempty")
        if not isinstance(self.family, str) or not self.family:
            raise ValueError("variable family must be nonempty")
        if self.domain not in VALID_DOMAINS:
            raise ValueError(f"invalid variable domain: {self.domain}")
        _require_int("variable lower_bound", self.lower_bound)
        if self.upper_bound is not None:
            _require_int("variable upper_bound", self.upper_bound)
            if self.upper_bound < self.lower_bound:
                raise ValueError("variable upper bound is below lower bound")
        if self.domain == "binary" and (self.lower_bound != 0 or self.upper_bound != 1):
            raise ValueError("binary variable bounds must be [0,1]")
        if self.domain == "general_integer" and self.lower_bound < 0:
            raise ValueError("general-integer lower bound must be nonnegative")


@dataclass(frozen=True)
class Constraint:
    identifier: str
    family: str
    index: tuple[Any, ...]
    coefficients: Mapping[str, int]
    sense: str
    rhs: int
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.identifier, str) or not self.identifier:
            raise ValueError("constraint identifier must be nonempty")
        if not isinstance(self.family, str) or not self.family:
            raise ValueError("constraint family must be nonempty")
        if self.sense not in VALID_SENSES:
            raise ValueError(f"invalid constraint sense: {self.sense}")
        _require_int("constraint rhs", self.rhs)
        for variable_id, coefficient in self.coefficients.items():
            if not isinstance(variable_id, str) or not variable_id:
                raise ValueError("constraint coefficient variable ID must be nonempty")
            _require_int("constraint coefficient", coefficient)
            if coefficient == 0:
                raise ValueError("zero coefficients are not retained in the IR")


@dataclass(frozen=True)
class Objective:
    sense: str
    coefficients: Mapping[str, int]
    constant: int = 0
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.sense not in {"minimize", "maximize"}:
            raise ValueError(f"invalid objective sense: {self.sense}")
        _require_int("objective constant", self.constant)
        for variable_id, coefficient in self.coefficients.items():
            if not isinstance(variable_id, str) or not variable_id:
                raise ValueError("objective coefficient variable ID must be nonempty")
            _require_int("objective coefficient", coefficient)
            if coefficient == 0:
                raise ValueError("zero objective coefficients are not retained")


@dataclass
class LinearModel:
    formulation: str
    instance_identity: str
    source_sha256: str
    specification_version: str
    variables: dict[str, Variable]
    constraints: dict[str, Constraint]
    objective: Objective
    metadata: Mapping[str, Any] = field(default_factory=dict)
    allow_empty_instance_identity: bool = False

    def __post_init__(self) -> None:
        if self.formulation not in {"general_integer", "binary_expanded"}:
            raise ValueError(f"invalid formulation: {self.formulation}")
        if not self.instance_identity and not self.allow_empty_instance_identity:
            raise ValueError("instance identity is required")
        if len(self.source_sha256) != 64:
            raise ValueError("source SHA-256 must contain 64 hexadecimal characters")
        int(self.source_sha256, 16)
        self.validate()

    def validate(self) -> None:
        variable_ids = set(self.variables)
        for variable_id, variable in self.variables.items():
            if variable_id != variable.identifier:
                raise ValueError("variable dictionary key differs from identifier")
        for constraint_id, constraint in self.constraints.items():
            if constraint_id != constraint.identifier:
                raise ValueError("constraint dictionary key differs from identifier")
            for variable_id in constraint.coefficients:
                if variable_id not in variable_ids:
                    raise ValueError(f"constraint references missing variable {variable_id}")
        for variable_id in self.objective.coefficients:
            if variable_id not in variable_ids:
                raise ValueError(f"objective references missing variable {variable_id}")

    def variable_counts(self) -> dict[str, int]:
        counts = {"binary": 0, "general_integer": 0, "continuous": 0, "total": 0}
        for variable in self.variables.values():
            counts[variable.domain] += 1
            counts["total"] += 1
        return counts

    def family_counts(self) -> dict[str, dict[str, int]]:
        variable_families: dict[str, int] = {}
        for variable in self.variables.values():
            variable_families[variable.family] = variable_families.get(variable.family, 0) + 1
        constraint_families: dict[str, dict[str, int]] = {}
        for constraint in self.constraints.values():
            entry = constraint_families.setdefault(constraint.family, {"rows": 0, "nonzeros": 0})
            entry["rows"] += 1
            entry["nonzeros"] += len(constraint.coefficients)
        return {"variables": variable_families, "constraints": constraint_families}

    def canonical_dict(self) -> dict[str, Any]:
        def metadata(value: Mapping[str, Any]) -> dict[str, Any]:
            return dict(sorted(value.items()))
        return {
            "formulation": self.formulation,
            "instance_identity": self.instance_identity,
            "source_sha256": self.source_sha256,
            "specification_version": self.specification_version,
            "variables": [
                {
                    "identifier": variable.identifier,
                    "family": variable.family,
                    "index": list(variable.index),
                    "domain": variable.domain,
                    "lower_bound": variable.lower_bound,
                    "upper_bound": variable.upper_bound,
                    "metadata": metadata(variable.metadata),
                }
                for _, variable in sorted(self.variables.items())
            ],
            "constraints": [
                {
                    "identifier": constraint.identifier,
                    "family": constraint.family,
                    "index": list(constraint.index),
                    "coefficients": dict(sorted(constraint.coefficients.items())),
                    "sense": constraint.sense,
                    "rhs": constraint.rhs,
                    "metadata": metadata(constraint.metadata),
                }
                for _, constraint in sorted(self.constraints.items())
            ],
            "objective": {
                "sense": self.objective.sense,
                "coefficients": dict(sorted(self.objective.coefficients.items())),
                "constant": self.objective.constant,
                "metadata": metadata(self.objective.metadata),
            },
            "metadata": metadata(self.metadata),
        }

    def canonical_json(self) -> str:
        return json.dumps(self.canonical_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    def sha256(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()
