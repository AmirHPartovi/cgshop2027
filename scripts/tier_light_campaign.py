#!/usr/bin/env python3
"""Tier LIGHT campaign planner, bounded Pilot runner, and resumable result pipeline."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from benchmark import (  # noqa: E402
    process_tree_snapshot,
    run_bounded_process_with_metrics,
)
from solution_metrics import makespan as recompute_makespan  # noqa: E402
from runtime_config import load_runtime_config  # noqa: E402


DETERMINISTIC_ALGORITHMS = (
    "strip",
    "partition",
    "anchor-cover",
    "balanced-greedy",
    "boustrophedon",
    "stc",
    "tsp-cov",
    "frederickson",
    "mstc",
    "region-partition",
    "ilp",
    "connected-growth",
)
RANDOMIZED_ALGORITHMS = ("local", "lns", "hybrid")
SEEDS = (2027, 2028, 2029, 2030, 2031)

PILOT_ALGORITHMS = (
    "strip",
    "partition",
    "anchor-cover",
    "balanced-greedy",
    "boustrophedon",
    "stc",
    "tsp-cov",
    "frederickson",
    "mstc",
    "region-partition",
    "ilp",
    "connected-growth",
    "local",
    "lns",
    "hybrid",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".tmp-{os.getpid()}")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".tmp-{os.getpid()}")
    temporary.write_text(value, encoding="utf-8")
    os.replace(temporary, path)


def stable_task_id(fields: dict[str, object]) -> str:
    canonical = json.dumps(fields, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()[:32]


def source_fingerprint() -> str:
    digest = hashlib.sha256()
    paths: list[Path] = []
    for directory in (ROOT / "src", ROOT / "scripts", ROOT / "config"):
        suffixes = {".cpp", ".h"} if directory.name == "src" else (
            {".py", ".json"} if directory.name == "scripts" else {".json"}
        )
        for path in directory.rglob("*"):
            if path.is_file() and path.suffix in suffixes:
                paths.append(path)
    paths.append(ROOT / "CMakeLists.txt")
    for path in sorted(set(paths)):
        digest.update(path.relative_to(ROOT).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source, delimiter="\t"))


def verify_light_manifest(path: Path) -> list[dict[str, str]]:
    rows = read_tsv(path)
    if len(rows) != 83:
        raise RuntimeError(f"LIGHT manifest has {len(rows)} rows, expected 83")
    required = {
        "instance_uid",
        "relative_source_path",
        "sha256",
        "tier",
        "classification_method",
        "classification_version",
    }
    if not rows or not required.issubset(rows[0]):
        raise RuntimeError("LIGHT manifest is missing required columns")
    uids: set[str] = set()
    relpaths: set[str] = set()
    dataset_root = (ROOT / "data/instances").resolve()
    for row in rows:
        uid = row["instance_uid"].strip()
        rel = row["relative_source_path"].strip()
        if not uid or uid in uids:
            raise RuntimeError(f"duplicate or empty UID: {uid}")
        if rel in relpaths:
            raise RuntimeError(f"duplicate source path: {rel}")
        uids.add(uid)
        relpaths.add(rel)
        if row["tier"] != "LIGHT":
            raise RuntimeError(f"non-LIGHT row: {uid}")
        if row["classification_method"] != "relative_workload":
            raise RuntimeError(f"unexpected classification method: {row['classification_method']}")
        if row["classification_version"] != "cgshop-contest-relative-workload-v1":
            raise RuntimeError(
                f"unexpected classification version: {row['classification_version']}"
            )
        source = (ROOT / rel).resolve()
        try:
            source.relative_to(dataset_root)
        except ValueError as error:
            raise RuntimeError(f"source path outside data/instances: {rel}") from error
        if not source.is_file():
            raise RuntimeError(f"missing source input: {rel}")
        if sha256_file(source) != row["sha256"].strip().lower():
            raise RuntimeError(f"SHA-256 mismatch: {rel}")
        with source.open(encoding="utf-8") as handle:
            instance = json.load(handle)
        if instance.get("instance_uid") != uid:
            raise RuntimeError(f"JSON UID mismatch: {rel}")
    return rows


def pilot_rows(manifest_rows: Iterable[dict[str, str]], count: int = 4) -> list[dict[str, str]]:
    rows = list(manifest_rows)
    for row in rows:
        for key in (
            "number_of_cutters",
            "estimated_raster_point_tests",
            "estimated_coverage_candidate_pairs",
            "estimated_anchor_count",
            "boundary_vertices",
            "file_bytes",
        ):
            row[key] = str(row[key])
    if count != 4:
        raise RuntimeError("the Pilot contract requires exactly four instances")
    key = lambda r: (
        int(r["estimated_raster_point_tests"]),
        int(r["estimated_coverage_candidate_pairs"]),
        int(r["estimated_anchor_count"]),
        int(r["boundary_vertices"]),
        int(r["file_bytes"]),
        r["instance_uid"],
    )
    one = [r for r in rows if int(r["number_of_cutters"]) == 1]
    two = [r for r in rows if int(r["number_of_cutters"]) == 2]
    three = [r for r in rows if int(r["number_of_cutters"]) == 3]
    if len(three) != 1:
        raise RuntimeError(f"LIGHT manifest has {len(three)} three-cutter instances, expected 1")
    a = min(one, key=key)
    b = sorted(two, key=key)[len(two) // 2]
    c = three[0]
    d = max(rows, key=key)
    selected = [("A", a), ("B", b), ("C", c), ("D", d)]
    seen: set[str] = set()
    result = []
    for slot, row in selected:
        if row["instance_uid"] in seen:
            row = max((r for r in rows if r["instance_uid"] not in seen), key=key)
        seen.add(row["instance_uid"])
        result.append({**row, "pilot_slot": slot})
    return result


def config_fingerprint(config: dict[str, object]) -> str:
    canonical = json.dumps(config, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def full_task_manifest(rows: list[dict[str, str]], config: dict[str, object]) -> list[dict[str, object]]:
    fingerprint = config_fingerprint(config)
    tasks: list[dict[str, object]] = []
    for row in rows:
        for algorithm in DETERMINISTIC_ALGORITHMS:
            fields = {
                "instance_uid": row["instance_uid"],
                "relative_source_path": row["relative_source_path"],
                "requested_algorithm": algorithm,
                "solver_mode": "heuristic",
                "repetition": 1,
                "seed": int(config["random_seed"]),
                "effective_config_fingerprint": fingerprint,
            }
            tasks.append({
                "task_id": stable_task_id(fields),
                "instance_uid": row["instance_uid"],
                "relative_source_path": row["relative_source_path"],
                "input_sha256": row["sha256"],
                "tier": row["tier"],
                "classification_method": row["classification_method"],
                "classification_version": row["classification_version"],
                "requested_algorithm": algorithm,
                "algorithm_id": algorithm,
                "solver_mode": "heuristic",
                "repetition": 1,
                "seed": int(config["random_seed"]),
                "effective_config_fingerprint": fingerprint,
            })
        for algorithm in RANDOMIZED_ALGORITHMS:
            for repetition, seed in enumerate(SEEDS):
                fields = {
                    "instance_uid": row["instance_uid"],
                    "relative_source_path": row["relative_source_path"],
                    "requested_algorithm": algorithm,
                    "solver_mode": "heuristic",
                    "repetition": repetition + 1,
                    "seed": seed,
                    "effective_config_fingerprint": fingerprint,
                }
                tasks.append({
                    "task_id": stable_task_id(fields),
                    "instance_uid": row["instance_uid"],
                    "relative_source_path": row["relative_source_path"],
                    "input_sha256": row["sha256"],
                    "tier": row["tier"],
                    "classification_method": row["classification_method"],
                    "classification_version": row["classification_version"],
                    "requested_algorithm": algorithm,
                    "algorithm_id": algorithm,
                    "solver_mode": "heuristic",
                    "repetition": repetition + 1,
                    "seed": seed,
                    "effective_config_fingerprint": fingerprint,
                })
        fields = {
            "instance_uid": row["instance_uid"],
            "relative_source_path": row["relative_source_path"],
            "requested_algorithm": "decompose",
            "solver_mode": "decompose",
            "repetition": 1,
            "seed": int(config["random_seed"]),
            "effective_config_fingerprint": fingerprint,
        }
        tasks.append({
            "task_id": stable_task_id(fields),
            "instance_uid": row["instance_uid"],
            "relative_source_path": row["relative_source_path"],
            "input_sha256": row["sha256"],
            "tier": row["tier"],
            "classification_method": row["classification_method"],
            "classification_version": row["classification_version"],
            "requested_algorithm": "decompose",
            "algorithm_id": "decompose",
            "solver_mode": "decompose",
            "repetition": 1,
            "seed": int(config["random_seed"]),
            "effective_config_fingerprint": fingerprint,
        })
    return tasks


def pilot_task_manifest(
    pilot_rows: list[dict[str, str]], config: dict[str, object]
) -> list[dict[str, object]]:
    fingerprint = config_fingerprint(config)
    tasks: list[dict[str, object]] = []
    for row in pilot_rows:
        for algorithm in PILOT_ALGORITHMS:
            fields = {
                "instance_uid": row["instance_uid"],
                "relative_source_path": row["relative_source_path"],
                "requested_algorithm": algorithm,
                "solver_mode": "heuristic",
                "repetition": 1,
                "seed": int(config["random_seed"]),
                "effective_config_fingerprint": fingerprint,
            }
            tasks.append({
                "task_id": stable_task_id(fields),
                "pilot_slot": row["pilot_slot"],
                "instance_uid": row["instance_uid"],
                "relative_source_path": row["relative_source_path"],
                "input_sha256": row["sha256"],
                "tier": "LIGHT",
                "classification_method": row["classification_method"],
                "classification_version": row["classification_version"],
                "requested_algorithm": algorithm,
                "algorithm_id": algorithm,
                "solver_mode": "heuristic",
                "repetition": 1,
                "seed": int(config["random_seed"]),
                "effective_config_fingerprint": fingerprint,
            })
        fields = {
            "instance_uid": row["instance_uid"],
            "relative_source_path": row["relative_source_path"],
            "requested_algorithm": "decompose",
            "solver_mode": "decompose",
            "repetition": 1,
            "seed": int(config["random_seed"]),
            "effective_config_fingerprint": fingerprint,
        }
        tasks.append({
            "task_id": stable_task_id(fields),
            "pilot_slot": row["pilot_slot"],
            "instance_uid": row["instance_uid"],
            "relative_source_path": row["relative_source_path"],
            "input_sha256": row["sha256"],
            "tier": "LIGHT",
            "classification_method": row["classification_method"],
            "classification_version": row["classification_version"],
            "requested_algorithm": "decompose",
            "algorithm_id": "decompose",
            "solver_mode": "decompose",
            "repetition": 1,
            "seed": int(config["random_seed"]),
            "effective_config_fingerprint": fingerprint,
        })
    return tasks


def write_task_tsv(path: Path, tasks: list[dict[str, object]]) -> None:
    if not tasks:
        return
    fields = list(tasks[0].keys())
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(tasks)


def validate_task_counts(tasks: list[dict[str, object]]) -> dict[str, int]:
    deterministic = sum(
        task["solver_mode"] == "heuristic"
        and task["requested_algorithm"] in DETERMINISTIC_ALGORITHMS
        for task in tasks
    )
    randomized = sum(
        task["solver_mode"] == "heuristic"
        and task["requested_algorithm"] in RANDOMIZED_ALGORITHMS
        for task in tasks
    )
    decompose = sum(task["solver_mode"] == "decompose" for task in tasks)
    if len({task["task_id"] for task in tasks}) != len(tasks):
        raise RuntimeError("task IDs collide")
    return {
        "total": len(tasks),
        "deterministic": deterministic,
        "randomized": randomized,
        "decompose": decompose,
    }


def peak_sample_info(path: Path) -> dict[str, object] | None:
    if not path.exists():
        return None
    rows = []
    with path.open(encoding="utf-8") as source:
        for line in source:
            if line.strip():
                rows.append(json.loads(line))
    if not rows:
        return None
    peak = max(rows, key=lambda row: row["aggregate_rss_kib"])
    owners = sorted(
        peak.get("processes", []),
        key=lambda process: process["rss_kib"],
        reverse=True,
    )
    return {
        "timestamp_unix": peak["timestamp_unix"],
        "elapsed_seconds": peak["elapsed_seconds"],
        "aggregate_rss_kib": peak["aggregate_rss_kib"],
        "process_count": peak["process_count"],
        "owner_processes": owners[:10],
    }


def memory_pressure_snapshot(label: str) -> dict[str, object]:
    snapshot: dict[str, object] = {"timestamp_utc": utc_now(), "label": label}
    for name, command in (
        ("memory_pressure", ["memory_pressure"]),
        ("vm_stat", ["vm_stat"]),
        ("sysctl_memsize", ["sysctl", "-n", "hw.memsize"]),
    ):
        process = subprocess.run(command, text=True, capture_output=True)
        snapshot[name] = process.stdout.strip() if process.returncode == 0 else process.stderr.strip()
        snapshot[name + "_exit_code"] = process.returncode
    return snapshot


def text_command(command: list[str]) -> str:
    return " ".join(json.dumps(value) if " " in value else value for value in command)


def verify_validator() -> dict[str, object]:
    python = ROOT / ".venv/bin/python"
    code = subprocess.run(
        [str(python), "-B", "-c",
         "import importlib.metadata as m,sys; print(sys.executable); print(m.version('cgshop2027_pyutils'))"],
        text=True,
        capture_output=True,
    )
    if code.returncode != 0:
        raise RuntimeError("official validator environment is unavailable")
    lines = code.stdout.strip().splitlines()
    return {
        "python_executable": lines[0] if lines else str(python),
        "python_version": sys.version,
        "distribution": "cgshop2027_pyutils",
        "distribution_version": lines[1] if len(lines) > 1 else None,
    }


def run_pilot(
    campaign_dir: Path,
    solver: Path,
    task_manifest: list[dict[str, object]],
    config: dict[str, object],
    source_fingerprint_value: str,
    validator: dict[str, object],
) -> list[dict[str, object]]:
    raw = campaign_dir / "raw"
    solution_dir = raw / "solutions"
    log_dir = raw / "logs"
    task_result_dir = raw / "task-results"
    validation_dir = campaign_dir / "validation"
    for directory in (solution_dir, log_dir, task_result_dir, validation_dir):
        directory.mkdir(parents=True, exist_ok=True)

    executable_fingerprint = sha256_file(solver)
    kont = Path("/Applications/kont72/bin/kont_cmd")
    ilp_available = kont.is_file() and os.access(kont, os.X_OK)
    memory_events = [memory_pressure_snapshot("pilot_baseline")]
    records: list[dict[str, object]] = []

    preflight_dir = campaign_dir / "baseline"
    preflight_dir.mkdir(parents=True, exist_ok=True)
    seen_instances: set[str] = set()
    for task in task_manifest:
        uid = str(task["instance_uid"])
        if uid in seen_instances:
            continue
        seen_instances.add(uid)
        instance = ROOT / str(task["relative_source_path"])
        if sha256_file(instance) != str(task["input_sha256"]).lower():
            raise RuntimeError(f"Pilot preflight SHA-256 mismatch: {uid}")
        command = [str(solver), "--validate-instance", "-i", str(instance)]
        code, stdout, stderr, limit_error, metrics = run_bounded_process_with_metrics(
            command,
            float(config["solver_wall_clock_limit"]),
            int(config["memory_limit_mib"]),
            campaign_dir / "raw" / "logs" / f"{uid}.native-validation.rss.jsonl",
        )
        (preflight_dir / f"{uid}.native-validation.stdout.txt").write_text(
            stdout, encoding="utf-8"
        )
        (preflight_dir / f"{uid}.native-validation.stderr.txt").write_text(
            stderr, encoding="utf-8"
        )
        atomic_json(
            preflight_dir / f"{uid}.native-validation.json",
            {
                "instance_uid": uid,
                "input_sha256": str(task["input_sha256"]),
                "command": text_command(command),
                "exit_code": code,
                "limit_error": limit_error,
                **metrics,
            },
        )
        if code != 0 or limit_error:
            raise RuntimeError(f"Pilot native instance validation failed: {uid}")

    for task in task_manifest:
        if task["requested_algorithm"] == "ilp" and not ilp_available:
            record = {
                **task,
                "run_id": campaign_dir.name,
                "status": "BLOCKED_PREREQUISITE",
                "trial_status": "blocked_prerequisite",
                "eligibility_status": "blocked",
                "eligibility_reason": "IP-KONT executable is missing or not executable",
                "algorithm_implementation": "ip_kont_surrogate",
                "actual_producing_algorithm": None,
                "candidate_source": None,
                "target_algorithm_executed": False,
                "fallback_used": None,
                "fallback_reason": "IP-KONT prerequisite unavailable",
                "official_validation_outcome": "NOT_RUN",
                "official_validated": False,
                "solver_timeout_status": "not_started",
                "validation_timeout_status": "not_started",
                "source_version_fingerprint": source_fingerprint_value,
                "executable_fingerprint_sha256": executable_fingerprint,
                "validator_version": validator,
            }
            path = task_result_dir / f"{task['task_id']}.json"
            atomic_json(path, record)
            records.append(record)
            continue

        solution = solution_dir / f"{task['task_id']}.solution.json"
        solver_sample = log_dir / f"{task['task_id']}.solver.rss.jsonl"
        stdout_path = log_dir / f"{task['task_id']}.stdout.txt"
        stderr_path = log_dir / f"{task['task_id']}.stderr.txt"
        before = memory_pressure_snapshot(f"{task['instance_uid']}:{task['requested_algorithm']}:before")
        memory_events.append(before)

        command = [
            str(solver),
            "-i",
            str(ROOT / task["relative_source_path"]),
            "-o",
            str(solution),
            "--mode",
            task["solver_mode"],
        ]
        if task["solver_mode"] == "heuristic":
            command.extend(["--algorithm", task["requested_algorithm"]])
        command.extend([
            "--instance-timeout", str(config["solver_wall_clock_limit"]),
            "--algorithm-timeout", str(config["solver_wall_clock_limit"]),
            "--kont-timeout", str(config["solver_wall_clock_limit"]),
            "--memory-limit-mib", str(config["memory_limit_mib"]),
            "--threads-per-solver", "1",
            "--benchmark-jobs", "1",
            "--seed", str(task["seed"]),
            "--lns-iterations", str(config["lns_iterations"]),
            "--lns-max-anchors", str(config["lns_max_anchors"]),
            "--lns-max-move-anchors", str(config["lns_max_move_anchors"]),
            "--tsp-max-anchors", str(config["tsp_max_anchors"]),
            "--two-opt-passes", str(config["two_opt_passes"]),
            "--exact-policy", "ip_kont_surrogate",
            "--exact-max-candidates", "0",
            "--portfolio", "frederickson,mstc",
            "--tier", "all",
            "--repetitions", "1",
            "--output-dir", str(raw),
            "--log-level", "info",
            "--no-overwrite",
            "--no-official",
        ])

        start_wall = time.monotonic()
        code, stdout, stderr, limit_error, solver_metrics = run_bounded_process_with_metrics(
            command,
            float(config["solver_wall_clock_limit"]),
            int(config["memory_limit_mib"]),
            solver_sample,
        )
        end_wall = time.monotonic()
        stdout_path.write_text(stdout, encoding="utf-8")
        stderr_path.write_text(stderr, encoding="utf-8")
        after = memory_pressure_snapshot(f"{task['instance_uid']}:{task['requested_algorithm']}:after")
        memory_events.append(after)

        solution_meta: dict[str, str] = {}
        solution_object: dict[str, object] | None = None
        solver_report: dict[str, object] = {}
        result_sidecar = Path(str(solution) + ".result.json")
        config_sidecar = Path(str(solution) + ".config.json")
        if solution.exists():
            try:
                solution_object = json.loads(solution.read_text(encoding="utf-8"))
                solution_meta = solution_object.get("meta", {}) if isinstance(solution_object, dict) else {}
            except json.JSONDecodeError:
                solution_object = None
        if result_sidecar.exists():
            try:
                solver_report = json.loads(result_sidecar.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                solver_report = {}

        official_outcome = "NOT_RUN"
        official_validated = False
        validation_code: int | None = None
        validation_stdout = ""
        validation_stderr = ""
        validation_metrics: dict[str, object] | None = None
        validation_limit: str | None = None
        if solution_object is not None:
            validator_sample = log_dir / f"{task['task_id']}.validator.rss.jsonl"
            validator_command = [
                str(ROOT / ".venv/bin/python"),
                "-B",
                str(ROOT / "scripts/validate.py"),
                str(ROOT / task["relative_source_path"]),
                str(solution),
            ]
            (log_dir / f"{task['task_id']}.validator.command.json").write_text(
                json.dumps({"argv": validator_command, "text": text_command(validator_command)}, indent=2) + "\n",
                encoding="utf-8",
            )
            validation_code, validation_stdout, validation_stderr, validation_limit, validation_metrics = (
                run_bounded_process_with_metrics(
                    validator_command,
                    float(config["validation_wall_clock_limit"]),
                    int(config["memory_limit_mib"]),
                    validator_sample,
                )
            )
            (validation_dir / f"{task['task_id']}.stdout.txt").write_text(
                validation_stdout, encoding="utf-8"
            )
            (validation_dir / f"{task['task_id']}.stderr.txt").write_text(
                validation_stderr, encoding="utf-8"
            )
            if validation_limit:
                official_outcome = "TIMEOUT"
            elif validation_code == 0:
                official_outcome = "PASS"
                official_validated = True
            else:
                official_outcome = "INVALID"

        makespan_value: int | None = None
        if solution_object is not None:
            try:
                makespan_value = recompute_makespan(solution_object)
            except (KeyError, TypeError, ValueError):
                makespan_value = None

        solver_peak = solver_metrics.get("peak_process_tree_rss_bytes")
        peak_info = peak_sample_info(solver_sample)
        fallback_used = (
            "fallback_used" in solution_meta
            or "fallback_algorithm" in solution_meta
            or solution_meta.get("candidate_source", "").endswith("fallback")
        )
        algorithm_implementation = solution_meta.get(
            "algorithm_implementation",
            solver_report.get("algorithm_implementation"),
        )
        candidate_source = solution_meta.get(
            "candidate_source",
            solver_report.get("candidate_source"),
        )
        fallback_reason = solution_meta.get(
            "fallback_reason",
            solution_meta.get("decomposition_fallback_reason"),
        )
        actual_producer = algorithm_implementation

        if limit_error:
            if "RSS exceeded" in limit_error or "process-tree RSS" in limit_error:
                status = "MEMORY_LIMIT"
                trial_status = "memory_limit"
            else:
                status = ("TIMEOUT_WITH_VALID_INCUMBENT"
                          if official_validated else "TIMEOUT_NO_SOLUTION")
                trial_status = "timeout"
        elif code != 0:
            status = "INVALID_SOLUTION" if solution_object is not None else "ERROR"
            trial_status = "failed"
        elif solution_object is None:
            status = "ERROR"
            trial_status = "no_solution"
        elif official_validated:
            status = "VALID_FEASIBLE"
            trial_status = "completed_feasible_not_proven"
        elif official_outcome == "INVALID":
            status = "INVALID_SOLUTION"
            trial_status = "official_validation_failed"
        elif official_outcome == "TIMEOUT":
            status = "TIMEOUT_WITH_VALID_INCUMBENT" if solution_object is not None else "TIMEOUT_NO_SOLUTION"
            trial_status = "validation_timeout"
        else:
            status = "INVALID_SOLUTION"
            trial_status = "unresolved_validation"

        record = {
            **task,
            "run_id": campaign_dir.name,
            "status": status,
            "trial_status": trial_status,
            "algorithm_implementation": algorithm_implementation,
            "actual_producing_algorithm": actual_producer,
            "candidate_source": candidate_source,
            "target_algorithm_executed": (
                algorithm_implementation == task["requested_algorithm"]
                and not fallback_used
            ),
            "fallback_used": bool(fallback_used),
            "fallback_reason": fallback_reason,
            "eligibility_status": "executed",
            "eligibility_reason": None,
            "iterations_attempted": solution_meta.get("lns_iterations_attempted"),
            "iterations_completed": solution_meta.get("lns_iterations_completed"),
            "candidate_count": solution_meta.get("candidate_count"),
            "accepted_moves": solution_meta.get("lns_moves_accepted"),
            "rejected_moves": solution_meta.get("lns_moves_rejected"),
            "search_termination_reason": solution_meta.get("lns_termination_reason"),
            "makespan": makespan_value,
            "feasible": official_validated,
            "solution_validity_status": "VALID" if official_validated else (
                "INVALID" if official_outcome == "INVALID" else "UNKNOWN"
            ),
            "official_validation_outcome": official_outcome,
            "official_validated": official_validated,
            "official_validation_wall_seconds": (
                validation_metrics.get("wall_seconds") if validation_metrics else None
            ),
            "validation_timeout_status": (
                "timeout" if validation_limit else ("completed" if validation_metrics else "not_started")
            ),
            "solver_wall_seconds": solver_metrics.get("wall_seconds"),
            "solver_timeout_seconds": config["solver_wall_clock_limit"],
            "solver_timeout_status": (
                "timeout" if limit_error and "wall-clock" in limit_error else "completed"
            ),
            "end_to_end_wall_seconds": end_wall - start_wall,
            "sampled_peak_process_tree_rss_bytes": solver_peak,
            "process_tree_rss_sample_count": solver_metrics.get(
                "process_tree_rss_sample_count"
            ),
            "child_process_tree_cpu_seconds": solver_metrics.get(
                "child_process_tree_cpu_seconds"
            ),
            "process_tree_cpu_sample_count": solver_metrics.get(
                "process_tree_cpu_sample_count"
            ),
            "process_count": peak_info["process_count"] if peak_info else None,
            "memory_enforcement_mode": "2048 MiB sampled aggregate process-tree RSS watchdog",
            "cpu_measurement_method": solver_metrics.get("cpu_measurement"),
            "certified_optimum": None,
            "validated_lower_bound": None,
            "optimality_proved": False,
            "optimality_gap": None,
            "source_version_fingerprint": source_fingerprint_value,
            "executable_fingerprint_sha256": executable_fingerprint,
            "validator_version": validator,
            "solution_path": str(solution) if solution.exists() else None,
            "log_path": str(log_dir),
            "result_path": str(result_sidecar) if result_sidecar.exists() else None,
            "exit_code": code,
            "limit_error": limit_error,
            "stdout_path": str(stdout_path),
            "stderr_path": str(stderr_path),
            "solver_sample_path": str(solver_sample),
            "validator_sample_path": str(
                log_dir / f"{task['task_id']}.validator.rss.jsonl"
            ),
        }
        atomic_json(task_result_dir / f"{task['task_id']}.json", record)
        records.append(record)

    atomic_json(campaign_dir / "memory-pressure-snapshots.json", memory_events)
    analysis_records(campaign_dir, records)
    return records


def analysis_records(campaign_dir: Path, records: list[dict[str, object]]) -> None:
    analysis_dir = campaign_dir / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    valid = [record for record in records if record["official_validated"]]
    bks: dict[str, int] = {}
    for record in valid:
        uid = str(record["instance_uid"])
        makespan_value = record["makespan"]
        if isinstance(makespan_value, int):
            bks[uid] = min(bks.get(uid, makespan_value), makespan_value)

    with (analysis_dir / "bks-by-instance.tsv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["instance_uid", "bks", "bks_producers"],
            delimiter="\t",
            lineterminator="\n",
        )
        writer.writeheader()
        for uid in sorted(bks):
            producers = sorted({
                str(record["algorithm_implementation"])
                for record in valid
                if record["instance_uid"] == uid and record["makespan"] == bks[uid]
            })
            writer.writerow({"instance_uid": uid, "bks": bks[uid], "bks_producers": ",".join(producers)})

    algorithm_groups: dict[str, list[dict[str, object]]] = defaultdict(list)
    for record in records:
        algorithm_groups[str(record["requested_algorithm"])].append(record)
    rows = []
    for algorithm in sorted(algorithm_groups):
        group = algorithm_groups[algorithm]
        valid_group = [r for r in group if r["official_validated"]]
        gaps = []
        for record in valid_group:
            best = bks.get(str(record["instance_uid"]))
            if best and isinstance(record["makespan"], int):
                gaps.append(100.0 * (record["makespan"] - best) / best)
        rows.append({
            "algorithm": algorithm,
            "task_count": len(group),
            "valid_count": len(valid_group),
            "coverage_rate": len(valid_group) / len(group) if group else None,
            "mean_bks_gap_percent": (sum(gaps) / len(gaps) if gaps else None),
            "timeout_count": sum(str(r.get("status", "")).startswith("TIMEOUT") for r in group),
            "invalid_count": sum(r.get("status") == "INVALID_SOLUTION" for r in group),
            "memory_limit_count": sum(r.get("status") == "MEMORY_LIMIT" for r in group),
            "blocked_count": sum(r.get("status") == "BLOCKED_PREREQUISITE" for r in group),
        })
    with (analysis_dir / "algorithm-ranking.tsv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(rows[0].keys()) if rows else ["algorithm"],
            delimiter="\t",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)

    atomic_json(campaign_dir / "PILOT-results.json", {"run_id": campaign_dir.name, "records": records})


def main() -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    plan = subparsers.add_parser("plan")
    plan.add_argument("--light-manifest", required=True)
    plan.add_argument("--output", required=True)

    run = subparsers.add_parser("run-pilot")
    run.add_argument("--light-manifest", required=True)
    run.add_argument("--solver", required=True)
    run.add_argument("--output", required=True)
    run.add_argument("--solver-wall-clock-limit", type=int, default=120)
    run.add_argument("--validation-wall-clock-limit", type=int, default=120)
    run.add_argument("--memory-limit-mib", type=int, default=2048)

    args = parser.parse_args()
    light_manifest = Path(args.light_manifest).resolve()
    output = Path(args.output).resolve()

    config = {
        "threads_per_solver": 1,
        "benchmark_jobs": 1,
        "memory_limit_mib": (
            int(args.memory_limit_mib) if args.command == "run-pilot" else 2048
        ),
        "random_seed": 2027,
        "lns_iterations": 100000,
        "lns_max_anchors": 267677,
        "lns_max_move_anchors": 16,
        "tsp_max_anchors": 267677,
        "two_opt_passes": 12,
        "heuristic_portfolio": ["frederickson", "mstc"],
        "exact_solving_policy": "ip_kont_surrogate",
        "exact_solver_max_candidates": 0,
        "difficulty_tier_filter": ["all"],
        "solver_wall_clock_limit": (
            int(args.solver_wall_clock_limit) if args.command == "run-pilot" else None
        ),
        "validation_wall_clock_limit": (
            int(args.validation_wall_clock_limit) if args.command == "run-pilot" else None
        ),
    }

    rows = verify_light_manifest(light_manifest)
    pilots = pilot_rows(rows)
    full_tasks = full_task_manifest(rows, config)
    pilot_tasks = pilot_task_manifest(pilots, config)

    full_counts = validate_task_counts(full_tasks)
    pilot_counts = validate_task_counts(pilot_tasks)
    if full_counts != {
        "total": 2324,
        "deterministic": 996,
        "randomized": 1245,
        "decompose": 83,
    }:
        raise RuntimeError(f"unexpected full task counts: {full_counts}")
    if pilot_counts != {
        "total": 64,
        "deterministic": 48,
        "randomized": 12,
        "decompose": 4,
    }:
        raise RuntimeError(f"unexpected Pilot task counts: {pilot_counts}")

    if args.command == "plan":
        output.mkdir(parents=False, exist_ok=False)
        (output / "planning").mkdir(parents=True, exist_ok=True)
        (output / "config").mkdir(parents=True, exist_ok=True)
        atomic_json(output / "config/runtime-config.json", config)
        write_task_tsv(output / "planning/full-task-manifest.tsv", full_tasks)
        write_task_tsv(output / "planning/pilot-task-manifest.tsv", pilot_tasks)
        atomic_json(
            output / "planning/task-summary.json",
            {
                "full_campaign": full_counts,
                "pilot": pilot_counts,
                "source_fingerprint": source_fingerprint(),
                "pilot_instances": pilots,
            },
        )
        print(json.dumps({"full_campaign": full_counts, "pilot": pilot_counts}, sort_keys=True))
        return 0

    if args.command == "run-pilot":
        if output.exists():
            raise RuntimeError(f"Pilot campaign directory already exists: {output}")
        (output / "planning").mkdir(parents=True, exist_ok=False)
        (output / "config").mkdir(parents=True, exist_ok=True)
        source = source_fingerprint()
        validator = verify_validator()
        write_task_tsv(output / "planning/pilot-task-manifest.tsv", pilot_tasks)
        atomic_json(output / "config/runtime-config.json", config)
        atomic_json(
            output / "config/source-fingerprint.json",
            {"source_fingerprint": source},
        )
        atomic_json(output / "config/validator-version.json", validator)
        records = run_pilot(output, Path(args.solver).resolve(), pilot_tasks, config, source, validator)
        status = {
            "run_id": output.name,
            "created_at": utc_now(),
            "planned_tasks": len(pilot_tasks),
            "completed_task_records": len(records),
            "results": {
                status_name: sum(r["status"] == status_name for r in records)
                for status_name in sorted({str(r["status"]) for r in records})
            },
        }
        atomic_json(output / "STATUS.json", status)
        print(json.dumps(status, sort_keys=True))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
