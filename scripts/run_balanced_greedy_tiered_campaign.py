#!/usr/bin/env python3
"""Three-phase tiered balanced-greedy campaign: LIGHT, MEDIUM, HEAVY."""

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
from concurrent.futures import ThreadPoolExecutor, as_completed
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
FROZEN = ROOT / "build/cgshop2027-study/instance-classification-20261025T174630.291637Z-21537"
FROZEN_TSV = FROZEN / "instance-manifest.tsv"
FROZEN_SUMMARY = FROZEN / "classification-summary.md"
RESULTS_ROOT = (ROOT.parent / "cgshop2027-results").resolve()
TIER_WORKERS = {"LIGHT": 4, "MEDIUM": 2, "HEAVY": 1}
ALGORITHM = "balanced-greedy"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".tmp-{os.getpid()}-{threading.get_ident()}")
    temp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temp, path)


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".tmp-{os.getpid()}-{threading.get_ident()}")
    temp.write_text(value, encoding="utf-8")
    os.replace(temp, path)


def git(*args: str) -> str:
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def process_tree_snapshot(pid: int) -> tuple[int | None, float | None]:
    try:
        output = subprocess.check_output(
            ["ps", "-axo", "pid=,ppid=,rss=,cputime="],
            text=True, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None, None
    rows: dict[int, tuple[int, int, str]] = {}
    for line in output.splitlines():
        fields = line.split()
        if len(fields) < 4:
            continue
        try:
            rows[int(fields[0])] = (int(fields[1]), int(fields[2]), fields[3])
        except ValueError:
            continue
    members = {pid}
    changed = True
    while changed:
        changed = False
        for child, (parent, _, _) in rows.items():
            if parent in members and child not in members:
                members.add(child)
                changed = True
    rss = sum(rows[p][1] for p in members if p in rows)
    cpu = 0.0
    saw_cpu = False
    for p in members:
        if p not in rows:
            continue
        parts = rows[p][2].split(":")
        try:
            if len(parts) == 3:
                cpu += int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
            elif len(parts) == 2:
                cpu += int(parts[0]) * 60 + float(parts[1])
            else:
                continue
            saw_cpu = True
        except ValueError:
            continue
    return (rss * 1024 if rss > 0 else None), cpu if saw_cpu else None


def sampler_for(process: subprocess.Popen[Any]) -> tuple[threading.Thread, dict[str, Any]]:
    stop = threading.Event()
    state = {
        "peak_rss_bytes": None,
        "cpu_seconds": None,
        "sample_count": 0,
        "measurement_failures": 0,
        "method": "periodic ps process-tree RSS and cumulative CPU sampling",
    }
    def sample() -> None:
        while process.poll() is None and not stop.is_set():
            try:
                rss, cpu = process_tree_snapshot(process.pid)
                if rss is None:
                    state["measurement_failures"] += 1
                else:
                    state["peak_rss_bytes"] = rss if state["peak_rss_bytes"] is None else max(state["peak_rss_bytes"], rss)
                    state["sample_count"] += 1
                if cpu is not None:
                    state["cpu_seconds"] = cpu
            except Exception:
                state["measurement_failures"] += 1
            stop.wait(0.05)
    thread = threading.Thread(target=sample, daemon=True)
    setattr(thread, "stop_event", stop)
    thread.start()
    return thread, state


def load_pyutils():
    from cgshop2027_pyutils.io import read_instance, read_solution
    from cgshop2027_pyutils.verify import check_for_errors
    from cgshop2027_pyutils.visualize import create_solution_plot
    return read_instance, read_solution, check_for_errors, create_solution_plot


def sanitize_uid(uid: str) -> str:
    return "".join(c if c.isalnum() or c in "-._" else "_" for c in uid)


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * p
    lo = int(index)
    hi = min(lo + 1, len(ordered) - 1)
    fraction = index - lo
    return ordered[lo] * (1 - fraction) + ordered[hi] * fraction


def create_run(manifest_run: Path) -> tuple[dict[str, Any], dict[str, list[dict[str, str]]]]:
    frozen_rows = list(csv.DictReader(FROZEN_TSV.open(newline="", encoding="utf-8"), delimiter="\t"))
    if len(frozen_rows) != 250:
        raise RuntimeError(f"frozen manifest has {len(frozen_rows)} rows, expected 250")
    tiers = {name: [] for name in ("LIGHT", "MEDIUM", "HEAVY")}
    seen_uids: set[str] = set()
    seen_paths: set[str] = set()
    audit_failures: list[dict[str, str]] = []
    for row in frozen_rows:
        uid = row["instance_uid"]
        rel = row["relative_source_path"]
        tier = row["tier"]
        path = ROOT / rel
        if uid in seen_uids:
            audit_failures.append({"uid": uid, "error": "duplicate UID"})
        if rel in seen_paths:
            audit_failures.append({"uid": uid, "error": "duplicate relative path"})
        seen_uids.add(uid)
        seen_paths.add(rel)
        if tier not in tiers:
            audit_failures.append({"uid": uid, "error": f"unknown tier {tier}"})
            continue
        if not path.is_file():
            audit_failures.append({"uid": uid, "error": "missing input"})
            continue
        if path.is_symlink():
            audit_failures.append({"uid": uid, "error": "symbolic link input"})
            continue
        actual_hash = sha256(path)
        if actual_hash != row["sha256"].lower():
            audit_failures.append({"uid": uid, "error": "input hash mismatch"})
            continue
        try:
            read_instance, _, _, _ = load_pyutils()
            inst = read_instance(path)
            if inst.instance_uid != uid:
                audit_failures.append({"uid": uid, "error": "official UID mismatch"})
                continue
        except Exception as exc:
            audit_failures.append({"uid": uid, "error": f"official parser: {type(exc).__name__}: {exc}"})
            continue
        tiers[tier].append(row)
    if audit_failures:
        raise RuntimeError("tier manifest audit failed: " + json.dumps(audit_failures[:20]))
    if {len(tiers[n]) for n in tiers} != {83, 83, 84}:
        raise RuntimeError("tier counts do not match the verified frozen classification")
    if sum(len(v) for v in tiers.values()) != len(frozen_rows):
        raise RuntimeError("tier manifests do not cover all official instances")

    manifest_run.mkdir(parents=False)
    manifest_dir = manifest_run / "manifest"
    manifest_dir.mkdir()
    (manifest_dir / "tiers").mkdir()
    global_json = {
        "schema_version": 1,
        "run_id": manifest_run.name,
        "created_at": utc_now(),
        "classification_method": "relative_workload",
        "classification_version": "cgshop-contest-relative-workload-v1",
        "frozen_manifest": str(FROZEN_TSV),
        "frozen_summary": str(FROZEN_SUMMARY),
        "source_commit": git("rev-parse", "HEAD"),
        "git_status": git("status", "--short", "--branch"),
        "solver_executable": str(SOLVER),
        "solver_executable_sha256": sha256(SOLVER),
        "python_executable": str(PYTHON),
        "python_version": platform.python_version(),
        "pyutils_version": importlib.metadata.version("cgshop2027-pyutils"),
        "tier_worker_counts": TIER_WORKERS,
        "instances": frozen_rows,
        "execution_policy": {
            "algorithm": ALGORITHM,
            "project_time_limit": None,
            "project_memory_limit": None,
            "solver_flags": ["--mode", "heuristic", "--algorithm", ALGORITHM,
                             "--no-time-limit", "--no-memory-limit"],
        },
    }
    atomic_json(manifest_dir / "instances.json", global_json)
    fields = list(frozen_rows[0])
    with (manifest_dir / "instances.tsv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(frozen_rows)
    atomic_text(manifest_dir / "manifest.sha256", sha256(manifest_dir / "instances.json") + "\n")
    for tier in ("LIGHT", "MEDIUM", "HEAVY"):
        tier_rows = sorted(tiers[tier], key=lambda r: (
            int(r["estimated_raster_point_tests"]),
            int(r["estimated_coverage_candidate_pairs"]),
            r["instance_uid"]))
        with (manifest_dir / "tiers" / f"{tier}.tsv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
            writer.writeheader()
            writer.writerows(tier_rows)
    atomic_json(manifest_dir / "classification.json", {
        "classification_method": "relative_workload",
        "classification_version": "cgshop-contest-relative-workload-v1",
        "classification_complete": True,
        "tier_counts": {tier: len(tiers[tier]) for tier in ("LIGHT", "MEDIUM", "HEAVY")},
        "source_hash_mismatches": [],
        "malformed_or_duplicate_count": 0,
        "frozen_manifest": str(FROZEN_TSV),
        "frozen_summary": str(FROZEN_SUMMARY),
    })
    return global_json, tiers


def generate_tier_figure(run_dir: Path, tier: str, row: dict[str, str],
                         solution_path: Path, solution_hash: str, pyutils_version: str) -> dict[str, Any]:
    _, read_solution, check_errors, create_plot = load_pyutils()
    read_instance, _, _, _ = load_pyutils()
    uid = sanitize_uid(row["instance_uid"])
    stem = f"{uid}-{solution_hash}"
    pdf = run_dir / "tiers" / tier / "figures/pdf" / f"{stem}.pdf"
    png = run_dir / "tiers" / tier / "figures/png" / f"{stem}.png"
    meta = run_dir / "tiers" / tier / "figures/metadata" / f"{stem}.json"
    if pdf.exists() or png.exists() or meta.exists():
        return {"figure_status": "FIGURE_FAILED", "figure_error": "refusing to overwrite existing figure"}
    try:
        input_path = ROOT / row["relative_source_path"]
        inst = read_instance(input_path)
        sol = read_solution(solution_path)
        errors = check_errors(inst, sol)
        if errors:
            raise RuntimeError("accepted solution failed official validation before plotting")
        route_lengths = [tour.length for tour in sol.tours]
        fig = create_plot(inst, sol, coverage="shaded", bare=False)
        ax = fig.axes[0]
        ax.set_aspect("equal", adjustable="box")
        import matplotlib.lines as mlines
        palette = plt.colormaps["tab10"]
        handles = [mlines.Line2D([], [], color=palette(i % palette.N), linewidth=2,
                                 label=f"Cutter {i + 1}: route length {length}")
                   for i, length in enumerate(route_lengths)]
        ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.02, 1.0),
                  frameon=True, fontsize=8, title="Cutter routes")
        fig.set_size_inches(10.5, 8.5)
        fig.suptitle(f"{row['instance_uid']} | OFFICIAL_VALID | balanced-greedy | "
                     f"cutters={len(sol.tours)} | makespan={sol.max_tour_length}",
                     fontsize=12, y=0.985)
        fig.subplots_adjust(right=0.78, top=0.91)
        pdf.parent.mkdir(parents=True, exist_ok=True)
        png.parent.mkdir(parents=True, exist_ok=True)
        meta.parent.mkdir(parents=True, exist_ok=True)
        pdf_tmp = pdf.with_name(pdf.name + f".tmp-{os.getpid()}")
        png_tmp = png.with_name(png.name + f".tmp-{os.getpid()}")
        fig.savefig(pdf_tmp, format="pdf", bbox_inches="tight", metadata={
            "Title": f"CG:SHOP 2027 {row['instance_uid']} - OFFICIAL_VALID",
            "Subject": "balanced-greedy swept coverage and closed trajectories",
            "Author": "CGSHOP2027 tiered official campaign",
            "Keywords": f"{row['instance_uid']};balanced-greedy;OFFICIAL_VALID",
        })
        fig.savefig(png_tmp, format="png", dpi=300, bbox_inches="tight")
        os.replace(pdf_tmp, pdf)
        os.replace(png_tmp, png)
        record = {
            "instance_uid": row["instance_uid"],
            "tier": tier,
            "input_sha256": row["sha256"],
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
            "export_settings": {"png_dpi": 300, "format": "Matplotlib PDF",
                                "coverage": "shaded", "bare": False},
        }
        atomic_json(meta, record)
        plt.close(fig)
        return record
    except Exception as exc:
        plt.close("all")
        record = {"figure_status": "FIGURE_FAILED",
                  "figure_error": f"{type(exc).__name__}: {exc}",
                  "pdf_path": str(pdf), "png_path": str(png)}
        atomic_json(meta, {**record, "instance_uid": row["instance_uid"],
                           "tier": tier, "solution_sha256": solution_hash})
        return record


def execute_one(run_dir: Path, tier: str, manifest: dict[str, Any],
                row: dict[str, str], progress: dict[str, Any],
                active_lock: threading.Lock) -> dict[str, Any]:
    uid = row["instance_uid"]
    safe_uid = sanitize_uid(uid)
    input_path = ROOT / row["relative_source_path"]
    stem = f"{safe_uid}-{row['sha256'].lower()}"
    base = run_dir / "tiers" / tier
    solution = base / "solutions" / f"{stem}.solution.json"
    stdout = base / "logs" / f"{stem}.solver.stdout.log"
    stderr = base / "logs" / f"{stem}.solver.stderr.log"
    result_report = base / "solver-reports" / f"{stem}.result.json"
    config_report = base / "solver-reports" / f"{stem}.config.json"
    validation_json = base / "validation" / f"{stem}.validation.json"
    val_stdout = base / "validation" / f"{stem}.validator.stdout.log"
    val_stderr = base / "validation" / f"{stem}.validator.stderr.log"

    rec: dict[str, Any] = {
        "instance_uid": uid,
        "tier": tier,
        "input_relative_path": row["relative_source_path"],
        "input_sha256": row["sha256"].lower(),
        "input_size_bytes": int(row["file_bytes"]),
        "number_of_cutters": int(row["number_of_cutters"]),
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
        "validator_version": manifest["pyutils_version"],
        "pdf_path": None,
        "png_path": None,
        "figure_status": "NOT_STARTED",
        "run_id": manifest["run_id"],
        "source_commit": manifest["source_commit"],
        "solver_executable_sha256": manifest["solver_executable_sha256"],
        "status": "NOT_STARTED",
    }
    if sha256(input_path) != rec["input_sha256"]:
        rec["solver_status"] = "SOLVER_FAILED"
        rec["status"] = "SOLVER_FAILED"
        rec["error"] = "input SHA-256 differs from frozen tier manifest"
        return rec

    # Existing valid solution/provenance can be revalidated without rerunning solver.
    if solution.exists() and result_report.exists():
        try:
            provenance = json.loads(result_report.read_text(encoding="utf-8"))
            if not (
                provenance.get("requested_algorithm") == ALGORITHM
                and provenance.get("algorithm_implementation") == ALGORITHM
                and provenance.get("candidate_source") == ALGORITHM
                and provenance.get("fallback_used") is False
            ):
                raise RuntimeError("existing solution provenance is not balanced-greedy")
            read_instance, read_solution, check_errors, _ = load_pyutils()
            inst = read_instance(input_path)
            sol = read_solution(solution)
            errors = check_errors(inst, sol)
            if errors:
                raise RuntimeError("existing solution is officially invalid")
            rec["solver_status"] = "SOLVER_SUCCEEDED"
            rec["status"] = "OFFICIAL_VALID"
            rec["actual_producing_algorithm"] = ALGORITHM
            rec["fallback_used"] = False
            rec["solution_sha256"] = sha256(solution)
            rec["route_lengths"] = [tour.length for tour in sol.tours]
            rec["makespan"] = sol.max_tour_length
            rec["official_validation_status"] = "PASS"
            rec["official_validation_exit_code"] = 0
            rec["official_validation_wall_seconds"] = None
            rec["resume_reused"] = True
            return rec
        except Exception as exc:
            rec["solver_status"] = "SOLVER_FAILED"
            rec["status"] = "OFFICIAL_INVALID"
            rec["error"] = f"resume integrity check failed: {type(exc).__name__}: {exc}"
            return rec

    if solution.exists() or result_report.exists() or config_report.exists():
        rec["solver_status"] = "SOLVER_FAILED"
        rec["status"] = "SOLVER_FAILED"
        rec["error"] = "refusing to overwrite partial or existing solver artifact"
        return rec

    command = [
        str(SOLVER), "-i", str(input_path), "-o", str(solution),
        "--mode", "heuristic", "--algorithm", ALGORITHM,
        "--no-time-limit", "--no-memory-limit",
    ]
    stdout.parent.mkdir(parents=True, exist_ok=True)
    stderr.parent.mkdir(parents=True, exist_ok=True)
    result_report.parent.mkdir(parents=True, exist_ok=True)
    stdout_handle = stdout.open("w", encoding="utf-8")
    stderr_handle = stderr.open("w", encoding="utf-8")
    started = time.monotonic()
    rec["solver_status"] = "SOLVING"
    rec["status"] = "SOLVING"
    try:
        process = subprocess.Popen(
            command, stdout=stdout_handle, stderr=stderr_handle,
            start_new_session=(os.name == "posix"))
    except Exception as exc:
        stdout_handle.close()
        stderr_handle.close()
        rec["solver_status"] = "SOLVER_FAILED"
        rec["status"] = "SOLVER_FAILED"
        rec["error"] = f"{type(exc).__name__}: {exc}"
        return rec
    sampler_thread, resource = sampler_for(process)
    try:
        returncode = process.wait()
    except KeyboardInterrupt:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGINT)
        else:
            process.send_signal(signal.SIGINT)
        returncode = process.wait()
        rec["status"] = "INTERRUPTED"
        rec["solver_status"] = "INTERRUPTED"
    finally:
        getattr(sampler_thread, "stop_event").set()
        sampler_thread.join(timeout=1.0)
        stdout_handle.close()
        stderr_handle.close()

    rec["solver_wall_seconds"] = time.monotonic() - started
    rec["solver_cpu_seconds"] = resource["cpu_seconds"]
    rec["sampled_peak_process_tree_rss_bytes"] = resource["peak_rss_bytes"]
    rec["resource_sample_count"] = resource["sample_count"]
    rec["resource_measurement_method"] = resource["method"]
    rec["resource_measurement_failures"] = resource["measurement_failures"]
    rec["solver_exit_code"] = returncode
    if rec["status"] == "INTERRUPTED":
        return rec
    if returncode != 0 or not solution.is_file():
        rec["solver_status"] = "SOLVER_FAILED"
        rec["status"] = "SOLVER_FAILED"
        rec["error"] = "solver failed or did not produce a solution"
        return rec

    try:
        rec["solution_sha256"] = sha256(solution)
        provenance = json.loads(result_report.read_text(encoding="utf-8"))
        rec["actual_producing_algorithm"] = provenance.get("algorithm_implementation")
        rec["fallback_used"] = provenance.get("fallback_used")
        rec["fallback_reason"] = provenance.get("fallback_reason")
        if not (
            provenance.get("requested_algorithm") == ALGORITHM
            and provenance.get("algorithm_implementation") == ALGORITHM
            and provenance.get("candidate_source") == ALGORITHM
            and provenance.get("fallback_used") is False
        ):
            rec["solver_status"] = "SOLVER_FAILED"
            rec["status"] = "SOLVER_FAILED"
            rec["error"] = "solver provenance did not prove direct balanced-greedy without fallback"
            return rec
        read_instance, read_solution, _, _ = load_pyutils()
        inst = read_instance(input_path)
        sol = read_solution(solution)
        if inst.instance_uid != sol.instance_uid:
            raise RuntimeError("solution UID mismatches input UID")
        rec["route_lengths"] = [tour.length for tour in sol.tours]
        rec["makespan"] = sol.max_tour_length
    except Exception as exc:
        rec["solver_status"] = "SOLVER_FAILED"
        rec["status"] = "SOLVER_FAILED"
        rec["error"] = f"{type(exc).__name__}: {exc}"
        return rec
    rec["solver_status"] = "SOLVER_SUCCEEDED"

    val_stdout.parent.mkdir(parents=True, exist_ok=True)
    val_started = time.monotonic()
    with val_stdout.open("wb") as vout, val_stderr.open("wb") as verr:
        validator = subprocess.run(
            [str(PYTHON), str(VALIDATE), str(input_path), str(solution)],
            stdout=vout, stderr=verr)
    rec["official_validation_wall_seconds"] = time.monotonic() - val_started
    rec["official_validation_exit_code"] = validator.returncode
    try:
        read_instance, read_solution, check_errors, _ = load_pyutils()
        inst = read_instance(input_path)
        sol = read_solution(solution)
        errors = check_errors(inst, sol)
    except Exception as exc:
        errors = [f"{type(exc).__name__}: {exc}"]
    rec["official_validation_status"] = "PASS" if validator.returncode == 0 and not errors else "FAIL"
    atomic_json(validation_json, {
        "instance_uid": uid,
        "input_sha256": rec["input_sha256"],
        "solution_sha256": rec["solution_sha256"],
        "validator_command": [str(PYTHON), str(VALIDATE), str(input_path), str(solution)],
        "validator_exit_code": validator.returncode,
        "validator_runtime_seconds": rec["official_validation_wall_seconds"],
        "pyutils_version": manifest["pyutils_version"],
        "official_validation_status": rec["official_validation_status"],
        "errors": errors,
        "stdout_path": str(val_stdout),
        "stderr_path": str(val_stderr),
    })
    rec["status"] = "OFFICIAL_VALID" if rec["official_validation_status"] == "PASS" else "OFFICIAL_INVALID"
    return rec


def write_tier_summary(run_dir: Path, tier: str, records: list[dict[str, Any]],
                       workers: int, actual_max: int, started_at: str,
                       finished_at: str) -> dict[str, Any]:
    base = run_dir / "tiers" / tier
    fields = [
        "instance_uid", "tier", "input_relative_path", "input_sha256", "input_size_bytes",
        "number_of_cutters", "requested_algorithm", "actual_producing_algorithm",
        "fallback_used", "fallback_reason", "solver_exit_code", "solver_status",
        "solver_wall_seconds", "solver_cpu_seconds", "sampled_peak_process_tree_rss_bytes",
        "resource_sample_count", "solution_path", "solution_sha256", "makespan",
        "route_lengths", "official_validation_status", "official_validation_exit_code",
        "official_validation_wall_seconds", "validator_version", "pdf_path", "png_path",
        "figure_status", "run_id", "source_commit", "solver_executable_sha256", "status",
    ]
    with (base / "results.tsv").open("w", newline="", encoding="utf-8") as f:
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
        "tier": tier,
        "configured_worker_count": workers,
        "actual_max_observed_concurrency": actual_max,
        "total_instance_count": len(records),
        "completed_solver_count": sum(r["solver_status"] in ("SOLVER_SUCCEEDED", "SOLVER_FAILED") for r in records),
        "official_validation_pass_count": sum(r["official_validation_status"] == "PASS" for r in records),
        "official_validation_fail_count": sum(r["official_validation_status"] == "FAIL" for r in records),
        "solver_error_count": sum(r["solver_status"] == "SOLVER_FAILED" for r in records),
        "interrupted_count": sum(r["status"] == "INTERRUPTED" for r in records),
        "figure_success_count": sum(r["figure_status"] == "FIGURE_GENERATED" for r in records),
        "figure_failure_count": sum(r["figure_status"] == "FIGURE_FAILED" for r in records),
        "started_at": started_at,
        "finished_at": finished_at,
        "tier_duration_seconds": (datetime.fromisoformat(finished_at.replace("Z", "+00:00")) -
                                  datetime.fromisoformat(started_at.replace("Z", "+00:00"))).total_seconds(),
        "makespan": {
            "minimum": min(makespans) if makespans else None,
            "maximum": max(makespans) if makespans else None,
            "mean": mean(makespans) if makespans else None,
            "median": median(makespans) if makespans else None,
            "p90": percentile(makespans, 0.90),
            "p95": percentile(makespans, 0.95),
            "standard_deviation": pstdev(makespans) if makespans else None,
        },
        "runtime_seconds": {
            "minimum": min(runtimes) if runtimes else None,
            "maximum": max(runtimes) if runtimes else None,
            "mean": mean(runtimes) if runtimes else None,
            "median": median(runtimes) if runtimes else None,
            "p90": percentile(runtimes, 0.90),
            "p95": percentile(runtimes, 0.95),
            "aggregate": sum(runtimes),
        },
        "sampled_peak_rss_bytes": {
            "minimum": min(rss) if rss else None,
            "maximum": max(rss) if rss else None,
            "median": median(rss) if rss else None,
            "p90": percentile(rss, 0.90),
            "missing_measurement_count": sum(r["sampled_peak_process_tree_rss_bytes"] is None for r in records),
            "method": "periodic ps process-tree RSS sampling; not exact OS HWM",
        },
        "route_length": {
            "minimum": min(route_lengths) if route_lengths else None,
            "maximum": max(route_lengths) if route_lengths else None,
            "mean": mean(route_lengths) if route_lengths else None,
            "median": median(route_lengths) if route_lengths else None,
            "p90": percentile(route_lengths, 0.90),
        },
    }
    atomic_json(base / "summary.json", summary)
    atomic_text(base / "progress.json", json.dumps({
        "tier": tier,
        "total_instance_count": len(records),
        "configured_worker_count": workers,
        "actual_max_observed_concurrency": actual_max,
        "completed_count": len(records),
        "official_validation_pass_count": summary["official_validation_pass_count"],
        "official_validation_fail_count": summary["official_validation_fail_count"],
        "solver_error_count": summary["solver_error_count"],
        "interrupted_count": summary["interrupted_count"],
        "figure_success_count": summary["figure_success_count"],
        "figure_failure_count": summary["figure_failure_count"],
        "started_at": started_at,
        "finished_at": finished_at,
        "state": "COMPLETE",
    }, indent=2) + "\n")
    atomic_text(base / "SUMMARY.md", "\n".join([
        f"# {tier} Summary",
        "",
        f"- Instances: {summary['total_instance_count']}",
        f"- Workers: {summary['configured_worker_count']}",
        f"- Actual max concurrency: {summary['actual_max_observed_concurrency']}",
        f"- Official PASS: {summary['official_validation_pass_count']}",
        f"- Official FAIL: {summary['official_validation_fail_count']}",
        f"- PDFs/PNGs: {summary['figure_success_count']}",
        f"- Figure failures: {summary['figure_failure_count']}",
    ]) + "\n")
    return summary


def run_tier(run_dir: Path, tier: str, manifest: dict[str, Any],
             rows: list[dict[str, str]]) -> dict[str, Any]:
    base = run_dir / "tiers" / tier
    for path in (
        base / "solutions", base / "validation", base / "logs",
        base / "solver-reports", base / "figures/pdf",
        base / "figures/png", base / "figures/metadata",
    ):
        path.mkdir(parents=True, exist_ok=True)
    workers = TIER_WORKERS[tier]
    started_at = utc_now()
    records: list[dict[str, Any]] = []
    active = 0
    active_lock = threading.Lock()
    interrupted = False

    def wrapped(row: dict[str, str]) -> dict[str, Any]:
        nonlocal active
        with active_lock:
            active += 1
            progress_state["actual_max_observed_concurrency"] = max(
                progress_state["actual_max_observed_concurrency"], active)
        try:
            return execute_one(run_dir, tier, manifest, row, progress_state, active_lock)
        finally:
            with active_lock:
                active -= 1

    progress_state = {
        "tier": tier,
        "total_instance_count": len(rows),
        "configured_worker_count": workers,
        "actual_max_observed_concurrency": 0,
        "completed_count": 0,
        "state": "SOLVING",
        "started_at": started_at,
    }
    atomic_json(base / "progress.json", progress_state)
    try:
        ordered = sorted(rows, key=lambda r: (
            -int(r["estimated_raster_point_tests"]),
            -int(r["estimated_coverage_candidate_pairs"]),
            r["instance_uid"]))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix=f"{tier}-worker") as pool:
            futures = {pool.submit(wrapped, row): row for row in ordered}
            for future in as_completed(futures):
                rec = future.result()
                records.append(rec)
                progress_state["completed_count"] = len(records)
                atomic_json(base / "progress.json", progress_state)
                if rec["status"] == "INTERRUPTED":
                    interrupted = True
    except KeyboardInterrupt:
        interrupted = True

    records.sort(key=lambda r: r["instance_uid"])
    # Figure barrier: solve+validate every record, then create figures sequentially.
    pyutils_version = manifest["pyutils_version"]
    for rec in records:
        if rec["official_validation_status"] == "PASS":
            row = next(r for r in ordered if r["instance_uid"] == rec["instance_uid"])
            solution = next(iter((base / "solutions").glob(
                f"{sanitize_uid(rec['instance_uid'])}-*.solution.json")), None)
            if solution is not None:
                figure = generate_tier_figure(
                    run_dir, tier, row, solution, rec["solution_sha256"], pyutils_version)
                rec["pdf_path"] = figure.get("pdf_path")
                rec["png_path"] = figure.get("png_path")
                rec["figure_status"] = figure["figure_status"]
                rec["figure_error"] = figure.get("figure_error")
            else:
                rec["figure_status"] = "FIGURE_FAILED"
                rec["figure_error"] = "solution file missing despite official PASS"
        elif rec["status"] not in ("INTERRUPTED", "SOLVER_FAILED", "OFFICIAL_INVALID"):
            rec["figure_status"] = "FIGURE_FAILED"

    finished_at = utc_now()
    summary = write_tier_summary(
        run_dir, tier, records, workers,
        progress_state["actual_max_observed_concurrency"], started_at, finished_at)
    if interrupted:
        summary["phase_state"] = "INTERRUPTED"
    else:
        summary["phase_state"] = "COMPLETE"
    atomic_json(base / "summary.json", summary)
    return summary


def combined_reports(run_dir: Path, summaries: dict[str, Any]) -> None:
    all_records: list[dict[str, Any]] = []
    for tier in ("LIGHT", "MEDIUM", "HEAVY"):
        results = run_dir / "tiers" / tier / "results.tsv"
        if results.exists():
            all_records.extend(csv.DictReader(results.open(newline="", encoding="utf-8"), delimiter="\t"))
    fields = list(all_records[0].keys()) if all_records else [
        "instance_uid", "tier", "status", "official_validation_status", "figure_status"
    ]
    with (run_dir / "reports" / "all-results.tsv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_records)

    manifest = json.loads((run_dir / "manifest/instances.json").read_text())
    makespans: list[float] = []
    runtimes: list[float] = []
    rss: list[float] = []
    routes: list[float] = []
    valid_count = invalid_count = 0
    figure_success = figure_failure = 0
    for rec in all_records:
        if rec.get("official_validation_status") == "PASS":
            valid_count += 1
            if rec.get("makespan"):
                makespans.append(float(rec["makespan"]))
            lengths = rec.get("route_lengths")
            if lengths:
                try:
                    routes.extend(float(v) for v in json.loads(lengths))
                except Exception:
                    pass
        elif rec.get("official_validation_status") == "FAIL":
            invalid_count += 1
        if rec.get("solver_wall_seconds"):
            runtimes.append(float(rec["solver_wall_seconds"]))
        if rec.get("sampled_peak_process_tree_rss_bytes"):
            rss.append(float(rec["sampled_peak_process_tree_rss_bytes"]))
        if rec.get("figure_status") == "FIGURE_GENERATED":
            figure_success += 1
        elif rec.get("figure_status") == "FIGURE_FAILED":
            figure_failure += 1
    combined = {
        "run_id": run_dir.name,
        "run_directory": str(run_dir),
        "manifest_sha256": sha256(run_dir / "manifest/instances.json"),
        "discovered_instance_count": len(all_records),
        "tier_counts": {tier: len([
            r for r in all_records if r.get("tier") == tier
        ]) for tier in ("LIGHT", "MEDIUM", "HEAVY")},
        "actual_balanced_greedy_completions": sum(
            r.get("actual_producing_algorithm") == ALGORITHM for r in all_records),
        "official_validation_pass_count": valid_count,
        "official_validation_fail_count": invalid_count,
        "solver_failure_count": sum(r.get("solver_status") == "SOLVER_FAILED" for r in all_records),
        "interrupted_count": sum(r.get("status") == "INTERRUPTED" for r in all_records),
        "figure_success_count": figure_success,
        "figure_failure_count": figure_failure,
        "tier_summaries": summaries,
        "makespan": {
            "minimum": min(makespans) if makespans else None,
            "maximum": max(makespans) if makespans else None,
            "mean": mean(makespans) if makespans else None,
            "median": median(makespans) if makespans else None,
            "p90": percentile(makespans, 0.90),
            "p95": percentile(makespans, 0.95),
            "standard_deviation": pstdev(makespans) if makespans else None,
        },
        "runtime_seconds": {
            "minimum": min(runtimes) if runtimes else None,
            "maximum": max(runtimes) if runtimes else None,
            "mean": mean(runtimes) if runtimes else None,
            "median": median(runtimes) if runtimes else None,
            "p90": percentile(runtimes, 0.90),
            "p95": percentile(runtimes, 0.95),
            "aggregate": sum(runtimes),
        },
        "sampled_peak_rss_bytes": {
            "minimum": min(rss) if rss else None,
            "maximum": max(rss) if rss else None,
            "median": median(rss) if rss else None,
            "p90": percentile(rss, 0.90),
            "missing_measurement_count": sum(
                not r.get("sampled_peak_process_tree_rss_bytes") for r in all_records),
            "method": "periodic ps process-tree sampling; sampled peak, not exact HWM",
        },
        "route_length": {
            "minimum": min(routes) if routes else None,
            "maximum": max(routes) if routes else None,
            "mean": mean(routes) if routes else None,
            "median": median(routes) if routes else None,
            "p90": percentile(routes, 0.90),
        },
        "source_commit": manifest["source_commit"],
        "solver_executable_sha256": manifest["solver_executable_sha256"],
        "pyutils_version": manifest["pyutils_version"],
    }
    reports = run_dir / "reports"
    reports.mkdir(exist_ok=True)
    atomic_json(reports / "combined-summary.json", combined)
    atomic_text(reports / "combined-summary.md",
                "# Combined Campaign Summary\n\n" +
                "\n".join(f"- {key}: {value}" for key, value in combined.items()) + "\n")

    fig_summary = {
        "pdf_count": sum(
            (run_dir / "tiers" / tier / "figures/pdf").exists()
            and len(list((run_dir / "tiers" / tier / "figures/pdf").glob("*.pdf")))
            for tier in ("LIGHT", "MEDIUM", "HEAVY")),
        "png_count": sum(
            (run_dir / "tiers" / tier / "figures/png").exists()
            and len(list((run_dir / "tiers" / tier / "figures/png").glob("*.png")))
            for tier in ("LIGHT", "MEDIUM", "HEAVY")),
        "figure_failure_count": figure_failure,
    }
    atomic_json(reports / "figure-generation-summary.json", fig_summary)
    atomic_text(reports / "figure-generation-summary.md",
                "# Figure Generation Summary\n\n"
                f"- PDFs: {fig_summary['pdf_count']}\n"
                f"- PNGs: {fig_summary['png_count']}\n"
                f"- Failures: {fig_summary['figure_failure_count']}\n")

    index = ["# Tiered Official Figure Index", ""]
    for tier in ("LIGHT", "MEDIUM", "HEAVY"):
        index += [f"## {tier}", ""]
        pdf_dir = run_dir / "tiers" / tier / "figures/pdf"
        for pdf in sorted(pdf_dir.glob("*.pdf")):
            stem = pdf.stem
            png = run_dir / "tiers" / tier / "figures/png" / f"{stem}.png"
            index.append(f"- [{stem}] (PDF: `{pdf}`; PNG: `{png}`)")
    atomic_text(run_dir / "figures" if False else run_dir / "reports" / "figure-index.md",
                "\n".join(index) + "\n")


def final_report(run_dir: Path, summaries: dict[str, Any]) -> None:
    combined = json.loads((run_dir / "reports/combined-summary.json").read_text())
    manifest = json.loads((run_dir / "manifest/instances.json").read_text())
    complete = all(
        s.get("phase_state") == "COMPLETE" and s["total_instance_count"] == s["official_validation_pass_count"] + s["official_validation_fail_count"] + s["interrupted_count"] + s["solver_error_count"]
        for s in summaries.values()
    )
    lines = [
        "# Final Report",
        "",
        f"Campaign state: {'COMPLETE' if complete else 'INCOMPLETE'}",
        f"Repository HEAD: `{manifest['source_commit']}`",
        f"Classification: `{manifest['classification_method']} / {manifest['classification_version']}`",
        f"Total official instances: {combined['discovered_instance_count']}",
        f"Tier counts: {combined['tier_counts']}",
        f"Configured concurrency: LIGHT=4, MEDIUM=2, HEAVY=1",
        f"Actual max concurrency: { {tier: summaries[tier]['actual_max_observed_concurrency'] for tier in ('LIGHT','MEDIUM','HEAVY')} }",
        f"Official PASS/FAIL: {combined['official_validation_pass_count']} / {combined['official_validation_fail_count']}",
        f"Solver failures: {combined['solver_failure_count']}",
        f"Interrupted: {combined['interrupted_count']}",
        f"PDF/PNG generated: {combined['figure_success_count']} figure pairs",
        f"Figure failures: {combined['figure_failure_count']}",
        f"Makespan global: {combined['makespan']}",
        f"Runtime global: {combined['runtime_seconds']}",
        f"RSS sampled: {combined['sampled_peak_rss_bytes']}",
        f"Manifest SHA-256: `{sha256(run_dir / 'manifest/instances.json')}`",
        f"Solver executable SHA-256: `{manifest['solver_executable_sha256']}`",
        f"pyutils27: `{manifest['pyutils_version']}`",
        "",
        "All phases ran with explicit tier barriers. No per-project time or memory limit was used.",
        "The official verifier establishes feasibility only; no optimality or approximation guarantee is claimed.",
        "",
        "Exact paths:",
        f"- Run directory: `{run_dir}`",
        f"- Per-instance table: `{run_dir / 'reports/all-results.tsv'}`",
        f"- Combined summary: `{run_dir / 'reports/combined-summary.json'}`",
        f"- Figure index: `{run_dir / 'reports/figure-index.md'}`",
    ]
    atomic_text(run_dir / "FINAL-REPORT.md", "\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the full LIGHT→MEDIUM→HEAVY balanced-greedy campaign")
    parser.add_argument("--run-id")
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()

    if args.resume:
        run_dir = args.resume.resolve()
        if not run_dir.is_dir():
            parser.error(f"resume directory does not exist: {run_dir}")
        manifest_path = run_dir / "manifest/instances.json"
        if not manifest_path.is_file():
            parser.error("resume run has no immutable global manifest")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if sha256(SOLVER) != manifest["solver_executable_sha256"]:
            parser.error("resume refused: solver executable SHA-256 changed")
        if git("rev-parse", "HEAD") != manifest["source_commit"]:
            parser.error("resume refused: source commit changed")
        frozen_rows = manifest["instances"]
        tiers = {name: [] for name in ("LIGHT", "MEDIUM", "HEAVY")}
        for row in frozen_rows:
            tiers[row["tier"]].append(row)
    else:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        run_id = args.run_id or f"balanced-greedy-tiered-{stamp}"
        run_dir = RESULTS_ROOT / run_id
        if run_dir.exists():
            parser.error(f"refusing to overwrite existing experiment directory: {run_dir}")
        RESULTS_ROOT.mkdir(parents=True, exist_ok=True)
        manifest, tiers = create_run(run_dir)

    summaries: dict[str, Any] = {}
    interrupted = False
    for tier in ("LIGHT", "MEDIUM", "HEAVY"):
        summary_path = run_dir / "tiers" / tier / "summary.json"
        if args.resume and summary_path.is_file():
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            if summary.get("phase_state") == "COMPLETE":
                summaries[tier] = summary
                continue
        print(f"{utc_now()} PHASE_START {tier} workers={TIER_WORKERS[tier]}",
              flush=True)
        summary = run_tier(run_dir, tier, manifest if not args.resume else json.loads(
            (run_dir / "manifest/instances.json").read_text()), tiers[tier])
        summaries[tier] = summary
        if summary.get("phase_state") == "INTERRUPTED":
            interrupted = True
            break
        print(f"{utc_now()} PHASE_FINISH {tier}", flush=True)

    combined_reports(run_dir, summaries)
    final_report(run_dir, summaries)
    atomic_json(run_dir / "progress.json", {
        "run_id": run_dir.name,
        "manifest_sha256": sha256(run_dir / "manifest/instances.json"),
        "phase_order": ["LIGHT", "MEDIUM", "HEAVY"],
        "phase_summaries": summaries,
        "state": "INTERRUPTED" if interrupted else "COMPLETE",
        "timestamp": utc_now(),
    })
    return 130 if interrupted else 0


if __name__ == "__main__":
    raise SystemExit(main())
