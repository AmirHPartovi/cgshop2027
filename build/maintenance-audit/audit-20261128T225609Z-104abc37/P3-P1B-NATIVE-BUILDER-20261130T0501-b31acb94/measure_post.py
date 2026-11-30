#!/usr/bin/env python3

import json
import resource
import subprocess
import time
from pathlib import Path

BUILD = Path("/tmp/cgshop2027-p1b-post-build-20261130")
OUTPUT = Path("/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling/build/maintenance-audit/audit-20261128T225609Z-104abc37/P3-P1B-NATIVE-BUILDER-20261130T0501-b31acb94/raw/post.jsonl")

FIXTURES = [
    ("tiny-one", "0,0", "0,0", 1),
    ("tiny-line-three", "0,0;1,0;2,0", "0,0", 1),
    ("tiny-square-two", "0,0;1,0;0,1;1,1", "0,0", 1),
]


def cpu_seconds():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    own = resource.getrusage(resource.RUSAGE_SELF)
    return own.ru_utime + own.ru_stime + usage.ru_utime + usage.ru_stime


def main():
    solver = BUILD / "bin/scip_p1b_solver"
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    sha = "0" * 64

    for name, targets, cutters, robots in FIXTURES:
        warmup = subprocess.run([
            str(solver),
            "--instance-name", name,
            "--source-sha256", sha,
            "--robots", str(robots),
            "--targets", targets,
            "--cutters", cutters,
            "--threads", "1",
        ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        for repetition in range(1, 4):
            cpu_start = cpu_seconds()
            wall_start = time.perf_counter()
            process = subprocess.run([
                str(solver),
                "--instance-name", name,
                "--source-sha256", sha,
                "--robots", str(robots),
                "--targets", targets,
                "--cutters", cutters,
                "--threads", "1",
            ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            process_wall = time.perf_counter() - wall_start
            parse_start = time.perf_counter()
            result = json.loads(process.stdout)
            parse_wall = time.perf_counter() - parse_start
            cpu_wall = cpu_seconds() - cpu_start

            record = {
                "path": "native_cpp_p1b_graph_builder_to_native_scip",
                "fixture": name,
                "repetition": repetition,
                "wall_native_process_seconds": process_wall,
                "wall_native_result_parse_seconds": parse_wall,
                "wall_native_graph_seconds": result["graph_construction_seconds"],
                "wall_native_model_build_seconds": result["native_model_build_seconds"],
                "wall_scip_model_construction_seconds":
                    result["scip_model_construction_seconds"],
                "wall_scip_solve_seconds": result["scip_solve_wall_seconds"],
                "solver_elapsed_seconds": result["elapsed_seconds"],
                "wall_solution_extraction_seconds":
                    result["solution_extraction_seconds"],
                "process_cpu_seconds": cpu_wall,
                "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "solver_version": "SCIP 10.1.0",
                "threads": 1,
                "random_seed": "SCIP default; randomization/permutevars=false",
                "time_limit_seconds": None,
                "variables": result["variable_count"],
                "constraints": result["constraint_count"],
                "nonzeros": result["nonzero_count"],
                "model_fingerprint_sha256": result["model_fingerprint"],
                "solver_status": result["status"],
                "termination": result["termination"],
                "incumbent_objective": result["primal_objective"],
                "dual_bound": result["dual_bound"],
                "relative_gap": result["relative_gap"],
                "absolute_gap": result["absolute_gap"],
                "node_count": result["node_count"],
                "lp_iterations": None,
            }
            with OUTPUT.open("a", encoding="utf-8") as raw:
                raw.write(json.dumps(record, sort_keys=True) + "\n")


if __name__ == "__main__":
    OUTPUT.unlink(missing_ok=True)
    main()
