#!/usr/bin/env python3
"""Bounded synthetic rooted-flow graph/model construction measurements."""

from __future__ import annotations

import argparse
import hashlib
import json
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))

from tools.rooted_flow import (  # noqa: E402
    RootedFlowInstance,
    UnitGraph,
    build_binary_expanded,
    build_general_integer,
)


CASES = {
    "smoke": (1, 1, 1, 1, 1),
    "small": (4, 3, 2, 2, 1),
    "medium-1": (8, 6, 3, 3, 2),
    "medium-2": (16, 12, 5, 3, 3),
    "medium-3": (24, 18, 5, 5, 4),
    "scale-1": (40, 30, 7, 5, 4),
    "scale-2": (48, 36, 7, 7, 4),
}


def dimensions(case: str) -> dict:
    width, height, cutter_width, cutter_height, robots = CASES[case]
    nx = width + cutter_width - 1
    ny = height + cutter_height - 1
    targets = width * height
    diameter = (nx - 1) + (ny - 1)
    return {
        "N": nx * ny,
        "A": 2 * ((nx - 1) * ny + nx * (ny - 1)),
        "M": targets,
        "P": cutter_width * cutter_height,
        "k": robots,
        "D": diameter,
        "U": targets * diameter,
    }


def make_instance(case: str) -> RootedFlowInstance:
    width, height, cutter_width, cutter_height, robots = CASES[case]
    targets = frozenset((x, y) for y in range(height) for x in range(width))
    offsets = frozenset(
        (x, y) for y in range(cutter_height) for x in range(cutter_width)
    )
    descriptor = {
        "case": case,
        "targets": sorted(targets),
        "offsets": sorted(offsets),
        "robots": robots,
    }
    source_hash = hashlib.sha256(
        json.dumps(descriptor, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return RootedFlowInstance(
        f"synthetic-{case}",
        source_hash,
        robots,
        targets,
        offsets,
    )


def run_worker(case: str, stage: str) -> dict:
    instance = make_instance(case)
    graph_dimensions = dimensions(case)
    started = time.perf_counter()
    if stage == "graph":
        graph = UnitGraph.from_instance(instance)
        graph_dimensions = {
            "N": graph.vertex_count,
            "A": graph.arc_count,
            "M": len(instance.target_cells),
            "P": len(instance.cutter_offsets),
            "k": instance.robots,
            "D": graph.diameter,
            "U": graph.upper_bound,
        }
        model_counts = None
    else:
        builder = (
            build_general_integer if stage == "general_integer" else build_binary_expanded
        )
        model = builder(instance)
        family_counts = model.family_counts()
        model_counts = {
            "variables_by_domain": model.variable_counts(),
            "variables_by_family": family_counts["variables"],
            "constraints_by_family": family_counts["constraints"],
            "total_rows": len(model.constraints),
            "total_nonzeros": sum(
                len(constraint.coefficients) for constraint in model.constraints.values()
            ),
        }
    elapsed = time.perf_counter() - started
    return {
        "case": case,
        "stage": stage,
        "parameters": {
            "target_width": CASES[case][0],
            "target_height": CASES[case][1],
            "cutter_width": CASES[case][2],
            "cutter_height": CASES[case][3],
            "k": instance.robots,
        },
        **graph_dimensions,
        "wall_seconds": elapsed,
        "model": model_counts,
        "success": True,
        "exception": None,
        "worker_peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }


def sampled_rss_bytes(pid: int) -> int | None:
    result = subprocess.run(
        ["ps", "-o", "rss=", "-p", str(pid)],
        check=False,
        capture_output=True,
        text=True,
    )
    value = result.stdout.strip()
    return int(value) * 1024 if result.returncode == 0 and value else None


def supervise(case: str, stage: str, stop_rss_bytes: int) -> dict:
    command = [sys.executable, str(Path(__file__).resolve()), "--worker", case, stage]
    process = subprocess.Popen(
        command,
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    sampled_peak = 0
    exceeded = False
    stdout = ""
    stderr = ""
    while True:
        try:
            stdout, stderr = process.communicate(timeout=0.05)
            break
        except subprocess.TimeoutExpired:
            sampled = sampled_rss_bytes(process.pid)
            if sampled is not None:
                sampled_peak = max(sampled_peak, sampled)
                if sampled >= stop_rss_bytes:
                    exceeded = True
                    process.terminate()
                    try:
                        stdout, stderr = process.communicate(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        stdout, stderr = process.communicate()
                    break

    record = {
        "case": case,
        "stage": stage,
        "source_revision": "5385d94e285148b9dd28543946703342f5c55fda + uncommitted P2-R2 changes",
        "parameters": {
            "target_width": CASES[case][0],
            "target_height": CASES[case][1],
            "cutter_width": CASES[case][2],
            "cutter_height": CASES[case][3],
            "k": CASES[case][4],
        },
        **dimensions(case),
        "success": False,
        "exception": None,
        "exit_code": process.returncode,
        "rss_sample_peak_bytes": sampled_peak or None,
        "rss_stop_limit_bytes": stop_rss_bytes,
        "rss_limit_reached": exceeded,
    }
    if exceeded:
        record["exception"] = "stopped at configured RSS safety threshold"
        return record
    if process.returncode != 0:
        record["exception"] = stderr[-4000:] or f"worker exited {process.returncode}"
        return record
    try:
        result = json.loads(stdout)
    except json.JSONDecodeError as error:
        record["exception"] = f"worker returned invalid JSON: {error}: {stdout[-1000:]}"
        return record
    record.update(result)
    record["exit_code"] = process.returncode
    worker_peak = result.get("worker_peak_rss_bytes")
    record["peak_rss_bytes"] = max(
        (value for value in (sampled_peak, worker_peak) if value is not None),
        default=None,
    )
    record["rss_monitor"] = "ps sampling plus child getrusage(RUSAGE_SELF)"
    return record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", nargs=2, metavar=("CASE", "STAGE"))
    parser.add_argument("--supervise", nargs=2, metavar=("CASE", "STAGE"))
    parser.add_argument("--stop-rss-bytes", type=int, default=1_900_000_000)
    args = parser.parse_args()
    if args.worker:
        case, stage = args.worker
        print(json.dumps(run_worker(case, stage), sort_keys=True))
        return 0
    if args.supervise:
        case, stage = args.supervise
        print(json.dumps(supervise(case, stage, args.stop_rss_bytes), sort_keys=True))
        return 0
    parser.error("select either --worker or --supervise")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
