#!/usr/bin/env python3
"""Normalize and decode raw values extracted from the native SCIP backend."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.rooted_flow import (
    AssignmentError,
    NormalizationPolicy,
    build_binary_expanded,
    build_general_integer,
    decode_assignment,
    normalize_assignment,
    verify_decoded_result,
)
from tools.rooted_flow.graph import RootedFlowInstance


def parse_cells(text):
    result = set()
    for item in text.split(";"):
        if item.strip():
            x_text, y_text = item.strip().split(",", 1)
            result.add((int(x_text), int(y_text)))
    return frozenset(result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_json")
    parser.add_argument("result_json")
    parser.add_argument("--instance-name", default="synthetic")
    parser.add_argument("--source-sha256", default="0" * 64)
    parser.add_argument("--robots", type=int, default=1)
    parser.add_argument("--targets", default="0,0")
    parser.add_argument("--cutters", default="0,0")
    args = parser.parse_args()

    ir = json.loads(Path(args.model_json).read_text(encoding="utf-8"))
    result = json.loads(Path(args.result_json).read_text(encoding="utf-8"))
    instance = RootedFlowInstance(
        instance_identity=args.instance_name,
        source_sha256=args.source_sha256,
        robots=args.robots,
        target_cells=parse_cells(args.targets),
        cutter_offsets=parse_cells(args.cutters),
    )
    builder = (
        build_general_integer
        if ir["formulation"] == "general_integer"
        else build_binary_expanded
    )
    model = builder(instance)
    policy = NormalizationPolicy(
        solver_feasibility_tolerance=result["primal_feasibility_tolerance"]
    )
    normalized = normalize_assignment(
        model,
        result["raw_values"],
        solver_objective=result["primal_objective"],
        policy=policy,
    )
    if normalized.status != "ACCEPTED":
        print(json.dumps({"status": normalized.status, "errors": normalized.errors}))
        return 2
    try:
        decoded = decode_assignment(
            model,
            normalized.assignment,
            instance,
            feasibility_tolerance=policy.solver_feasibility_tolerance,
            objective_tolerance=policy.objective_tolerance,
        )
    except AssignmentError as error:
        print(json.dumps({"status": "REJECTED", "errors": [str(error)]}))
        return 3
    verification = verify_decoded_result(instance, decoded)
    print(json.dumps({
        "status": normalized.status,
        "objective": decoded.objective,
        "verification": verification.status,
        "errors": list(verification.errors),
    }, sort_keys=True))
    return 0 if verification.status == "VALID" else 4


if __name__ == "__main__":
    raise SystemExit(main())
