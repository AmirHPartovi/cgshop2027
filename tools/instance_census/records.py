"""Strict schema-versioned instance records and canonical JSONL handling."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import PurePosixPath
from typing import Any, Iterable

from tools.instance_census.geometry import GeometrySummary
from tools.instance_census.model_counts import ModelSizeCounts, count_model_sizes

SCHEMA_VERSION = 2
CONSTRAINT_FAMILIES = (
    "coverage",
    "root_selection",
    "root_to_visited_linking",
    "euler_balance",
    "arc_activation",
    "arc_endpoint_linking",
    "visited_support",
    "root_supply_linearization",
    "root_supply_definition",
    "flow_conservation",
    "flow_capacity",
    "makespan",
    "binary_upper_bound",
)

_INSTANCE_FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.instance\.json\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")


class RecordError(ValueError):
    """Raised when a census record is malformed or inconsistent."""


def sha256_file(path: Any) -> str:
    """Return a file's SHA-256 without loading it all into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _family_payload(counts: Any) -> dict[str, dict[str, int]]:
    return {
        family: {
            "rows": getattr(counts, family).rows,
            "nonzeros": getattr(counts, family).nonzeros,
        }
        for family in CONSTRAINT_FAMILIES
    }


def _representation_payload(representation: Any) -> dict[str, Any]:
    variables = representation.variables
    constraints = representation.constraints
    return {
        "variables": {
            "binary": variables.binary,
            "general_integer": variables.general_integer,
            "continuous": variables.continuous,
            "total": variables.total,
        },
        "constraints_by_family": _family_payload(constraints),
        "total_rows": constraints.total_rows,
        "total_nonzeros": constraints.total_nonzeros,
    }


def model_payload(counts: ModelSizeCounts) -> dict[str, Any]:
    """Project A1's immutable result objects into the version-2 model schema."""
    return {
        "binary_upper_bound_required": counts.binary_upper_bound_required,
        "general_integer": _representation_payload(counts.general_integer),
        "binary_encoded": _representation_payload(counts.binary_encoded),
    }


def build_record(
    *,
    file_name: str,
    instance_uid: str,
    source_sha256: str,
    source_size_bytes: int,
    robots: int,
    geometry: GeometrySummary,
) -> dict[str, Any]:
    """Build and validate one JSON-compatible record using the A1 counter."""
    counts = count_model_sizes(
        robots,
        geometry.target_cells,
        geometry.cutter_cells,
        geometry.grid_width,
        geometry.grid_height,
        expected_N=geometry.vertices,
        expected_A=geometry.directed_arcs_formula,
        expected_D=geometry.diameter_bound,
        expected_I_per_robot=geometry.coverage_incidences_per_robot,
    )
    dimensions = counts.dimensions
    record = {
        "schema_version": SCHEMA_VERSION,
        "file": file_name,
        "instance_uid": instance_uid,
        "source": {
            "relative_path": file_name,
            "sha256": source_sha256,
            "size_bytes": source_size_bytes,
        },
        "robots": robots,
        "geometry": {
            "M": geometry.target_cells,
            "P": geometry.cutter_cells,
            "region_bounds": list(geometry.region_bounds),
            "cutter_relative_bounds": list(geometry.cutter_relative_bounds),
            "center_domain_bounds": list(geometry.center_domain_bounds),
            "Nx": geometry.grid_width,
            "Ny": geometry.grid_height,
            "N": dimensions.vertices,
            "A_formula": dimensions.directed_arcs,
            "D": dimensions.diameter_bound,
            "U": dimensions.makespan_upper_bound,
            "B": dimensions.multiplicity_bits,
            "I_per_robot": dimensions.coverage_incidences_per_robot,
            "I_coverage_total": dimensions.coverage_incidences_total,
            "coverage_min": geometry.coverage_min,
            "coverage_max": geometry.coverage_max,
            "targets_fewest": geometry.targets_fewest,
            "targets_most": geometry.targets_most,
        },
        "model": model_payload(counts),
    }
    return validate_record(record)


def _require_exact_keys(value: Any, keys: set[str], context: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise RecordError(f"{context} must be an object")
    actual = set(value)
    missing, extra = keys - actual, actual - keys
    if missing or extra:
        raise RecordError(
            f"{context} fields mismatch; missing={sorted(missing)}, "
            f"unknown={sorted(extra)}"
        )
    return value


def _integer(value: Any, name: str, minimum: int = 0) -> int:
    if type(value) is not int:
        raise RecordError(f"{name} must be an integer")
    if value < minimum:
        raise RecordError(f"{name} must be at least {minimum}")
    return value


def _nonempty_string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise RecordError(f"{name} must be a nonempty string")
    return value


def _bounds(value: Any, name: str) -> tuple[int, int, int, int]:
    if type(value) is not list or len(value) != 4:
        raise RecordError(f"{name} must be a four-integer inclusive bounds list")
    for index, item in enumerate(value):
        if type(item) is not int:
            raise RecordError(f"{name}[{index}] must be an integer coordinate")
    result = (value[0], value[1], value[2], value[3])
    if result[0] > result[2] or result[1] > result[3]:
        raise RecordError(f"{name} has reversed bounds")
    return result  # type: ignore[return-value]


def _record_from_value(value: Any) -> tuple[dict[str, Any], ModelSizeCounts]:
    record = _require_exact_keys(
        value,
        {"schema_version", "file", "instance_uid", "source", "robots", "geometry", "model"},
        "record",
    )
    if _integer(record["schema_version"], "schema_version", 1) != SCHEMA_VERSION:
        raise RecordError(f"unsupported schema_version: {record['schema_version']}")

    file_name = _nonempty_string(record["file"], "file")
    if not _INSTANCE_FILENAME.fullmatch(file_name) or PurePosixPath(file_name).name != file_name:
        raise RecordError("file must be a basename ending in .instance.json")
    uid = _nonempty_string(record["instance_uid"], "instance_uid")
    robots = _integer(record["robots"], "robots", 1)

    source = _require_exact_keys(
        record["source"], {"relative_path", "sha256", "size_bytes"}, "source"
    )
    relative_path = _nonempty_string(source["relative_path"], "source.relative_path")
    pure_path = PurePosixPath(relative_path)
    if (
        pure_path.is_absolute()
        or relative_path != file_name
        or ".." in pure_path.parts
        or "\\" in relative_path
    ):
        raise RecordError("source.relative_path must be the selected basename")
    source_hash = _nonempty_string(source["sha256"], "source.sha256")
    if not _SHA256.fullmatch(source_hash):
        raise RecordError("source.sha256 must be 64 lowercase hexadecimal characters")
    _integer(source["size_bytes"], "source.size_bytes")

    geometry = _require_exact_keys(
        record["geometry"],
        {
            "M", "P", "region_bounds", "cutter_relative_bounds",
            "center_domain_bounds", "Nx", "Ny", "N", "A_formula", "D", "U", "B",
            "I_per_robot", "I_coverage_total", "coverage_min", "coverage_max",
            "targets_fewest", "targets_most",
        },
        "geometry",
    )
    target_cells = _integer(geometry["M"], "geometry.M", 1)
    cutter_cells = _integer(geometry["P"], "geometry.P", 1)
    region_bounds = _bounds(geometry["region_bounds"], "geometry.region_bounds")
    cutter_bounds = _bounds(
        geometry["cutter_relative_bounds"], "geometry.cutter_relative_bounds"
    )
    center_bounds = _bounds(
        geometry["center_domain_bounds"], "geometry.center_domain_bounds"
    )
    width = _integer(geometry["Nx"], "geometry.Nx", 1)
    height = _integer(geometry["Ny"], "geometry.Ny", 1)
    for field in ("N", "A_formula", "D", "U", "B", "I_per_robot",
                  "I_coverage_total", "coverage_min", "coverage_max",
                  "targets_fewest", "targets_most"):
        _integer(geometry[field], f"geometry.{field}", 1 if field in {
            "N", "I_per_robot", "I_coverage_total", "coverage_min", "coverage_max",
            "targets_fewest", "targets_most",
        } else 0)

    expected_center_bounds = (
        region_bounds[0] - cutter_bounds[2],
        region_bounds[1] - cutter_bounds[3],
        region_bounds[2] - cutter_bounds[0],
        region_bounds[3] - cutter_bounds[1],
    )
    if center_bounds != expected_center_bounds:
        raise RecordError("center-domain bounds do not match region/cutter bounds")
    if width != center_bounds[2] - center_bounds[0] + 1:
        raise RecordError("geometry.Nx does not match center-domain bounds")
    if height != center_bounds[3] - center_bounds[1] + 1:
        raise RecordError("geometry.Ny does not match center-domain bounds")
    if geometry["coverage_min"] != cutter_cells or geometry["coverage_max"] != cutter_cells:
        raise RecordError("coverage extrema must equal the unique cutter-cell count")
    if geometry["targets_fewest"] != target_cells or geometry["targets_most"] != target_cells:
        raise RecordError("every target must attain both exact coverage extrema")

    try:
        counts = count_model_sizes(
            robots,
            target_cells,
            cutter_cells,
            width,
            height,
            expected_N=geometry["N"],
            expected_A=geometry["A_formula"],
            expected_D=geometry["D"],
            expected_U=geometry["U"],
            expected_B=geometry["B"],
            expected_I_per_robot=geometry["I_per_robot"],
            expected_I_coverage_total=geometry["I_coverage_total"],
        )
    except (TypeError, ValueError) as error:
        raise RecordError(f"geometry is inconsistent with A1 model dimensions: {error}") from error

    expected_model = model_payload(counts)
    model = _require_exact_keys(
        record["model"],
        {"binary_upper_bound_required", "general_integer", "binary_encoded"},
        "model",
    )
    if type(model["binary_upper_bound_required"]) is not bool:
        raise RecordError("model.binary_upper_bound_required must be a boolean")
    for representation_name in ("general_integer", "binary_encoded"):
        representation = _require_exact_keys(
            model[representation_name],
            {
                "variables",
                "constraints_by_family",
                "total_rows",
                "total_nonzeros",
            },
            f"model.{representation_name}",
        )
        variables = _require_exact_keys(
            representation["variables"],
            {"binary", "general_integer", "continuous", "total"},
            f"model.{representation_name}.variables",
        )
        for name, count in variables.items():
            _integer(count, f"model.{representation_name}.variables.{name}")
        families = _require_exact_keys(
            representation["constraints_by_family"],
            set(CONSTRAINT_FAMILIES),
            f"model.{representation_name}.constraints_by_family",
        )
        for family_name, family in families.items():
            family = _require_exact_keys(
                family,
                {"rows", "nonzeros"},
                f"model.{representation_name}.{family_name}",
            )
            _integer(family["rows"], f"{family_name}.rows")
            _integer(family["nonzeros"], f"{family_name}.nonzeros")
        _integer(representation["total_rows"], f"{representation_name}.total_rows")
        _integer(
            representation["total_nonzeros"],
            f"{representation_name}.total_nonzeros",
        )
    if model != expected_model:
        raise RecordError("serialized model counts differ from a fresh A1 calculation")
    return record, counts


def validate_record(value: Any) -> dict[str, Any]:
    """Validate a version-2 record, including all derived A1 model counts."""
    record, _ = _record_from_value(value)
    return record


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise RecordError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def parse_json(text: str, context: str) -> Any:
    try:
        return json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except (json.JSONDecodeError, RecordError) as error:
        raise RecordError(f"{context}: {error}") from error


def dumps_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def dumps_jsonl(records: Iterable[dict[str, Any]]) -> str:
    validated = [validate_record(record) for record in records]
    filenames = [record["file"] for record in validated]
    if len(set(filenames)) != len(filenames):
        raise RecordError("duplicate instance filenames in JSONL records")
    if not validated:
        raise RecordError("cannot serialize an empty record set")
    return "".join(dumps_json(record) + "\n" for record in validated)


def loads_jsonl(text: str) -> list[dict[str, Any]]:
    if not text or not text.endswith("\n"):
        raise RecordError("JSONL must be nonempty and end with a newline")
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line:
            raise RecordError(f"blank JSONL line at line {line_number}")
        value = parse_json(line, f"JSONL line {line_number}")
        records.append(validate_record(value))
    filenames = [record["file"] for record in records]
    if len(set(filenames)) != len(filenames):
        raise RecordError("duplicate instance filenames in JSONL records")
    return records
