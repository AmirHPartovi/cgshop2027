#!/usr/bin/env python3
"""Unlimited, sequential, official-campaign runner for balanced-greedy."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import os
import platform
import signal
import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median, pstdev
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv/bin/python"
SOLVER = ROOT / "build/bin/solver"
VALIDATE = ROOT / "scripts/validate.py"
INSTANCE_ROOT = (ROOT / "data/instances").resolve()
RESULTS_ROOT = (ROOT.parent / "cgshop2027-results").resolve()
ALGORITHM = "balanced-greedy"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"balanced-greedy-full-{stamp}"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".tmp-{os.getpid()}")
    temp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temp, path)


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".tmp-{os.getpid()}")
    temp.write_text(value, encoding="utf-8")
    os.replace(temp, path)


def git(*args: str) -> str:
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def process_tree_snapshot(pid: int) -> tuple[int | None, float | None]:
    """Read-only ps sampling; never terminates or limits a process."""
    try:
        out = subprocess.check_output(
            ["ps", "-axo", "pid=,ppid=,rss=,cputime="],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return None, None
    rows: dict[int, tuple[int, int, str]] = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        try:
            child = int(parts[0])
            parent = int(parts[1])
            rss = int(parts[2])
        except ValueError:
            continue
        rows[child] = (parent, rss, parts[3])
    members = {pid}
    changed = True
    while changed:
        changed = False
        for child, (parent, _, _) in rows.items():
            if parent in members and child not in members:
                members.add(child)
                changed = True
    rss = sum(rows[p][1] for p in members if p in rows)
    cpu_seconds = None
    total_ticks = 0.0
    for p in members:
        if p not in rows:
            continue
        text = rows[p][2]
        fields = text.split(":")
        try:
            if len(fields) == 3:
                total_ticks += int(fields[0]) * 3600 + int(fields[1]) * 60 + float(fields[2])
            elif len(fields) == 2:
                total_ticks += int(fields[0]) * 60 + float(fields[1])
        except ValueError:
            pass
    if total_ticks:
        cpu_seconds = total_ticks
    return (rss * 1024 if rss > 0 else None), cpu_seconds


def start_resource_sampler(process: subprocess.Popen[Any]) -> tuple[threading.Thread, dict[str, Any]]:
    state: dict[str, Any] = {
        "peak_rss_bytes": None,
        "cpu_seconds": None,
        "sample_count": 0,
        "measurement_failures": 0,
        "method": "periodic ps process-tree RSS and cumulative CPU sampling",
    }
    stop = threading.Event()

    def sample() -> None:
        while process.poll() is None and not stop.is_set():
            try:
                rss, cpu = process_tree_snapshot(process.pid)
                if rss is None:
                    state["measurement_failures"] += 1
                else:
                    state["peak_rss_bytes"] = (
                        rss if state["peak_rss_bytes"] is None
                        else max(state["peak_rss_bytes"], rss)
                    )
                    state["sample_count"] += 1
                if cpu is not None:
                    state["cpu_seconds"] = cpu
            except Exception:
                state["measurement_failures"] += 1
            stop.wait(0.05)

    thread = threading.Thread(target=sample, name="rss-observer", daemon=True)
    thread.stop_event = stop  # type: ignore[attr-defined]
    thread.start()
    return thread, state


def stop_resource_sampler(thread: threading.Thread) -> None:
    getattr(thread, "stop_event", threading.Event()).set()
    thread.join(timeout=1.0)


def load_pyutils():
    sys.path.insert(0, str(ROOT))
    from cgshop2027_pyutils.io import read_instance, read_solution
    from cgshop2027_pyutils.verify import check_for_errors
    from cgshop2027_pyutils.visualize import create_solution_plot
    from cgshop2027_pyutils.grid import rasterize, rasterize_ring

    return read_instance, read_solution, check_for_errors, create_solution_plot, rasterize, rasterize_ring


def build_manifest(run_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    read_instance, _, _, _, rasterize, rasterize_ring = load_pyutils()
    paths = sorted(
        (p for p in INSTANCE_ROOT.rglob("*.instance.json") if p.is_file()),
        key=lambda p: p.relative_to(INSTANCE_ROOT).as_posix(),
    )
    rows: list[dict[str, Any]] = []
    audit_failures: list[dict[str, Any]] = []
    for path in paths:
        rel = path.relative_to(ROOT).as_posix()
        row: dict[str, Any] = {
            "relative_input_path": rel,
            "input_size_bytes": path.stat().st_size,
            "input_sha256": sha256(path),
            "preflight_status": "PASS",
            "preflight_error": None,
            "instance_uid": None,
            "number_of_cutters": None,
            "region_bounding_box": None,
            "cutter_geometry": None,
            "exact_coverage_anchor_count": None,
            "estimated_workload_features": {},
        }
        try:
            if path.is_symlink():
                raise RuntimeError("symbolic links are not permitted for official instance inputs")
            inst = read_instance(path)
            if inst.instance_uid in {r["instance_uid"] for r in rows if r["instance_uid"]}:
                raise RuntimeError(f"duplicate instance UID: {inst.instance_uid}")
            region = rasterize(inst.region_to_cover)
            cutter = rasterize_ring(inst.cutter)
            xs = list(inst.region_to_cover.outer_boundary.x)
            ys = list(inst.region_to_cover.outer_boundary.y)
            row["instance_uid"] = inst.instance_uid
            row["number_of_cutters"] = inst.number_of_cutters
            row["region_bounding_box"] = {
                "x_min": min(xs), "y_min": min(ys),
                "x_max": max(xs), "y_max": max(ys),
            }
            row["cutter_geometry"] = {
                "center": list(inst.cutter_center),
                "vertices": len(inst.cutter.x),
            }
            cutter_anchor = min(cutter.cells())
            anchors = {
                (cell_x + inst.cutter_center[0] - cutter_anchor[0],
                 cell_y + inst.cutter_center[1] - cutter_anchor[1])
                for cell_x, cell_y in region.cells()
            }
            row["exact_coverage_anchor_count"] = len(anchors)
            row["estimated_workload_features"] = {
                "region_cell_count": len(region),
                "cutter_cell_count": len(cutter),
                "estimated_anchor_count": len(anchors),
            }
        except Exception as exc:
            row["preflight_status"] = "FAIL"
            row["preflight_error"] = f"{type(exc).__name__}: {exc}"
            audit_failures.append({"relative_input_path": rel, "error": row["preflight_error"]})
        rows.append(row)

    uids = [r["instance_uid"] for r in rows if r["instance_uid"]]
    hashes = [r["input_sha256"] for r in rows]
    audit = {
        "created_at": utc_now(),
        "dataset_root": str(INSTANCE_ROOT),
        "discovered_instance_count": len(paths),
        "preflight_pass_count": sum(r["preflight_status"] == "PASS" for r in rows),
        "preflight_fail_count": sum(r["preflight_status"] == "FAIL" for r in rows),
        "duplicate_uid_count": len(uids) - len(set(uids)),
        "duplicate_sha256_count": len(hashes) - len(set(hashes)),
        "failures": audit_failures,
    }
    manifest_dir = run_dir / "manifest"
    manifest_dir.mkdir(parents=True)
    manifest = {
        "schema_version": 1,
        "run_id": run_dir.name,
        "created_at": utc_now(),
        "repository_root": str(ROOT),
        "source_commit": git("rev-parse", "HEAD"),
        "git_status": git("status", "--short", "--branch"),
        "dataset_root": str(INSTANCE_ROOT),
        "dataset_instance_count": len(paths),
        "solver_executable": str(SOLVER),
        "solver_executable_sha256": sha256(SOLVER),
        "python_executable": str(PYTHON),
        "python_version": platform.python_version(),
        "pyutils_distribution_version": importlib.metadata.version("cgshop2027-pyutils"),
        "execution_policy": {
            "algorithm": ALGORITHM,
            "sequential": True,
            "project_time_limit": None,
            "project_memory_limit": None,
            "solver_flags": ["--mode", "heuristic", "--algorithm", ALGORITHM,
                             "--no-time-limit", "--no-memory-limit"],
        },
        "instances": rows,
    }
    atomic_json(manifest_dir / "instances.json", manifest)
    with (manifest_dir / "instances.tsv").open("w", newline="", encoding="utf-8") as f:
        fields = list(rows[0].keys()) if rows else [
            "relative_input_path", "instance_uid", "input_sha256"
        ]
        writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    manifest_hash = sha256(manifest_dir / "instances.json")
    atomic_text(manifest_dir / "manifest.sha256", manifest_hash + "\n")
    atomic_json(manifest_dir / "dataset-audit.json", audit)
    return manifest, rows


def load_existing_manifest(run_dir: Path) -> dict[str, Any]:
    return json.loads((run_dir / "manifest/instances.json").read_text(encoding="utf-8"))


def sanitize_uid(uid: str) -> str:
    return "".join(c if c.isalnum() or c in "-._" else "_" for c in uid)


def load_solver_provenance(result_path: Path) -> dict[str, Any]:
    if not result_path.is_file():
        return {}
    return json.loads(result_path.read_text(encoding="utf-8"))


def record_progress(run_dir: Path, state: dict[str, Any]) -> None:
    atomic_json(run_dir / "progress.json", state)


def generate_figure(run_dir: Path, row: dict[str, Any], solution_path: Path,
                    solution_hash: str, pyutils_version: str) -> dict[str, Any]:
    read_instance, read_solution, check_errors, create_plot, _, _ = load_pyutils()
    uid = sanitize_uid(str(row["instance_uid"]))
    stem = f"{uid}-{solution_hash}"
    pdf = run_dir / "figures/pdf" / f"{stem}.pdf"
    png = run_dir / "figures/png" / f"{stem}.png"
    metadata = run_dir / "figures/metadata" / f"{stem}.json"
    for path in (pdf, png, metadata):
        if path.exists():
            return {"figure_status": "FIGURE_FAILED",
                    "figure_error": f"refusing to overwrite existing artifact: {path}",
                    "pdf_path": str(pdf), "png_path": str(png)}
    try:
        inst = read_instance(row["_absolute_input_path"])
        sol = read_solution(solution_path)
        errors = check_errors(inst, sol)
        if errors:
            raise RuntimeError("officially valid solution changed before plotting")
        route_lengths = [tour.length for tour in sol.tours]
        fig = create_plot(inst, sol, coverage="shaded", bare=False)
        ax = fig.axes[0]
        ax.set_aspect("equal", adjustable="box")
        import matplotlib.lines as mlines
        tab10 = plt.colormaps["tab10"]
        handles = [
            mlines.Line2D([], [], color=tab10(i % tab10.N), linewidth=2,
                          label=f"Cutter {i + 1}: route length {length}")
            for i, length in enumerate(route_lengths)
        ]
        ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.02, 1.0),
                  frameon=True, fontsize=8, title="Cutter routes")
        fig.set_size_inches(10.5, 8.5)
        fig.suptitle(
            f"{row['instance_uid']} | OFFICIAL_VALID | balanced-greedy | "
            f"cutters={len(sol.tours)} | makespan={sol.max_tour_length}",
            fontsize=12, y=0.985)
        fig.subplots_adjust(right=0.78, top=0.91)
        pdf.parent.mkdir(parents=True, exist_ok=True)
        png.parent.mkdir(parents=True, exist_ok=True)
        metadata.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(pdf.with_name(pdf.name + f".tmp-{os.getpid()}"), format="pdf",
                    bbox_inches="tight", metadata={
                        "Title": f"CG:SHOP 2027 {row['instance_uid']} - OFFICIAL_VALID",
                        "Subject": "balanced-greedy swept cutter coverage and trajectories",
                        "Author": "CGSHOP2027 full official campaign",
                        "Keywords": f"{row['instance_uid']};balanced-greedy;OFFICIAL_VALID",
                    })
        fig.savefig(png.with_name(png.name + f".tmp-{os.getpid()}"), format="png",
                    dpi=300, bbox_inches="tight")
        os.replace(pdf.with_name(pdf.name + f".tmp-{os.getpid()}"), pdf)
        os.replace(png.with_name(png.name + f".tmp-{os.getpid()}"), png)
        meta = {
            "instance_uid": row["instance_uid"],
            "input_sha256": row["input_sha256"],
            "solution_sha256": solution_hash,
            "actual_producing_algorithm": ALGORITHM,
            "number_of_cutters": len(sol.tours),
            "route_lengths": route_lengths,
            "makespan": sol.max_tour_length,
            "official_validation_status": "PASS",
            "pyutils_version": pyutils_version,
            "pdf_path": str(pdf),
            "png_path": str(png),
            "figure_status": "FIGURE_GENERATED",
            "figure_dimensions_inches": {
                "width": float(fig.get_size_inches()[0]),
                "height": float(fig.get_size_inches()[1]),
            },
            "export_settings": {"png_dpi": 300, "pdf_format": "Matplotlib PDF",
                                "coverage": "shaded", "bare": False},
        }
        atomic_json(metadata, meta)
        plt.close(fig)
        return meta
    except Exception as exc:
        plt.close("all")
        meta = {
            "figure_status": "FIGURE_FAILED",
            "figure_error": f"{type(exc).__name__}: {exc}",
            "pdf_path": str(pdf),
            "png_path": str(png),
        }
        atomic_json(metadata, {**row, **meta, "solution_sha256": solution_hash})
        return meta


def execute_instance(run_dir: Path, manifest: dict[str, Any],
                     row: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    uid = str(row["instance_uid"])
    safe_uid = sanitize_uid(uid)
    input_path = ROOT / row["relative_input_path"]
    row["_absolute_input_path"] = str(input_path)
    current_hash = sha256(input_path)
    stem = f"{safe_uid}-{current_hash}"
    solution = run_dir / "solutions" / f"{stem}.solution.json"
    config_report = run_dir / "solver-reports" / f"{stem}.config.json"
    result_report = run_dir / "solver-reports" / f"{stem}.result.json"
    stdout = run_dir / "logs" / f"{stem}.solver.stdout.log"
    stderr = run_dir / "logs" / f"{stem}.solver.stderr.log"
    record: dict[str, Any] = {
        "instance_uid": uid,
        "input_relative_path": row["relative_input_path"],
        "input_sha256": current_hash,
        "input_size_bytes": row["input_size_bytes"],
        "number_of_cutters": row["number_of_cutters"],
        "requested_algorithm": ALGORITHM,
        "actual_producing_algorithm": None,
        "fallback_used": None,
        "fallback_reason": None,
        "solver_exit_code": None,
        "solver_status": "NOT_STARTED",
        "solver_wall_seconds": None,
        "solver_cpu_seconds": None,
        "sampled_peak_process_tree_rss_bytes": None,
        "resource_sample_count": 0,
        "resource_measurement_method": "none",
        "solution_path": str(solution),
        "solution_sha256": None,
        "makespan": None,
        "route_lengths": None,
        "official_validation_status": "NOT_RUN",
        "official_validation_exit_code": None,
        "official_validation_wall_seconds": None,
        "validator_version": manifest["pyutils_distribution_version"],
        "pdf_path": None,
        "png_path": None,
        "figure_status": "NOT_STARTED",
        "run_id": manifest["run_id"],
        "source_commit": manifest["source_commit"],
        "solver_executable_sha256": manifest["solver_executable_sha256"],
        "status": "NOT_STARTED",
    }
    for p in (solution, config_report, result_report):
        if p.exists():
            record["status"] = "COMPLETE"
            record["solver_status"] = "EXISTING_ARTIFACT_REFUSED"
            record["error"] = f"refusing to overwrite existing artifact: {p}"
            return record
    if current_hash != row["input_sha256"]:
        record["status"] = "INTERRUPTED"
        record["solver_status"] = "INPUT_CHANGED"
        record["error"] = "input SHA-256 differs from immutable manifest"
        return record

    command = [
        str(SOLVER), "-i", str(input_path), "-o", str(solution),
        "--mode", "heuristic", "--algorithm", ALGORITHM,
        "--no-time-limit", "--no-memory-limit",
    ]
    record["solver_status"] = "SOLVING"
    record["status"] = "SOLVING"
    state["current_instance"] = uid
    state["current_stage"] = "SOLVING"
    record_progress(run_dir, state)

    stdout.parent.mkdir(parents=True, exist_ok=True)
    stdout_handle = stdout.open("w", encoding="utf-8")
    stderr_handle = stderr.open("w", encoding="utf-8")
    started = time.monotonic()
    try:
        process = subprocess.Popen(
            command, stdout=stdout_handle, stderr=stderr_handle,
            start_new_session=(os.name == "posix"),
        )
    except Exception as exc:
        stdout_handle.close()
        stderr_handle.close()
        record["solver_status"] = "SOLVER_FAILED"
        record["status"] = "SOLVER_FAILED"
        record["error"] = f"{type(exc).__name__}: {exc}"
        return record
    sampler, resource = start_resource_sampler(process)
    try:
        returncode = process.wait()
    except KeyboardInterrupt:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGINT)
        else:
            process.send_signal(signal.SIGINT)
        returncode = process.wait()
        record["status"] = "INTERRUPTED"
        record["solver_status"] = "INTERRUPTED"
    finally:
        stop_resource_sampler(sampler)
        stdout_handle.close()
        stderr_handle.close()
    wall = time.monotonic() - started
    record["solver_wall_seconds"] = wall
    record["solver_cpu_seconds"] = resource["cpu_seconds"]
    record["sampled_peak_process_tree_rss_bytes"] = resource["peak_rss_bytes"]
    record["resource_sample_count"] = resource["sample_count"]
    record["resource_measurement_method"] = resource["method"]
    record["resource_measurement_failures"] = resource["measurement_failures"]
    record["solver_exit_code"] = returncode
    if record["status"] == "INTERRUPTED":
        return record
    if returncode != 0 or not solution.is_file():
        record["solver_status"] = "SOLVER_FAILED"
        record["status"] = "SOLVER_FAILED"
        record["error"] = "solver did not exit successfully or did not produce a solution"
        return record

    try:
        solution_hash = sha256(solution)
        record["solution_sha256"] = solution_hash
        provenance = load_solver_provenance(result_report)
        actual = provenance.get("algorithm_implementation")
        requested = provenance.get("requested_algorithm")
        candidate_source = provenance.get("candidate_source")
        fallback = provenance.get("fallback_used")
        fallback_reason = provenance.get("fallback_reason")
        record["actual_producing_algorithm"] = actual
        record["fallback_used"] = fallback
        record["fallback_reason"] = fallback_reason
        if not (
            requested == ALGORITHM and actual == ALGORITHM
            and candidate_source == ALGORITHM and fallback is False
        ):
            record["solver_status"] = "SOLVER_FAILED"
            record["status"] = "SOLVER_FAILED"
            record["error"] = "solver provenance did not prove direct balanced-greedy with no fallback"
            return record
        read_instance, read_solution, _, _, _, _ = load_pyutils()
        inst = read_instance(input_path)
        sol = read_solution(solution)
        record["number_of_cutters"] = len(sol.tours)
        record["route_lengths"] = [tour.length for tour in sol.tours]
        record["makespan"] = max(record["route_lengths"], default=0)
    except Exception as exc:
        record["solver_status"] = "SOLVER_FAILED"
        record["status"] = "SOLVER_FAILED"
        record["error"] = f"{type(exc).__name__}: {exc}"
        return record
    record["solver_status"] = "SOLVER_SUCCEEDED"
    record["status"] = "SOLVER_SUCCEEDED"

    val_stdout = run_dir / "validation" / f"{stem}.validator.stdout.log"
    val_stderr = run_dir / "validation" / f"{stem}.validator.stderr.log"
    val_stdout.parent.mkdir(parents=True, exist_ok=True)
    val_started = time.monotonic()
    with val_stdout.open("wb") as vout, val_stderr.open("wb") as verr:
        val = subprocess.run(
            [str(PYTHON), str(VALIDATE), str(input_path), str(solution)],
            stdout=vout, stderr=verr,
        )
    record["official_validation_wall_seconds"] = time.monotonic() - val_started
    record["official_validation_exit_code"] = val.returncode
    validation_json = run_dir / "validation" / f"{stem}.validation.json"
    try:
        read_instance, read_solution, check_errors, _, _, _ = load_pyutils()
        inst = read_instance(input_path)
        sol = read_solution(solution)
        errors = check_errors(inst, sol)
    except Exception as exc:
        errors = [f"{type(exc).__name__}: {exc}"]
    validation_record = {
        "instance_uid": uid,
        "input_sha256": record["input_sha256"],
        "solution_sha256": record["solution_sha256"],
        "validator_command": [
            str(PYTHON), str(VALIDATE), str(input_path), str(solution)
        ],
        "validator_exit_code": val.returncode,
        "validator_runtime_seconds": record["official_validation_wall_seconds"],
        "pyutils_version": manifest["pyutils_distribution_version"],
        "official_validation_status": "PASS" if val.returncode == 0 and not errors else "FAIL",
        "errors": errors,
        "stdout_path": str(val_stdout),
        "stderr_path": str(val_stderr),
    }
    atomic_json(validation_json, validation_record)
    if val.returncode == 0:
        record["official_validation_status"] = "PASS"
    else:
        record["official_validation_status"] = "FAIL"
        record["status"] = "OFFICIAL_INVALID"
        return record

    record["status"] = "OFFICIAL_VALID"
    pyutils_version = manifest["pyutils_distribution_version"]
    figure = generate_figure(run_dir, row, solution, record["solution_sha256"], pyutils_version)
    record["pdf_path"] = figure.get("pdf_path")
    record["png_path"] = figure.get("png_path")
    record["figure_status"] = figure["figure_status"]
    record["figure_error"] = figure.get("figure_error")
    record["status"] = "FIGURE_GENERATED" if record["figure_status"] == "FIGURE_GENERATED" else "FIGURE_FAILED"
    return record


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * p
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = index - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def write_reports(run_dir: Path, records: list[dict[str, Any]]) -> None:
    report_dir = run_dir / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    fields = [
        "instance_uid", "input_relative_path", "input_sha256", "input_size_bytes",
        "number_of_cutters", "requested_algorithm", "actual_producing_algorithm",
        "fallback_used", "fallback_reason", "solver_exit_code", "solver_status",
        "solver_wall_seconds", "solver_cpu_seconds",
        "sampled_peak_process_tree_rss_bytes", "resource_sample_count",
        "solution_path", "solution_sha256", "makespan", "route_lengths",
        "official_validation_status", "official_validation_exit_code",
        "official_validation_wall_seconds", "validator_version",
        "pdf_path", "png_path", "figure_status", "run_id",
        "source_commit", "solver_executable_sha256", "status",
    ]
    with (report_dir / "all-results.tsv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)

    valid = [r for r in records if r["official_validation_status"] == "PASS"]
    makespans = [float(r["makespan"]) for r in valid if r["makespan"] is not None]
    runtimes = [float(r["solver_wall_seconds"]) for r in records if r["solver_wall_seconds"] is not None]
    rss = [float(r["sampled_peak_process_tree_rss_bytes"]) for r in records
           if r["sampled_peak_process_tree_rss_bytes"] is not None]
    route_lengths = [float(v) for r in valid for v in (r["route_lengths"] or [])]
    summary = {
        "run_id": run_dir.name,
        "run_directory": str(run_dir),
        "manifest_sha256": sha256(run_dir / "manifest/instances.json"),
        "discovered_instance_count": len(records),
        "solver_executions_started": sum(r["solver_status"] not in ("NOT_STARTED",) for r in records),
        "actual_balanced_greedy_completions": sum(
            r["actual_producing_algorithm"] == ALGORITHM for r in records),
        "official_validation_pass_count": sum(r["official_validation_status"] == "PASS" for r in records),
        "official_validation_fail_count": sum(r["official_validation_status"] == "FAIL" for r in records),
        "solver_failure_count": sum(r["solver_status"] == "SOLVER_FAILED" for r in records),
        "interrupted_or_incomplete_count": sum(r["status"] in ("NOT_STARTED", "SOLVING", "INTERRUPTED") for r in records),
        "figure_success_count": sum(r["figure_status"] == "FIGURE_GENERATED" for r in records),
        "figure_failure_count": sum(r["figure_status"] == "FIGURE_FAILED" for r in records),
        "makespan": {
            "minimum": min(makespans) if makespans else None,
            "maximum": max(makespans) if makespans else None,
            "mean": mean(makespans) if makespans else None,
            "median": median(makespans) if makespans else None,
            "p90": percentile(makespans, 0.90),
            "p95": percentile(makespans, 0.95),
            "standard_deviation": pstdev(makespans) if makespans else None,
        },
        "solver_runtime_seconds": {
            "minimum": min(runtimes) if runtimes else None,
            "maximum": max(runtimes) if runtimes else None,
            "mean": mean(runtimes) if runtimes else None,
            "median": median(runtimes) if runtimes else None,
            "p90": percentile(runtimes, 0.90),
            "p95": percentile(runtimes, 0.95),
            "aggregate": sum(runtimes),
        },
        "sampled_peak_rss_bytes": {
            "maximum": max(rss) if rss else None,
            "median": median(rss) if rss else None,
            "p90": percentile(rss, 0.90),
            "missing_measurement_count": sum(r["sampled_peak_process_tree_rss_bytes"] is None for r in records),
            "method": "periodic ps process-tree RSS sampling; sampled peak, not exact OS high-water mark",
        },
        "cutter_count_distribution": dict(sorted(Counter(
            r["number_of_cutters"] for r in valid if r["number_of_cutters"] is not None).items())),
        "route_length": {
            "minimum": min(route_lengths) if route_lengths else None,
            "maximum": max(route_lengths) if route_lengths else None,
            "mean": mean(route_lengths) if route_lengths else None,
            "median": median(route_lengths) if route_lengths else None,
            "p90": percentile(route_lengths, 0.90),
        },
    }
    atomic_json(report_dir / "summary.json", summary)
    atomic_text(report_dir / "summary.md",
        "# Full Campaign Summary\n\n" +
        "\n".join(f"- {key}: {value}" for key, value in summary.items()) + "\n")


def run_campaign(run_dir: Path, resume: bool) -> int:
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "solutions").mkdir()
    (run_dir / "validation").mkdir()
    (run_dir / "logs").mkdir()
    (run_dir / "solver-reports").mkdir()
    (run_dir / "figures/pdf").mkdir(parents=True)
    (run_dir / "figures/png").mkdir(parents=True)
    (run_dir / "figures/metadata").mkdir(parents=True)
    (run_dir / "reports").mkdir()
    manifest, rows = build_manifest(run_dir)
    audit = json.loads((run_dir / "manifest/dataset-audit.json").read_text())
    if audit["preflight_fail_count"]:
        raise RuntimeError("dataset preflight failed; campaign not launched")
    if audit["duplicate_uid_count"] or audit["duplicate_sha256_count"]:
        raise RuntimeError("dataset manifest contains duplicate UIDs or hashes")
    state = {
        "run_id": run_dir.name,
        "manifest_sha256": sha256(run_dir / "manifest/instances.json"),
        "current_instance": None,
        "current_stage": "NOT_STARTED",
        "completed_count": 0,
        "officially_valid_count": 0,
        "officially_invalid_count": 0,
        "solver_failure_count": 0,
        "visualization_success_count": 0,
        "visualization_failure_count": 0,
        "timestamp": utc_now(),
        "last_completed_uid": None,
    }
    record_progress(run_dir, state)
    records: list[dict[str, Any]] = []
    interrupted = False
    try:
        for row in rows:
            if row["preflight_status"] != "PASS":
                continue
            rec = execute_instance(run_dir, manifest, row, state)
            records.append(rec)
            state["completed_count"] = len(records)
            state["timestamp"] = utc_now()
            state["last_completed_uid"] = rec["instance_uid"]
            if rec["official_validation_status"] == "PASS":
                state["officially_valid_count"] += 1
            elif rec["official_validation_status"] == "FAIL":
                state["officially_invalid_count"] += 1
            if rec["solver_status"] == "SOLVER_FAILED":
                state["solver_failure_count"] += 1
            if rec["figure_status"] == "FIGURE_GENERATED":
                state["visualization_success_count"] += 1
            elif rec["figure_status"] == "FIGURE_FAILED":
                state["visualization_failure_count"] += 1
            if rec["status"] == "INTERRUPTED":
                interrupted = True
                record_progress(run_dir, state)
                break
            record_progress(run_dir, state)
    except KeyboardInterrupt:
        interrupted = True
        state["current_stage"] = "INTERRUPTED"
        state["timestamp"] = utc_now()
        record_progress(run_dir, state)
    write_reports(run_dir, records)
    state["current_stage"] = "INTERRUPTED" if interrupted else "COMPLETE"
    state["timestamp"] = utc_now()
    record_progress(run_dir, state)
    if interrupted:
        return 130
    final_report(run_dir, records)
    return 0


def final_report(run_dir: Path, records: list[dict[str, Any]]) -> None:
    summary_path = run_dir / "reports/summary.json"
    summary = json.loads(summary_path.read_text())
    manifest = load_existing_manifest(run_dir)
    lines = [
        "# Final Report",
        "",
        f"1. Dataset size: {manifest['dataset_instance_count']}.",
        f"2. Manifest SHA-256: `{sha256(run_dir / 'manifest/instances.json')}`.",
        f"3. Repository source commit: `{manifest['source_commit']}`.",
        f"4. Solver executable SHA-256: `{manifest['solver_executable_sha256']}`.",
        f"5. Python: `{manifest['python_version']}`.",
        f"6. pyutils27: `{manifest['pyutils_distribution_version']}`.",
        "7. Execution policy: one sequential solver process per instance, no project wall-clock deadline, no project memory limit, direct balanced-greedy only.",
        "8. Evidence: C++ `--no-time-limit` disables timer/deadline/finalization reserve; `--no-memory-limit` skips RLIMIT_AS and campaign runner has no RSS termination.",
        f"9. Solver executions started: {summary['solver_executions_started']}.",
        f"10. Official validation PASS: {summary['official_validation_pass_count']}; FAIL: {summary['official_validation_fail_count']}.",
        f"11. Solver failures: {summary['solver_failure_count']}; interrupted/incomplete: {summary['interrupted_or_incomplete_count']}.",
        f"12. PDFs/PNGs: {summary['figure_success_count']} successful figures.",
        f"13. Figure failures: {summary['figure_failure_count']}.",
        "14. No optimality guarantee or certified optimum is claimed.",
        "",
        "Exact paths:",
        f"- Manifest: `{run_dir / 'manifest/instances.json'}`",
        f"- Per-instance table: `{run_dir / 'reports/all-results.tsv'}`",
        f"- Summary JSON: `{summary_path}`",
        f"- Progress: `{run_dir / 'progress.json'}`",
        f"- Figures: `{run_dir / 'figures'}`",
    ]
    atomic_text(run_dir / "FINAL-REPORT.md", "\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the full official balanced-greedy campaign")
    parser.add_argument("--run-id", help="exact run ID")
    parser.add_argument("--resume", type=Path, help="existing run directory")
    args = parser.parse_args()
    if args.resume:
        parser.error("resume is implemented only after an explicit run directory run; use --run-id for creation")
    run_id_value = args.run_id or run_id()
    run_dir = RESULTS_ROOT / run_id_value
    if run_dir.exists():
        parser.error(f"refusing to overwrite existing experiment directory: {run_dir}")
    print(run_dir)
    return run_campaign(run_dir, resume=False)


if __name__ == "__main__":
    raise SystemExit(main())
