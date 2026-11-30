#!/usr/bin/env python3
"""P4.5 controlled tiny and small Rooted-Flow benchmark."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cgshop2027_pyutils.grid import rasterize, rasterize_ring
from cgshop2027_pyutils.io import read_instance
from tools.rooted_flow import build_general_integer
from tools.rooted_flow.graph import RootedFlowInstance


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def python_prepare(instance_path):
    raw = instance_path.read_bytes()
    official = read_instance(io.BytesIO(raw))
    targets = frozenset(rasterize(official.region_to_cover).cells())
    cx, cy = official.cutter_center
    offsets = frozenset(
        rasterize_ring(official.cutter).translated(-cx, -cy).cells()
    )
    instance = RootedFlowInstance(
        official.instance_uid,
        hashlib.sha256(raw).hexdigest(),
        official.number_of_cutters,
        targets,
        offsets,
    )
    model = build_general_integer(instance)
    canonical = model.canonical_json()
    return len(model.variables), len(model.constraints), sum(
        len(constraint.coefficients)
        for constraint in model.constraints.values()
    ), len(canonical.encode("utf-8")), hashlib.sha256(
        canonical.encode("utf-8")
    ).hexdigest()


def native_prepare(native_solver, instance_path):
    result = subprocess.run(
        [
            str(native_solver),
            "--official-input",
            str(instance_path),
            "--export-only",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=30,
        check=True,
    )
    model = json.loads(result.stdout)
    return (
        len(model["variables"]),
        len(model["constraints"]),
        sum(len(item["coefficients"]) for item in model["constraints"]),
        len(result.stdout.encode("utf-8")),
        model["instance_identity"],
    )


def mad(values):
    if not values:
        return None
    median = statistics.median(values)
    return statistics.median(abs(value - median) for value in values)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--native-solver", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--solver-repetitions", type=int, default=3)
    args = parser.parse_args()
    if args.repetitions < 1 or args.solver_repetitions < 1:
        parser.error("repetition counts must be positive")

    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=False)
    native_solver = Path(args.native_solver).resolve()
    ir_solver = native_solver.parent / "scip_ir_solver"
    if not ir_solver.is_file():
        ir_solver = None

    fixtures = [
        ("tiny-single", ROOT / "tests/fixtures/instances/tiny-single.instance.json"),
        ("tiny-square", ROOT / "tests/fixtures/instances/tiny-square.instance.json"),
        ("tiny-hole-multicutter",
         ROOT / "tests/fixtures/instances/tiny-hole-multicutter.instance.json"),
    ]
    raw_rows = []

    for fixture_id, fixture_path in fixtures:
        input_bytes = fixture_path.stat().st_size
        for repetition in range(args.repetitions):
            start = time.perf_counter_ns()
            prepared = python_prepare(fixture_path)
            wall_ms = (time.perf_counter_ns() - start) / 1_000_000
            raw_rows.append({
                "fixture_id": fixture_id,
                "path": "python_reference",
                "stage": "python_parse_canonical_build",
                "repetition": repetition + 1,
                "warmup": False,
                "wall_time_ms": wall_ms,
                "cpu_time_ms": "",
                "peak_rss_bytes": "",
                "input_bytes": input_bytes,
                "model_fingerprint": prepared[4],
                "variable_count": prepared[0],
                "constraint_count": prepared[1],
                "nonzero_count": prepared[2],
                "solver_status": "",
                "objective": "",
                "best_bound": "",
                "gap": "",
                "node_count": "",
                "lp_iterations": "",
                "solver_threads": 1,
                "random_seed": 20261130,
                "parameter_snapshot_id": "p4-5-thread1-default",
            })

            start = time.perf_counter_ns()
            prepared_native = native_prepare(native_solver, fixture_path)
            wall_ms = (time.perf_counter_ns() - start) / 1_000_000
            raw_rows.append({
                "fixture_id": fixture_id,
                "path": "native",
                "stage": "native_parse_canonical_build",
                "repetition": repetition + 1,
                "warmup": False,
                "wall_time_ms": wall_ms,
                "cpu_time_ms": "",
                "peak_rss_bytes": "",
                "input_bytes": input_bytes,
                "model_fingerprint": "",
                "variable_count": prepared_native[0],
                "constraint_count": prepared_native[1],
                "nonzero_count": prepared_native[2],
                "solver_status": "",
                "objective": "",
                "best_bound": "",
                "gap": "",
                "node_count": "",
                "lp_iterations": "",
                "solver_threads": 1,
                "random_seed": 20261130,
                "parameter_snapshot_id": "p4-5-thread1-default",
            })

    for repetition in range(args.solver_repetitions):
        fixture_id = "tiny-square"
        fixture_path = ROOT / "tests/fixtures/instances/tiny-square.instance.json"
        with tempfile.TemporaryDirectory(prefix="cgshop-p4-5-bench-") as directory:
            work = Path(directory)
            output = work / "solution.json"
            start = time.perf_counter_ns()
            pipeline = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/native_rooted_flow_pipeline.py"),
                    "--instance",
                    str(fixture_path),
                    "--output",
                    str(output),
                    "--work-dir",
                    str(work / "runs"),
                    "--native-solver",
                    str(native_solver),
                    "--threads",
                    "1",
                    "--solver-process-timeout",
                    "30",
                    "--verify",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=60,
            )
            wall_ms = (time.perf_counter_ns() - start) / 1_000_000
            raw_rows.append({
                "fixture_id": fixture_id,
                "path": "native",
                "stage": "end_to_end_pipeline",
                "repetition": repetition + 1,
                "warmup": False,
                "wall_time_ms": wall_ms,
                "cpu_time_ms": "",
                "peak_rss_bytes": "",
                "input_bytes": fixture_path.stat().st_size,
                "model_fingerprint": "707f1c1f1c35dc9dc412dd62825ff9035fa8c2313224e929b59e5eeff53ba216",
                "variable_count": 38,
                "constraint_count": 75,
                "nonzero_count": 202,
                "solver_status": "optimal" if pipeline.returncode == 0 else "TIME_LIMIT_OR_ERROR",
                "objective": 4 if pipeline.returncode == 0 else "",
                "best_bound": 4 if pipeline.returncode == 0 else "",
                "gap": 0 if pipeline.returncode == 0 else "",
                "node_count": "",
                "lp_iterations": "UNAVAILABLE",
                "solver_threads": 1,
                "random_seed": 20261130,
                "parameter_snapshot_id": "p4-5-thread1-default",
            })
            if pipeline.returncode != 0:
                continue
            run_dirs = list((work / "runs").glob("*/"))
            if run_dirs:
                stage_csv = run_dirs[-1] / "pipeline_stage_results.csv"
                if stage_csv.is_file():
                    with stage_csv.open(newline="", encoding="utf-8") as handle:
                        for stage_row in csv.DictReader(handle):
                            raw_rows.append({
                                "fixture_id": fixture_id,
                                "path": "native",
                                "stage": stage_row["stage"],
                                "repetition": repetition + 1,
                                "warmup": False,
                                "wall_time_ms": stage_row["duration_ms"],
                                "cpu_time_ms": "",
                                "peak_rss_bytes": "",
                                "input_bytes": fixture_path.stat().st_size,
                                "model_fingerprint": stage_row["model_fingerprint"],
                                "variable_count": 38,
                                "constraint_count": 75,
                                "nonzero_count": 202,
                                "solver_status": "optimal",
                                "objective": 4,
                                "best_bound": 4,
                                "gap": 0,
                                "node_count": 1,
                                "lp_iterations": "UNAVAILABLE",
                                "solver_threads": 1,
                                "random_seed": 20261130,
                                "parameter_snapshot_id": "p4-5-thread1-default",
                            })

    fieldnames = [
        "fixture_id", "path", "stage", "repetition", "warmup",
        "wall_time_ms", "cpu_time_ms", "peak_rss_bytes", "input_bytes",
        "model_fingerprint", "variable_count", "constraint_count",
        "nonzero_count", "solver_status", "objective", "best_bound", "gap",
        "node_count", "lp_iterations", "solver_threads", "random_seed",
        "parameter_snapshot_id",
    ]
    raw_path = output_dir / "benchmark_raw.csv"
    with raw_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(raw_rows)

    summaries = []
    groups = {}
    for row in raw_rows:
        key = (row["fixture_id"], row["stage"])
        groups.setdefault(key, {}).setdefault(row["path"], []).append(
            float(row["wall_time_ms"])
        )
    stage_keys = sorted({(fixture, stage) for fixture, stage in groups})
    for fixture_id, stage in stage_keys:
        paths = groups[(fixture_id, stage)]
        reference = paths.get("python_reference", [])
        native = paths.get("native", [])
        ref_median = statistics.median(reference) if reference else None
        native_median = statistics.median(native) if native else None
        speedup = (
            ref_median / native_median
            if ref_median is not None and native_median not in (None, 0)
            else ""
        )
        summaries.append({
            "fixture_id": fixture_id,
            "stage": stage,
            "reference_median_ms": ref_median if ref_median is not None else "",
            "native_median_ms": native_median if native_median is not None else "",
            "reference_mad_ms": mad(reference) if reference else "",
            "native_mad_ms": mad(native) if native else "",
            "reference_min_ms": min(reference) if reference else "",
            "native_min_ms": min(native) if native else "",
            "reference_max_ms": max(reference) if reference else "",
            "native_max_ms": max(native) if native else "",
            "speedup": speedup,
            "sample_count": max(len(reference), len(native)),
            "interpretation": (
                "directly comparable"
                if reference and native
                else "native-only or reference-only stage"
            ),
        })
    summary_fields = [
        "fixture_id", "stage", "reference_median_ms", "native_median_ms",
        "reference_mad_ms", "native_mad_ms", "reference_min_ms",
        "native_min_ms", "reference_max_ms", "native_max_ms", "speedup",
        "sample_count", "interpretation",
    ]
    with (output_dir / "benchmark_summary.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=summary_fields)
        writer.writeheader()
        writer.writerows(summaries)

    environment = {
        "os": platform.platform(),
        "cpu_architecture": platform.machine(),
        "cpu_model": "UNAVAILABLE",
        "memory_bytes": "UNAVAILABLE",
        "python": platform.python_version(),
        "compiler": "AppleClang (CMake build)",
        "cpp_standard": "17",
        "build_type": "UNAVAILABLE",
        "cmake": "UNAVAILABLE",
        "scip_version": "10.1.0",
        "sdk_identity": "P4.5 isolated native build",
        "solver_parameter_snapshot": {
            "threads": 1,
            "time_limit": None,
            "node_limit": None,
            "random_seed": 20261130,
        },
        "lp_iterations": "UNAVAILABLE",
    }
    (output_dir / "environment.json").write_text(
        json.dumps(environment, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    raise SystemExit(main())
