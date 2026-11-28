"""Pure model-size counts for the rooted-flow MILP formulation."""

from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class ModelDimensions:
    robots: int
    target_cells: int
    cutter_cells: int
    grid_width: int
    grid_height: int
    vertices: int
    directed_arcs: int
    diameter_bound: int
    makespan_upper_bound: int
    multiplicity_bits: int
    coverage_incidences_per_robot: int
    coverage_incidences_total: int
    min_candidates_per_target: int
    max_candidates_per_target: int


@dataclass(frozen=True)
class VariableCounts:
    binary: int
    general_integer: int
    continuous: int
    total: int


@dataclass(frozen=True)
class FamilyCounts:
    rows: int
    nonzeros: int


@dataclass(frozen=True)
class ConstraintCounts:
    coverage: FamilyCounts
    root_selection: FamilyCounts
    root_to_visited_linking: FamilyCounts
    euler_balance: FamilyCounts
    arc_activation: FamilyCounts
    arc_endpoint_linking: FamilyCounts
    visited_support: FamilyCounts
    root_supply_linearization: FamilyCounts
    root_supply_definition: FamilyCounts
    flow_conservation: FamilyCounts
    flow_capacity: FamilyCounts
    makespan: FamilyCounts
    binary_upper_bound: FamilyCounts
    total_rows: int
    total_nonzeros: int


@dataclass(frozen=True)
class RepresentationCounts:
    variables: VariableCounts
    constraints: ConstraintCounts


@dataclass(frozen=True)
class ModelSizeCounts:
    dimensions: ModelDimensions
    binary_upper_bound_required: bool
    general_integer: RepresentationCounts
    binary_encoded: RepresentationCounts


_FAMILY_NAMES: Tuple[str, ...] = (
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


def _require_integer(name: str, value: int, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("{} must be an integer".format(name))
    if value < minimum:
        raise ValueError("{} must be at least {}".format(name, minimum))
    return value


def _check_redundant(
    name: str, supplied: Optional[int], derived: int
) -> None:
    if supplied is None:
        return
    _require_integer(name, supplied, 0)
    if supplied != derived:
        raise ValueError(
            "{} does not match the derived value {} (got {})".format(
                name, derived, supplied
            )
        )


def _family(rows: int, nonzeros: int) -> FamilyCounts:
    return FamilyCounts(rows=rows, nonzeros=nonzeros)


def _constraint_counts(
    robots: int,
    targets: int,
    vertices: int,
    arcs: int,
    bits: int,
    coverage_incidences_total: int,
    binary_upper_bound_required: bool,
    binary_encoded: bool,
) -> ConstraintCounts:
    euler_rows = robots * vertices if arcs > 0 else 0
    euler_nonzeros = 2 * robots * arcs * (bits if binary_encoded else 1)

    if binary_encoded:
        activation_nonzeros = 2 * robots * arcs * (bits + 1)
        makespan_nonzeros = robots * (arcs * bits + 1)
    else:
        activation_nonzeros = 4 * robots * arcs
        makespan_nonzeros = robots * (arcs + 1)

    if binary_encoded and binary_upper_bound_required:
        upper_bound = _family(robots * arcs, robots * arcs * bits)
    else:
        upper_bound = _family(0, 0)

    families = {
        "coverage": _family(targets, coverage_incidences_total),
        "root_selection": _family(robots, robots * vertices),
        "root_to_visited_linking": _family(
            robots * vertices, 2 * robots * vertices
        ),
        "euler_balance": _family(euler_rows, euler_nonzeros),
        "arc_activation": _family(2 * robots * arcs, activation_nonzeros),
        "arc_endpoint_linking": _family(
            2 * robots * arcs, 4 * robots * arcs
        ),
        "visited_support": _family(
            robots * vertices,
            2 * robots * vertices + 2 * robots * arcs,
        ),
        "root_supply_linearization": _family(
            3 * robots * vertices, 7 * robots * vertices
        ),
        "root_supply_definition": _family(
            robots, robots * (vertices + 1)
        ),
        "flow_conservation": _family(
            robots * vertices, 2 * robots * arcs + 2 * robots * vertices
        ),
        "flow_capacity": _family(
            robots * arcs, 2 * robots * arcs
        ),
        "makespan": _family(robots, makespan_nonzeros),
        "binary_upper_bound": upper_bound,
    }

    total_rows = sum(families[name].rows for name in _FAMILY_NAMES)
    total_nonzeros = sum(families[name].nonzeros for name in _FAMILY_NAMES)
    return ConstraintCounts(
        coverage=families["coverage"],
        root_selection=families["root_selection"],
        root_to_visited_linking=families["root_to_visited_linking"],
        euler_balance=families["euler_balance"],
        arc_activation=families["arc_activation"],
        arc_endpoint_linking=families["arc_endpoint_linking"],
        visited_support=families["visited_support"],
        root_supply_linearization=families["root_supply_linearization"],
        root_supply_definition=families["root_supply_definition"],
        flow_conservation=families["flow_conservation"],
        flow_capacity=families["flow_capacity"],
        makespan=families["makespan"],
        binary_upper_bound=families["binary_upper_bound"],
        total_rows=total_rows,
        total_nonzeros=total_nonzeros,
    )


def count_model_sizes(
    k: int,
    M: int,
    P: int,
    Nx: int,
    Ny: int,
    *,
    expected_N: Optional[int] = None,
    expected_A: Optional[int] = None,
    expected_D: Optional[int] = None,
    expected_U: Optional[int] = None,
    expected_B: Optional[int] = None,
    expected_I_per_robot: Optional[int] = None,
    expected_I_coverage_total: Optional[int] = None,
) -> ModelSizeCounts:
    """Count both rooted-flow MILP encodings from compact instance dimensions.

    The root-supply aggregate ``S[i]`` is an explicit continuous variable with
    one defining equality per robot. Variable bounds are not counted as rows.
    """
    robots = _require_integer("k", k, 1)
    targets = _require_integer("M", M, 1)
    cutter_cells = _require_integer("P", P, 1)
    grid_width = _require_integer("Nx", Nx, 1)
    grid_height = _require_integer("Ny", Ny, 1)

    vertices = grid_width * grid_height
    arcs = 2 * (
        (grid_width - 1) * grid_height
        + grid_width * (grid_height - 1)
    )
    diameter_bound = (grid_width - 1) + (grid_height - 1)
    makespan_upper_bound = targets * diameter_bound
    bits = makespan_upper_bound.bit_length()
    incidences_per_robot = targets * cutter_cells
    incidences_total = robots * incidences_per_robot

    _check_redundant("expected_N", expected_N, vertices)
    _check_redundant("expected_A", expected_A, arcs)
    _check_redundant("expected_D", expected_D, diameter_bound)
    _check_redundant("expected_U", expected_U, makespan_upper_bound)
    _check_redundant("expected_B", expected_B, bits)
    _check_redundant(
        "expected_I_per_robot", expected_I_per_robot, incidences_per_robot
    )
    _check_redundant(
        "expected_I_coverage_total",
        expected_I_coverage_total,
        incidences_total,
    )

    upper_bound_required = (
        makespan_upper_bound > 0
        and ((1 << bits) - 1 > makespan_upper_bound)
    )
    dimensions = ModelDimensions(
        robots=robots,
        target_cells=targets,
        cutter_cells=cutter_cells,
        grid_width=grid_width,
        grid_height=grid_height,
        vertices=vertices,
        directed_arcs=arcs,
        diameter_bound=diameter_bound,
        makespan_upper_bound=makespan_upper_bound,
        multiplicity_bits=bits,
        coverage_incidences_per_robot=incidences_per_robot,
        coverage_incidences_total=incidences_total,
        min_candidates_per_target=cutter_cells,
        max_candidates_per_target=cutter_cells,
    )

    general_binary = robots * (2 * vertices + arcs)
    general_integer = robots * arcs
    general_continuous = robots * (arcs + vertices + 1) + 1
    general_variables = VariableCounts(
        binary=general_binary,
        general_integer=general_integer,
        continuous=general_continuous,
        total=general_binary + general_integer + general_continuous,
    )
    general_constraints = _constraint_counts(
        robots=robots,
        targets=targets,
        vertices=vertices,
        arcs=arcs,
        bits=bits,
        coverage_incidences_total=incidences_total,
        binary_upper_bound_required=upper_bound_required,
        binary_encoded=False,
    )

    encoded_binary = robots * (
        2 * vertices + arcs + arcs * bits
    )
    encoded_continuous = robots * (arcs + vertices + 1) + 1
    encoded_variables = VariableCounts(
        binary=encoded_binary,
        general_integer=0,
        continuous=encoded_continuous,
        total=encoded_binary + encoded_continuous,
    )
    encoded_constraints = _constraint_counts(
        robots=robots,
        targets=targets,
        vertices=vertices,
        arcs=arcs,
        bits=bits,
        coverage_incidences_total=incidences_total,
        binary_upper_bound_required=upper_bound_required,
        binary_encoded=True,
    )

    return ModelSizeCounts(
        dimensions=dimensions,
        binary_upper_bound_required=upper_bound_required,
        general_integer=RepresentationCounts(
            variables=general_variables,
            constraints=general_constraints,
        ),
        binary_encoded=RepresentationCounts(
            variables=encoded_variables,
            constraints=encoded_constraints,
        ),
    )
