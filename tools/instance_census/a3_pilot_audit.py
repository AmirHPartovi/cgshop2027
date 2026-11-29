"""Independent, pilot-only validation of maintained census records.

This tool is not a production census implementation. It directly reparses a
bounded selection with the official geometry APIs and independently counts
model structure before comparing it with schema-v2 records.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Iterable

from cgshop2027_pyutils.grid import rasterize, rasterize_ring
from cgshop2027_pyutils.io import read_instance

from tools.instance_census.model_counts import count_model_sizes

GEOMETRY_FIELDS = (
    "M", "P", "region_bounds", "cutter_relative_bounds",
    "center_domain_bounds", "Nx", "Ny", "N", "A_formula", "D", "U", "B",
    "I_per_robot", "I_coverage_total", "coverage_min", "coverage_max",
    "targets_fewest", "targets_most",
)
MODEL_FAMILIES = (
    "coverage", "root_selection", "root_to_visited_linking", "euler_balance",
    "arc_activation", "arc_endpoint_linking", "visited_support",
    "root_supply_linearization", "root_supply_definition", "flow_conservation",
    "flow_capacity", "makespan", "binary_upper_bound",
)
EXCLUDED_HISTORICAL_NAMES = frozenset(
    {
        "dke3097_19k_1d6.instance.json",
        "dlb3694_192k_2d9.instance.json",
        "dsj1000_38k_2l3.instance.json",
        "euronight0070000_8749k_3s12.instance.json",
        "fea5557_581k_3p4.instance.json",
        "fht47608_34k_2p4.instance.json",
        "fjr3672_65k_2p4.instance.json",
        "fjs3649_17k_1x7.instance.json",
        "fma21553_34k_2l3.instance.json",
        "fna52057_1415k_2x6.instance.json",
        "fnb1615_603k_3p4.instance.json",
        "fnl4461_57k_2d5.instance.json",
        "fqm5087_1335k_3l3.instance.json",
        "fra1488_81k_2x4.instance.json",
        "frh19289_14k_1p6.instance.json",
        "fry33203_11k_1p4.instance.json",
        "fyg28534_1137k_3d8.instance.json",
        "pr1002_332k_2d12.instance.json",
    }
)


class PilotAuditError(ValueError):
    """Raised when an input, record, or independent check is invalid."""


@dataclass(frozen=True)
class _CellSummary:
    count: int
    bounds: tuple[int, int, int, int]
    cells: set[tuple[int, int]] | None
    duplicates: int


@dataclass(frozen=True)
class _RawInstance:
    instance_uid: str
    robots: int
    fields: dict[str, Any]
    cutter_offsets: set[tuple[int, int]]
    region_duplicates: int
    cutter_duplicates: int


def _cell_summary(
    coordinates: Iterable[tuple[int, int]], *, retain_cells: bool = False
) -> _CellSummary:
    seen: set[tuple[int, int]] = set()
    duplicates = 0
    x_min: int | None = None
    y_min: int | None = None
    x_max: int | None = None
    y_max: int | None = None
    for coordinate in coordinates:
        if (
            not isinstance(coordinate, (tuple, list))
            or len(coordinate) != 2
            or any(type(value) is not int for value in coordinate)
        ):
            raise PilotAuditError("official rasterizer yielded an invalid cell coordinate")
        point = (coordinate[0], coordinate[1])
        if point in seen:
            duplicates += 1
            continue
        seen.add(point)
        x, y = point
        x_min = x if x_min is None else min(x_min, x)
        y_min = y if y_min is None else min(y_min, y)
        x_max = x if x_max is None else max(x_max, x)
        y_max = y if y_max is None else max(y_max, y)
    if not seen:
        raise PilotAuditError("official rasterizer produced an empty cell set")
    assert x_min is not None and y_min is not None
    assert x_max is not None and y_max is not None
    return _CellSummary(
        count=len(seen),
        bounds=(x_min, y_min, x_max, y_max),
        cells=seen if retain_cells else None,
        duplicates=duplicates,
    )


def reference_geometry_from_cells(
    region_cells: Iterable[tuple[int, int]],
    cutter_absolute_cells: Iterable[tuple[int, int]],
    cutter_center: tuple[int, int],
    robots: int,
) -> dict[str, Any]:
    """Compute schema geometry independently using set semantics and raw cells."""
    if type(robots) is not int or robots < 1:
        raise PilotAuditError("robots must be a positive integer")
    if (
        not isinstance(cutter_center, (tuple, list))
        or len(cutter_center) != 2
        or any(type(value) is not int for value in cutter_center)
    ):
        raise PilotAuditError("cutter_center must contain two integer coordinates")
    region = _cell_summary(region_cells)
    relative_cutter = _cell_summary(
        (
            (x - cutter_center[0], y - cutter_center[1])
            for x, y in cutter_absolute_cells
        ),
        retain_cells=True,
    )
    assert relative_cutter.cells is not None
    return _geometry_fields(
        region_count=region.count,
        region_bounds=region.bounds,
        cutter_offsets=relative_cutter.cells,
        cutter_bounds=relative_cutter.bounds,
        robots=robots,
    )


def _geometry_fields(
    *,
    region_count: int,
    region_bounds: tuple[int, int, int, int],
    cutter_offsets: set[tuple[int, int]],
    cutter_bounds: tuple[int, int, int, int],
    robots: int,
) -> dict[str, Any]:
    rx0, ry0, rx1, ry1 = region_bounds
    cx0, cy0, cx1, cy1 = cutter_bounds
    q_bounds = (rx0 - cx1, ry0 - cy1, rx1 - cx0, ry1 - cy0)
    qx0, qy0, qx1, qy1 = q_bounds
    nx = qx1 - qx0 + 1
    ny = qy1 - qy0 + 1
    if nx <= 0 or ny <= 0:
        raise PilotAuditError("independent center domain has nonpositive dimensions")
    cutter_count = len(cutter_offsets)
    vertices = nx * ny
    arcs = 2 * ((nx - 1) * ny + nx * (ny - 1))
    diameter = (nx - 1) + (ny - 1)
    upper_bound = region_count * diameter
    per_robot = region_count * cutter_count
    return {
        "M": region_count,
        "P": cutter_count,
        "region_bounds": list(region_bounds),
        "cutter_relative_bounds": list(cutter_bounds),
        "center_domain_bounds": list(q_bounds),
        "Nx": nx,
        "Ny": ny,
        "N": vertices,
        "A_formula": arcs,
        "D": diameter,
        "U": upper_bound,
        "B": upper_bound.bit_length(),
        "I_per_robot": per_robot,
        "I_coverage_total": robots * per_robot,
        "coverage_min": cutter_count,
        "coverage_max": cutter_count,
        "targets_fewest": region_count,
        "targets_most": region_count,
    }


def _read_official_instance(source: Path) -> _RawInstance:
    try:
        instance = read_instance(source)
        if not isinstance(instance.instance_uid, str) or not instance.instance_uid:
            raise PilotAuditError("official parser returned an invalid instance_uid")
        if type(instance.number_of_cutters) is not int or instance.number_of_cutters < 1:
            raise PilotAuditError("official parser returned invalid number_of_cutters")
        center = instance.cutter_center
        if (
            not isinstance(center, (tuple, list))
            or len(center) != 2
            or any(type(value) is not int for value in center)
        ):
            raise PilotAuditError("official parser returned an invalid cutter_center")

        region_raster = rasterize(instance.region_to_cover)
        region = _cell_summary(region_raster.cells())
        del region_raster

        cutter_raster = rasterize_ring(instance.cutter)
        relative_raster = cutter_raster.translated(-center[0], -center[1])
        del cutter_raster
        cutter = _cell_summary(relative_raster.cells(), retain_cells=True)
        del relative_raster
        assert cutter.cells is not None
        fields = _geometry_fields(
            region_count=region.count,
            region_bounds=region.bounds,
            cutter_offsets=cutter.cells,
            cutter_bounds=cutter.bounds,
            robots=instance.number_of_cutters,
        )
        return _RawInstance(
            instance_uid=instance.instance_uid,
            robots=instance.number_of_cutters,
            fields=fields,
            cutter_offsets=cutter.cells,
            region_duplicates=region.duplicates,
            cutter_duplicates=cutter.duplicates,
        )
    except PilotAuditError:
        raise
    except (
        OSError, UnicodeError, ValueError, TypeError, AttributeError, OverflowError
    ) as error:
        raise PilotAuditError(
            f"{source.name}: official parser/rasterizer failed: {error}"
        ) from error


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_source_identity(
    source_path: Path, data_root: Path, record: dict[str, Any]
) -> tuple[str, int]:
    """Verify a selected regular file and its record source identity."""
    root = Path(data_root).resolve(strict=True)
    candidate = Path(source_path)
    if candidate.is_symlink():
        raise PilotAuditError(f"source is a symlink: {candidate}")
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError) as error:
        raise PilotAuditError("source is missing or escapes the canonical data root") from error
    if not resolved.is_file() or resolved.name != record.get("file"):
        raise PilotAuditError("source is not the selected regular input file")
    digest = _sha256_file(resolved)
    size = resolved.stat().st_size
    source_record = record.get("source")
    if type(source_record) is not dict:
        raise PilotAuditError("record.source must be an object")
    if source_record.get("relative_path") != resolved.name:
        raise PilotAuditError("record source path does not match the selected basename")
    if source_record.get("sha256") != digest:
        raise PilotAuditError("record source SHA-256 does not match raw input")
    if type(source_record.get("size_bytes")) is not int or source_record["size_bytes"] != size:
        raise PilotAuditError("record source size does not match raw input")
    return digest, size


def _validate_record_shape(record: Any) -> dict[str, Any]:
    required_top = {
        "schema_version", "file", "instance_uid", "source", "robots", "geometry", "model"
    }
    if type(record) is not dict or set(record) != required_top:
        raise PilotAuditError("record has missing or unknown top-level fields")
    if type(record["schema_version"]) is not int or record["schema_version"] != 2:
        raise PilotAuditError("record schema_version must be integer 2")
    if (
        not isinstance(record["file"], str)
        or PurePosixPath(record["file"]).name != record["file"]
        or PureWindowsPath(record["file"]).name != record["file"]
        or "\\" in record["file"]
        or not record["file"].endswith(".instance.json")
    ):
        raise PilotAuditError("record.file must be a safe instance basename")
    if not isinstance(record["instance_uid"], str) or not record["instance_uid"]:
        raise PilotAuditError("record.instance_uid must be a nonempty string")
    if type(record["source"]) is not dict or set(record["source"]) != {
        "relative_path", "sha256", "size_bytes"
    }:
        raise PilotAuditError("record.source has missing or unknown fields")
    if (
        record["source"]["relative_path"] != record["file"]
        or not isinstance(record["source"]["sha256"], str)
        or len(record["source"]["sha256"]) != 64
        or any(character not in "0123456789abcdef" for character in record["source"]["sha256"])
        or type(record["source"]["size_bytes"]) is not int
        or record["source"]["size_bytes"] < 0
    ):
        raise PilotAuditError("record.source identity fields are invalid")
    if type(record["geometry"]) is not dict:
        raise PilotAuditError("record.geometry must be an object")
    if set(record["geometry"]) != set(GEOMETRY_FIELDS):
        raise PilotAuditError("record geometry has missing or unknown fields")
    integer_fields = set(GEOMETRY_FIELDS) - {
        "region_bounds", "cutter_relative_bounds", "center_domain_bounds"
    }
    if any(type(record["geometry"][field]) is not int for field in integer_fields):
        raise PilotAuditError("record geometry contains a non-integer quantity")
    positive_fields = {
        "M", "P", "Nx", "Ny", "N", "I_per_robot", "I_coverage_total",
        "coverage_min", "coverage_max", "targets_fewest", "targets_most",
    }
    if any(record["geometry"][field] < 1 for field in positive_fields):
        raise PilotAuditError("record geometry contains a nonpositive count")
    if any(
        record["geometry"][field] < 0
        for field in integer_fields - positive_fields
    ):
        raise PilotAuditError("record geometry contains a negative quantity")
    for field in ("region_bounds", "cutter_relative_bounds", "center_domain_bounds"):
        bounds = record["geometry"][field]
        if (
            type(bounds) is not list
            or len(bounds) != 4
            or any(type(value) is not int for value in bounds)
        ):
            raise PilotAuditError(f"record geometry {field} must be four integer bounds")
    if type(record["robots"]) is not int or record["robots"] < 1:
        raise PilotAuditError("record.robots must be a positive integer")
    if type(record["model"]) is not dict:
        raise PilotAuditError("record.model must be an object")
    if set(record["model"]) != {
        "binary_upper_bound_required", "general_integer", "binary_encoded"
    }:
        raise PilotAuditError("record.model has missing or unknown fields")
    if type(record["model"]["binary_upper_bound_required"]) is not bool:
        raise PilotAuditError("record.model binary upper-bound flag must be boolean")
    for representation in ("general_integer", "binary_encoded"):
        payload = record["model"][representation]
        if type(payload) is not dict or set(payload) != {
            "variables", "constraints_by_family", "total_rows", "total_nonzeros"
        }:
            raise PilotAuditError(f"record.model.{representation} has invalid fields")
        variables = payload["variables"]
        if type(variables) is not dict or set(variables) != {
            "binary", "general_integer", "continuous", "total"
        }:
            raise PilotAuditError(f"record.model.{representation}.variables is invalid")
        if any(type(value) is not int or value < 0 for value in variables.values()):
            raise PilotAuditError(f"record.model.{representation} has invalid variable counts")
        family_payload = payload["constraints_by_family"]
        if type(family_payload) is not dict or set(family_payload) != set(MODEL_FAMILIES):
            raise PilotAuditError(f"record.model.{representation} has invalid constraint families")
        for family in family_payload.values():
            if type(family) is not dict or set(family) != {"rows", "nonzeros"}:
                raise PilotAuditError(f"record.model.{representation} has invalid family count")
            if any(type(value) is not int or value < 0 for value in family.values()):
                raise PilotAuditError(f"record.model.{representation} has negative family count")
        if any(
            type(payload[key]) is not int or payload[key] < 0
            for key in ("total_rows", "total_nonzeros")
        ):
            raise PilotAuditError(f"record.model.{representation} has invalid totals")
    return record


def compare_geometry_fields(
    expected: dict[str, Any], recorded: dict[str, Any]
) -> list[dict[str, Any]]:
    """Return exact per-field comparisons without numerical tolerances."""
    return [
        {
            "field": field,
            "independent_value": expected[field],
            "record_value": recorded.get(field),
            "comparison": (
                "EXACT_MATCH" if expected[field] == recorded.get(field) else "MISMATCH"
            ),
        }
        for field in GEOMETRY_FIELDS
    ]


def _json_value(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _iter_vertices(bounds: list[int] | tuple[int, int, int, int]):
    x0, y0, x1, y1 = bounds
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            yield x, y


def _iter_undirected_edges(bounds: list[int] | tuple[int, int, int, int]):
    x0, y0, x1, y1 = bounds
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if x < x1:
                yield (x, y), (x + 1, y)
            if y < y1:
                yield (x, y), (x, y + 1)


def _degree(x: int, y: int, bounds: tuple[int, int, int, int]) -> int:
    x0, y0, x1, y1 = bounds
    return int(x > x0) + int(x < x1) + int(y > y0) + int(y < y1)


def independent_structural_counts(
    *,
    robots: int,
    targets: int,
    cutter_offsets: set[tuple[int, int]],
    region_bounds: tuple[int, int, int, int],
    center_bounds: tuple[int, int, int, int],
) -> dict[str, Any]:
    """Count formulation structure by traversing graph rows and term patterns.

    The implementation streams grid vertices and undirected edges. It does not
    build a matrix or reuse A1's family-count equations. Coverage rows are
    translation-isomorphic: one representative row verifies the injective
    offset-to-center mapping; its term count is then accumulated once for each
    target row.
    """
    if robots < 1 or targets < 1 or not cutter_offsets:
        raise PilotAuditError("structural count inputs must be nonempty and positive")
    x0, y0, x1, y1 = center_bounds
    nx = x1 - x0 + 1
    ny = y1 - y0 + 1
    vertices = sum(1 for _ in _iter_vertices(center_bounds))
    undirected_edges = sum(1 for _ in _iter_undirected_edges(center_bounds))
    directed_arcs = 2 * undirected_edges
    diameter = nx - 1 + ny - 1
    upper_bound = targets * diameter
    bits = 0
    largest_representable = 0
    while largest_representable < upper_bound:
        bits += 1
        largest_representable = (1 << bits) - 1
    upper_bound_required = upper_bound > 0 and largest_representable > upper_bound

    representative = (region_bounds[0], region_bounds[1])
    centers = {
        (representative[0] - cx, representative[1] - cy)
        for cx, cy in cutter_offsets
    }
    if len(centers) != len(cutter_offsets):
        raise PilotAuditError("cutter offset translation is not injective")
    if any(not (x0 <= x <= x1 and y0 <= y <= y1) for x, y in centers):
        raise PilotAuditError("representative target terms escape the center domain")
    coverage_terms_per_row = sum(1 for _robot in range(robots) for _ in centers)

    family_results: dict[str, dict[str, dict[str, int]]] = {}
    variable_results: dict[str, dict[str, int]] = {}
    variable_types: dict[str, dict[str, int]] = {}
    for representation in ("general_integer", "binary_encoded"):
        family_results[representation] = {
            name: {"rows": 0, "nonzeros": 0} for name in MODEL_FAMILIES
        }
        family_names = (
            ("y", "r", "w", "x", "f", "s", "S", "L")
            if representation == "general_integer"
            else ("y", "r", "w", "z", "f", "s", "S", "L")
        )
        variable_results[representation] = {name: 0 for name in family_names}

    for _target in range(targets):
        for result in family_results.values():
            result["coverage"]["rows"] += 1
            result["coverage"]["nonzeros"] += coverage_terms_per_row

    for _robot in range(robots):
        for representation in ("general_integer", "binary_encoded"):
            result = family_results[representation]
            result["root_selection"]["rows"] += 1
            result["root_selection"]["nonzeros"] += vertices
            result["root_supply_definition"]["rows"] += 1
            result["root_supply_definition"]["nonzeros"] += vertices + 1
            result["makespan"]["rows"] += 1
            result["makespan"]["nonzeros"] += 1
            variable_results[representation]["S"] += 1
        for x, y in _iter_vertices(center_bounds):
            degree = _degree(x, y, center_bounds)
            for representation in ("general_integer", "binary_encoded"):
                variables = variable_results[representation]
                result = family_results[representation]
                variables["y"] += 1
                variables["r"] += 1
                variables["s"] += 1
                result["root_to_visited_linking"]["rows"] += 1
                result["root_to_visited_linking"]["nonzeros"] += 2
                if degree:
                    result["euler_balance"]["rows"] += 1
                    result["euler_balance"]["nonzeros"] += 2 * degree * (
                        bits if representation == "binary_encoded" else 1
                    )
                result["visited_support"]["rows"] += 1
                result["visited_support"]["nonzeros"] += 2 + 2 * degree
                result["root_supply_linearization"]["rows"] += 3
                result["root_supply_linearization"]["nonzeros"] += 7
                result["flow_conservation"]["rows"] += 1
                result["flow_conservation"]["nonzeros"] += 2 * degree + 2

        for tail, head in _iter_undirected_edges(center_bounds):
            for _direction in ((tail, head), (head, tail)):
                for representation in ("general_integer", "binary_encoded"):
                    variables = variable_results[representation]
                    result = family_results[representation]
                    variables["w"] += 1
                    variables["f"] += 1
                    if representation == "general_integer":
                        variables["x"] += 1
                        multiplicity_terms = 1
                    else:
                        variables["z"] += bits
                        multiplicity_terms = bits
                    result["arc_activation"]["rows"] += 2
                    result["arc_activation"]["nonzeros"] += 2 * (
                        multiplicity_terms + 1
                    )
                    result["arc_endpoint_linking"]["rows"] += 2
                    result["arc_endpoint_linking"]["nonzeros"] += 4
                    result["flow_capacity"]["rows"] += 1
                    result["flow_capacity"]["nonzeros"] += 2
                    result["makespan"]["nonzeros"] += multiplicity_terms
                    if (
                        representation == "binary_encoded"
                        and upper_bound_required
                    ):
                        result["binary_upper_bound"]["rows"] += 1
                        result["binary_upper_bound"]["nonzeros"] += bits

    variable_results["general_integer"]["L"] += 1
    variable_results["binary_encoded"]["L"] += 1

    for representation, families in family_results.items():
        rows = sum(family["rows"] for family in families.values())
        nonzeros = sum(family["nonzeros"] for family in families.values())
        variables = variable_results[representation]
        binary_variables = sum(
            variables[name] for name in ("y", "r", "w", "z")
            if name in variables
        )
        integer_variables = variables.get("x", 0)
        continuous_variables = sum(
            variables[name] for name in ("f", "s", "S", "L")
        )
        variable_types[representation] = {
            "binary": binary_variables,
            "general_integer": integer_variables,
            "continuous": continuous_variables,
            "total": binary_variables + integer_variables + continuous_variables,
        }
        families["__totals__"] = {"rows": rows, "nonzeros": nonzeros}

    return {
        "parameters": {
            "k": robots,
            "M": targets,
            "P": len(cutter_offsets),
            "Nx": nx,
            "Ny": ny,
            "N": vertices,
            "E": undirected_edges,
            "A": directed_arcs,
            "D": diameter,
            "U": upper_bound,
            "B": bits,
            "binary_upper_bound_required": upper_bound_required,
        },
        "variable_families": variable_results,
        "variable_types": variable_types,
        "families": family_results,
    }


def _model_rows(
    file_name: str,
    record: dict[str, Any],
    independent: _RawInstance,
) -> tuple[list[dict[str, str]], bool]:
    geometry = independent.fields
    k = independent.robots
    canonical = count_model_sizes(
        k,
        geometry["M"],
        geometry["P"],
        geometry["Nx"],
        geometry["Ny"],
    )
    structural = independent_structural_counts(
        robots=k,
        targets=geometry["M"],
        cutter_offsets=independent.cutter_offsets,
        region_bounds=tuple(geometry["region_bounds"]),
        center_bounds=tuple(geometry["center_domain_bounds"]),
    )
    parameters = structural["parameters"]
    dimensions = canonical.dimensions
    canonical_dimensions = {
        "k": dimensions.robots,
        "M": dimensions.target_cells,
        "P": dimensions.cutter_cells,
        "Nx": dimensions.grid_width,
        "Ny": dimensions.grid_height,
        "N": dimensions.vertices,
        "A": dimensions.directed_arcs,
        "D": dimensions.diameter_bound,
        "U": dimensions.makespan_upper_bound,
        "B": dimensions.multiplicity_bits,
    }
    model_record = record["model"]
    rows: list[dict[str, str]] = []
    all_match = True
    serialized_dimensions = {
        "k": record["robots"],
        **{
            key: geometry[key]
            for key in ("M", "P", "Nx", "Ny", "N", "D", "U", "B")
        },
        "A": geometry["A_formula"],
    }
    for key in ("k", "M", "P", "Nx", "Ny", "N", "E", "A", "D", "U", "B"):
        a1_value = canonical_dimensions["A"] // 2 if key == "E" else canonical_dimensions[key]
        structural_value = parameters["E"] if key == "E" else parameters[key]
        record_value = (
            geometry["A_formula"] // 2
            if key == "E"
            else serialized_dimensions[key]
        )
        matches = a1_value == structural_value == record_value
        all_match &= matches
        rows.append({
            "instance": file_name,
            "model_family": "dimensions",
            "parameters": _json_value(parameters),
            "count_category": f"parameter.{key}",
            "canonical_a1_result": str(a1_value),
            "independent_structural_result": str(structural_value),
            "serialized_record_result": str(record_value),
            "comparison": "EXACT_MATCH" if matches else "MISMATCH",
            "validation_status": "PASS" if matches else "FAIL",
        })
    upper_bound_matches = (
        model_record["binary_upper_bound_required"]
        == canonical.binary_upper_bound_required
        == parameters["binary_upper_bound_required"]
    )
    all_match &= upper_bound_matches
    rows.append({
        "instance": file_name,
        "model_family": "dimensions",
        "parameters": _json_value(parameters),
        "count_category": "binary_upper_bound_required",
        "canonical_a1_result": str(canonical.binary_upper_bound_required),
        "independent_structural_result": str(parameters["binary_upper_bound_required"]),
        "serialized_record_result": str(model_record["binary_upper_bound_required"]),
        "comparison": "EXACT_MATCH" if upper_bound_matches else "MISMATCH",
        "validation_status": "PASS" if upper_bound_matches else "FAIL",
    })
    for representation_name in ("general_integer", "binary_encoded"):
        produced = getattr(canonical, representation_name)
        serialized = model_record[representation_name]
        canonical_variables = {
            "binary": produced.variables.binary,
            "general_integer": produced.variables.general_integer,
            "continuous": produced.variables.continuous,
            "total": produced.variables.total,
        }
        serialized_variables = serialized["variables"]
        structural_variables = structural["variable_types"][representation_name]
        for category in ("binary", "general_integer", "continuous", "total"):
            expected = structural_variables[category]
            a1_value = canonical_variables[category]
            record_value = serialized_variables[category]
            matches = expected == a1_value == record_value
            all_match &= matches
            rows.append({
                "instance": file_name,
                "model_family": representation_name,
                "parameters": _json_value(parameters),
                "count_category": f"variables.{category}",
                "canonical_a1_result": str(a1_value),
                "independent_structural_result": str(expected),
                "serialized_record_result": str(record_value),
                "comparison": "EXACT_MATCH" if matches else "MISMATCH",
                "validation_status": "PASS" if matches else "FAIL",
            })

        recorded_families = serialized["constraints_by_family"]
        for name in MODEL_FAMILIES:
            expected_family = structural["families"][representation_name][name]
            a1_family = getattr(produced.constraints, name)
            for category in ("rows", "nonzeros"):
                expected = expected_family[category]
                a1_value = getattr(a1_family, category)
                record_value = recorded_families[name][category]
                matches = expected == a1_value == record_value
                all_match &= matches
                rows.append({
                    "instance": file_name,
                    "model_family": representation_name,
                    "parameters": _json_value(parameters),
                    "count_category": f"{name}.{category}",
                    "canonical_a1_result": str(a1_value),
                    "independent_structural_result": str(expected),
                    "serialized_record_result": str(record_value),
                    "comparison": "EXACT_MATCH" if matches else "MISMATCH",
                    "validation_status": "PASS" if matches else "FAIL",
                })
        for name, count in structural["variable_families"][representation_name].items():
            rows.append({
                "instance": file_name,
                "model_family": representation_name,
                "parameters": _json_value(parameters),
                "count_category": f"variable_family.{name}",
                "canonical_a1_result": "not exposed by A1 family API",
                "independent_structural_result": str(count),
                "serialized_record_result": "not exposed by schema-v2",
                "comparison": "BREAKDOWN_RECONCILED_BY_TYPE_TOTAL",
                "validation_status": "PASS",
            })
        for category, expected in (
            ("total_rows", produced.constraints.total_rows),
            ("total_nonzeros", produced.constraints.total_nonzeros),
        ):
            structural_total = structural["families"][representation_name]["__totals__"][
                "rows" if category == "total_rows" else "nonzeros"
            ]
            record_total = serialized[category]
            matches = expected == structural_total == record_total
            all_match &= matches
            rows.append({
                "instance": file_name,
                "model_family": representation_name,
                "parameters": _json_value(parameters),
                "count_category": category,
                "canonical_a1_result": str(expected),
                "independent_structural_result": str(structural_total),
                "serialized_record_result": str(record_total),
                "comparison": "EXACT_MATCH" if matches else "MISMATCH",
                "validation_status": "PASS" if matches else "FAIL",
            })
    return rows, all_match


def _write_tsv(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=fields, delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)
        stream.flush()
        import os

        os.fsync(stream.fileno())


def audit_run(
    census_dir: Path, data_dir: Path, output_dir: Path
) -> dict[str, Any]:
    """Independently verify one completed pilot run and write comparison TSVs."""
    run_root = Path(census_dir).resolve(strict=True)
    data_root = Path(data_dir).resolve(strict=True)
    destination = Path(output_dir).resolve(strict=True)
    manifest_path = run_root / "run_manifest.json"
    records_path = run_root / "records.jsonl"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if type(manifest) is not dict or manifest.get("status") != "COMPLETE":
        raise PilotAuditError("maintained census manifest is not COMPLETE")
    selected = manifest.get("selected_files")
    if type(selected) is not list or not 1 <= len(selected) <= 5:
        raise PilotAuditError("pilot run must select between one and five inputs")
    if any(
        not isinstance(name, str)
        or PurePosixPath(name).name != name
        or PureWindowsPath(name).name != name
        or "\\" in name
        for name in selected
    ):
        raise PilotAuditError("pilot manifest contains an unsafe selected basename")
    if len(set(selected)) != len(selected):
        raise PilotAuditError("pilot selection contains duplicate basenames")
    if EXCLUDED_HISTORICAL_NAMES.intersection(selected):
        raise PilotAuditError("pilot selection contains a historically excluded input")
    records = [
        json.loads(line)
        for line in records_path.read_text(encoding="utf-8").splitlines()
    ]
    if len(records) != len(selected):
        raise PilotAuditError("pilot record count differs from selected input count")
    records = [_validate_record_shape(record) for record in records]
    if [record["file"] for record in records] != selected:
        raise PilotAuditError("pilot records do not match exact selected order")

    source_entries = manifest.get("sources")
    if type(source_entries) is not list:
        raise PilotAuditError("pilot manifest sources must be a list")
    source_map = {
        item["file"]: item for item in source_entries
        if type(item) is dict and "file" in item
    }
    if len(source_map) != len(selected) or list(source_map) != selected:
        raise PilotAuditError("manifest source roster differs from exact pilot selection")
    raw_rows: list[dict[str, str]] = []
    model_rows: list[dict[str, str]] = []
    geometry_comparisons = 0
    geometry_mismatches = 0
    model_comparisons = 0
    model_mismatches = 0
    for record in records:
        file_name = record["file"]
        if (
            not isinstance(file_name, str)
            or PurePosixPath(file_name).name != file_name
            or PureWindowsPath(file_name).drive
        ):
            raise PilotAuditError("record filename is not a safe basename")
        source_entry = source_map.get(file_name)
        source_path = data_root / file_name
        if type(source_entry) is not dict or source_entry.get("relative_path") != file_name:
            raise PilotAuditError(f"{file_name}: manifest source entry is invalid")
        digest, size = verify_source_identity(source_path, data_root, record)
        if digest != source_entry.get("sha256") or size != source_entry.get("size_bytes"):
            raise PilotAuditError(f"{file_name}: manifest source identity differs from raw input")
        raw = _read_official_instance(source_path)
        if raw.instance_uid != record["instance_uid"]:
            raw_rows.append({
                "instance": file_name, "source_sha256": digest,
                "field": "instance_uid", "independent_value": raw.instance_uid,
                "record_value": record["instance_uid"], "comparison": "MISMATCH",
                "note": "official reader instance_uid",
            })
            geometry_mismatches += 1
        else:
            raw_rows.append({
                "instance": file_name, "source_sha256": digest,
                "field": "instance_uid", "independent_value": raw.instance_uid,
                "record_value": record["instance_uid"], "comparison": "EXACT_MATCH",
                "note": "official reader instance_uid",
            })
        if raw.robots != record["robots"]:
            raw_rows.append({
                "instance": file_name, "source_sha256": digest,
                "field": "robots", "independent_value": str(raw.robots),
                "record_value": str(record["robots"]), "comparison": "MISMATCH",
                "note": "official parser number_of_cutters",
            })
            geometry_mismatches += 1
        else:
            raw_rows.append({
                "instance": file_name, "source_sha256": digest,
                "field": "robots", "independent_value": str(raw.robots),
                "record_value": str(record["robots"]), "comparison": "EXACT_MATCH",
                "note": "official parser number_of_cutters",
            })
        geometry_comparisons += 2
        for comparison in compare_geometry_fields(raw.fields, record["geometry"]):
            field = comparison["field"]
            expected = comparison["independent_value"]
            actual = comparison["record_value"]
            matches = comparison["comparison"] == "EXACT_MATCH"
            geometry_comparisons += 1
            geometry_mismatches += int(not matches)
            raw_rows.append({
                "instance": file_name,
                "source_sha256": digest,
                "field": field,
                "independent_value": _json_value(expected),
                "record_value": _json_value(actual),
                "comparison": "EXACT_MATCH" if matches else "MISMATCH",
                "note": (
                    "inclusive x/y bounds; integer cells; cutter translated by "
                    "negative cutter_center"
                    if "bounds" in field
                    else "independently rasterized integer geometry"
                ),
            })
        for field, duplicate_count in (
            ("region_raster_duplicate_coordinates", raw.region_duplicates),
            ("cutter_raster_duplicate_coordinates", raw.cutter_duplicates),
        ):
            raw_rows.append({
                "instance": file_name,
                "source_sha256": digest,
                "field": field,
                "independent_value": str(duplicate_count),
                "record_value": "not serialized",
                "comparison": "OBSERVED",
                "note": "official CellSet iteration deduplicates coordinates",
            })
        rows, matches = _model_rows(file_name, record, raw)
        model_rows.extend(rows)
        compared = sum(
            1 for row in rows
            if row["comparison"] in ("EXACT_MATCH", "MISMATCH")
        )
        model_comparisons += compared
        model_mismatches += sum(row["comparison"] == "MISMATCH" for row in rows)

    _write_tsv(
        destination / "A3-PILOT-RAW-REPARSE.tsv",
        (
            "instance", "source_sha256", "field", "independent_value",
            "record_value", "comparison", "note",
        ),
        raw_rows,
    )
    _write_tsv(
        destination / "A3-PILOT-MODEL-COUNTS.tsv",
        (
            "instance", "model_family", "parameters", "count_category",
            "canonical_a1_result", "independent_structural_result",
            "serialized_record_result", "comparison", "validation_status",
        ),
        model_rows,
    )
    return {
        "selected_files": selected,
        "record_count": len(records),
        "geometry_comparisons": geometry_comparisons,
        "geometry_mismatches": geometry_mismatches,
        "model_comparisons": model_comparisons,
        "model_mismatches": model_mismatches,
        "status": (
            "PASS"
            if geometry_mismatches == 0 and model_mismatches == 0
            else "FAIL"
        ),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("census_dir", type=Path)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = audit_run(args.census_dir, args.data_dir, args.output_dir)
    except (OSError, UnicodeError, json.JSONDecodeError, PilotAuditError) as error:
        print(f"pilot audit failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
