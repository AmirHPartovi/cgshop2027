#!/usr/bin/env python3

import json
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling")
BUILD = Path("/tmp/cgshop2027-p1b-baseline-build-20261130")
OUTPUT = ROOT / "build/maintenance-audit/audit-20261128T225609Z-104abc37/P3-P1B-NATIVE-BUILDER-20261130T0501-b31acb94/raw/baseline.jsonl"
sys.path.insert(0, str(ROOT))

from tools.rooted_flow import build_general_integer
from tools.rooted_flow.graph import RootedFlowInstance, UnitGraph


FIXTURES = [
    ("tiny-one", frozenset({(0, 0)}), frozenset({(0, 0)}), 1),
    ("tiny-line-three", frozenset({(0, 0), (1, 0), (2, 0)}), frozenset({(0, 0)}), 1),
    ("tiny-square-two", frozenset({(0, 0), (1, 0), (0, 1), (1, 1)}), frozenset({(0, 0)}), 1),
]


def cpu_seconds():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    own = resource.getrusage(resource.RUSAGE_SELF)
    return own.ru_utime + own.ru_stime + usage.ru_utime + usage.ru_stime


def cells(text):
    return ";".join(f"{point[0]},{point[1]}" for point in sorted(text))


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    exporter = ROOT / "tools/rooted_flow/export_ir_json.py"
    solver = BUILD / "bin/scip_ir_solver"
    with OUTPUT.open("w", encoding="utf-8") as raw:
        for name, targets, cutters, robots in FIXTURES:
            sha = "0" * 64
            instance = RootedFlowInstance(name, sha, robots, targets, cutters)

            # Warm-up once per fixture.
            graph = UnitGraph.from_instance(instance)
            model = build_general_integer(instance)
            model.validate()
            model_json = model.canonical_json()
            model_path = Path("/tmp") / f"{name}-baseline.json"
            model_path.write_text(model_json + "\n", encoding="utf-8")
            subprocess.run([str(solver), str(model_path), "1"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

            for repetition in range(1, 4):
                cpu_start = cpu_seconds()

                wall_start = time.perf_counter()
                graph_start = time.perf_counter()
                graph = UnitGraph.from_instance(instance)
                graph_wall = time.perf_counter() - graph_start

                model_start = time.perf_counter()
                model = build_general_integer(instance)
                model.validate()
                model_wall = time.perf_counter() - model_start

                serialize_start = time.perf_counter()
                model_json = model.canonical_json()
                model_path.write_text(model_json + "\n", encoding="utf-8")
                serialize_wall = time.perf_counter() - serialize_start

                native_start = time.perf_counter()
                native = subprocess.run(
                    [str(solver), str(model_path), "1"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    check=True,
                )
                native_wall = time.perf_counter() - native_start
                extraction_start = time.perf_counter()
                result = json.loads(native.stdout)
                extraction_wall = time.perf_counter() - extraction_start
                end_wall = time.perf_counter() - wall_start
                cpu_wall = cpu_seconds() - cpu_start

                record = {
                    "path": "python_graph_builder_to_native_scip",
                    "fixture": name,
                    "repetition": repetition,
                    "wall_graph_construction_seconds": graph_wall,
                    "wall_python_model_build_seconds": model_wall,
                    "wall_json_serialize_seconds": serialize_wall,
                    "wall_native_process_seconds": native_wall,
                    "wall_solution_json_parse_seconds": extraction_wall,
                    "wall_end_to_end_seconds": end_wall,
                    "process_cpu_seconds": cpu_wall,
                    "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "solver_version": "SCIP 10.1.0",
                    "threads": 1,
                    "random_seed": "SCIP default; randomization/permutevars=false",
                    "time_limit_seconds": None,
                    "vertices": graph.vertex_count,
                    "movement_arcs": graph.arc_count,
                    "robots": robots,
                    "variables": len(model.variables),
                    "constraints": len(model.constraints),
                    "nonzeros": sum(len(constraint.coefficients) for constraint in model.constraints.values()),
                    "model_fingerprint_sha256": model.sha256(),
                    "solver_status": result["status"],
                    "termination": result["termination"],
                    "incumbent_objective": result["primal_objective"],
                    "dual_bound": result["dual_bound"],
                    "relative_gap": result["relative_gap"],
                    "absolute_gap": result["absolute_gap"],
                    "node_count": result["node_count"],
                    "solver_elapsed_seconds": result["elapsed_seconds"],
                }
                raw.write(json.dumps(record, sort_keys=True) + "\n")
    print(OUTPUT)


if __name__ == "__main__":
    main()
