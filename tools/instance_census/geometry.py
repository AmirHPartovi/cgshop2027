"""Official instance geometry loading and compact center-domain derivation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Tuple

from cgshop2027_pyutils.grid import rasterize, rasterize_ring
from cgshop2027_pyutils.io import read_instance

Coordinate = Tuple[int, int]
Bounds = Tuple[int, int, int, int]


class GeometryError(ValueError):
    """Raised when an instance cannot be converted to valid census geometry."""


@dataclass(frozen=True)
class GeometrySummary:
    target_cells: int
    cutter_cells: int
    region_bounds: Bounds
    cutter_relative_bounds: Bounds
    center_domain_bounds: Bounds
    grid_width: int
    grid_height: int
    vertices: int
    directed_arcs_formula: int
    diameter_bound: int
    coverage_incidences_per_robot: int
    coverage_min: int
    coverage_max: int
    targets_fewest: int
    targets_most: int


@dataclass(frozen=True)
class LoadedInstanceGeometry:
    instance_uid: str
    robots: int
    geometry: GeometrySummary


@dataclass(frozen=True)
class _CoordinateSummary:
    count: int
    bounds: Bounds


def _summarize_cells(
    name: str, coordinates: Iterable[Coordinate]
) -> _CoordinateSummary:
    """Validate and summarize one coordinate iterable in a single pass."""
    try:
        iterator = iter(coordinates)
    except TypeError as error:
        raise GeometryError(f"{name} must be an iterable of coordinate pairs") from error

    seen: set[Coordinate] = set()
    count = 0
    x_min: int | None = None
    y_min: int | None = None
    x_max: int | None = None
    y_max: int | None = None
    for index, coordinate in enumerate(iterator):
        if (
            not isinstance(coordinate, (tuple, list))
            or len(coordinate) != 2
            or any(
                type(value) is not int
                for value in coordinate
            )
        ):
            raise GeometryError(
                f"{name}[{index}] must be a pair of integer grid coordinates"
            )
        point = (coordinate[0], coordinate[1])
        if point in seen:
            raise GeometryError(f"{name} contains duplicate coordinate {point!r}")
        seen.add(point)
        x, y = point
        if x_min is None or x < x_min:
            x_min = x
        if y_min is None or y < y_min:
            y_min = y
        if x_max is None or x > x_max:
            x_max = x
        if y_max is None or y > y_max:
            y_max = y
        count += 1
    if count == 0:
        raise GeometryError(f"{name} must not be empty")
    assert x_min is not None
    assert y_min is not None
    assert x_max is not None
    assert y_max is not None
    return _CoordinateSummary(
        count=count,
        bounds=(x_min, y_min, x_max, y_max),
    )


def derive_geometry(
    region_cells: Iterable[Coordinate],
    cutter_relative_cells: Iterable[Coordinate],
) -> GeometrySummary:
    """Derive dimensions from already-rasterized, unique cell coordinates.

    Bounds use ``(x_min, y_min, x_max, y_max)`` inclusive coordinates. The
    coverage extrema follow directly from the center-domain definition; no
    target-by-cutter traversal is needed.
    """
    region = _summarize_cells("region_cells", region_cells)
    cutter = _summarize_cells("cutter_relative_cells", cutter_relative_cells)
    rx0, ry0, rx1, ry1 = region.bounds
    cx0, cy0, cx1, cy1 = cutter.bounds

    qx0, qx1 = rx0 - cx1, rx1 - cx0
    qy0, qy1 = ry0 - cy1, ry1 - cy0
    grid_width = qx1 - qx0 + 1
    grid_height = qy1 - qy0 + 1
    vertices = grid_width * grid_height
    if grid_width <= 0 or grid_height <= 0 or vertices <= 0:
        raise GeometryError("derived center domain must have positive dimensions")

    target_count = region.count
    cutter_count = cutter.count
    return GeometrySummary(
        target_cells=target_count,
        cutter_cells=cutter_count,
        region_bounds=(rx0, ry0, rx1, ry1),
        cutter_relative_bounds=(cx0, cy0, cx1, cy1),
        center_domain_bounds=(qx0, qy0, qx1, qy1),
        grid_width=grid_width,
        grid_height=grid_height,
        vertices=vertices,
        directed_arcs_formula=2
        * ((grid_width - 1) * grid_height + grid_width * (grid_height - 1)),
        diameter_bound=(grid_width - 1) + (grid_height - 1),
        coverage_incidences_per_robot=target_count * cutter_count,
        coverage_min=cutter_count,
        coverage_max=cutter_count,
        targets_fewest=target_count,
        targets_most=target_count,
    )


def load_instance_geometry(path: Path) -> LoadedInstanceGeometry:
    """Read one instance with the official parser and rasterizer."""
    source = Path(path)
    try:
        instance = read_instance(source)
        if not isinstance(instance.instance_uid, str) or not instance.instance_uid:
            raise GeometryError("official parser returned an empty instance_uid")
        robots = instance.number_of_cutters
        if type(robots) is not int or robots < 1:
            raise GeometryError("number_of_cutters must be a positive integer")
        center = instance.cutter_center
        if (
            not isinstance(center, (tuple, list))
            or len(center) != 2
            or any(type(value) is not int for value in center)
        ):
            raise GeometryError("cutter_center must contain two integer coordinates")

        region = rasterize(instance.region_to_cover)
        cutter = rasterize_ring(instance.cutter).translated(-center[0], -center[1])
        summary = derive_geometry(region.cells(), cutter.cells())
        return LoadedInstanceGeometry(
            instance_uid=instance.instance_uid,
            robots=robots,
            geometry=summary,
        )
    except GeometryError as error:
        raise GeometryError(f"{source.name}: {error}") from error
    except (OSError, UnicodeError, ValueError, TypeError, AttributeError, OverflowError) as error:
        raise GeometryError(
            f"{source.name}: official instance geometry could not be loaded: {error}"
        ) from error
