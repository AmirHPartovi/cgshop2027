"""A1 canonical model-size reconciliation helper."""

from __future__ import annotations

from .graph import RootedFlowInstance, UnitGraph
from .ir import LinearModel


def reconcile_with_canonical(instance: RootedFlowInstance, graph: UnitGraph, model: LinearModel) -> dict:
    from tools.instance_census.model_counts import count_model_sizes

    nx = graph.vertices and (max(v[0] for v in graph.vertices) - min(v[0] for v in graph.vertices) + 1)
    ny = graph.vertices and (max(v[1] for v in graph.vertices) - min(v[1] for v in graph.vertices) + 1)
    canonical = count_model_sizes(
        instance.robots,
        len(instance.target_cells),
        len(instance.cutter_offsets),
        nx,
        ny,
    )
    representation_name = "general_integer" if model.formulation == "general_integer" else "binary_encoded"
    representation = getattr(canonical, representation_name)
    family_counts = model.family_counts()["constraints"]

    actual_family = {
        family: {"rows": entry["rows"], "nonzeros": entry["nonzeros"]}
        for family, entry in family_counts.items()
    }
    expected_family = {
        family: {"rows": getattr(representation.constraints, family).rows,
                 "nonzeros": getattr(representation.constraints, family).nonzeros}
        for family in (
            "coverage", "root_selection", "root_to_visited_linking", "euler_balance",
            "arc_activation", "arc_endpoint_linking", "visited_support",
            "root_supply_linearization", "root_supply_definition", "flow_conservation",
            "flow_capacity", "makespan", "binary_upper_bound",
        )
    }

    mismatch = {
        family: {"actual": actual_family.get(family, {"rows": 0, "nonzeros": 0}),
                 "expected": expected}
        for family, expected in expected_family.items()
        if actual_family.get(family, {"rows": 0, "nonzeros": 0}) != expected
    }
    actual_variables = model.variable_counts()
    expected_variables = {
        "binary": representation.variables.binary,
        "general_integer": representation.variables.general_integer,
        "continuous": representation.variables.continuous,
        "total": representation.variables.total,
    }
    if actual_variables != expected_variables:
        mismatch["variables"] = {"actual": actual_variables, "expected": expected_variables}

    actual_rows = len(model.constraints)
    actual_nz = sum(len(constraint.coefficients) for constraint in model.constraints.values())
    expected_rows = representation.constraints.total_rows
    expected_nz = representation.constraints.total_nonzeros
    totals = {
        "rows": {"actual": actual_rows, "expected": expected_rows},
        "nonzeros": {"actual": actual_nz, "expected": expected_nz},
    }
    return {
        "formulation": representation_name,
        "variables": {"actual": actual_variables, "expected": expected_variables},
        "rows": totals["rows"],
        "nonzeros": totals["nonzeros"],
        "families": {"actual": actual_family, "expected": expected_family},
        "mismatch": mismatch,
        "canonical": {
            "N": canonical.dimensions.vertices,
            "A": canonical.dimensions.directed_arcs,
            "D": canonical.dimensions.diameter_bound,
            "U": canonical.dimensions.makespan_upper_bound,
            "B": canonical.dimensions.multiplicity_bits,
        },
    }
