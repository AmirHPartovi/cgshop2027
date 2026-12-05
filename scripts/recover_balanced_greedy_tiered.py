#!/usr/bin/env python3
"""Audit, officially validate, and visualize existing tiered campaign outputs."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from solver_result import (
    read_solver_result,
    solver_sidecar_paths,
    validate_balanced_greedy_config,
    validate_direct_balanced_greedy_result,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUN = (
    ROOT.parent
    / "cgshop2027-results"
    / "balanced-greedy-tiered-20261205T062228Z"
)
TIERS = ("LIGHT", "MEDIUM")
RECOVERY_VERSION = 1


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=path.name + ".tmp-", dir=path.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True, ensure_ascii=False)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=path.name + ".tmp-", dir=path.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def safe_uid(uid: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", uid).strip("._")
    return value or "instance"


def normalized_path(value: str | Path) -> Path:
    return Path(value).expanduser().resolve()


def bool_value(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        if value.strip().lower() == "true":
            return True
        if value.strip().lower() == "false":
            return False
    return None


def result_sidecar_status(
    solution_path: Path, result_path: Path, solution_meta: object
) -> tuple[bool, list[str], dict[str, Any] | None]:
    problems: list[str] = []
    report: dict[str, Any] | None = None
    try:
        report = read_solver_result(result_path)
        validate_direct_balanced_greedy_result(report, solution_path)
    except Exception as error:
        problems.append(f"result sidecar: {type(error).__name__}: {error}")
    if not isinstance(solution_meta, dict):
        problems.append("solution meta is missing or not an object")
        return False, problems, report
    expected = {
        "requested_algorithm": "balanced-greedy",
        "algorithm_implementation": "balanced-greedy",
        "candidate_source": "balanced-greedy",
        "fallback_used": False,
        "solver_completion_status": "feasible_not_proven",
        "optimality_proved": False,
        "internal_validation_status": "passed",
        "official_validation_status": "not_requested",
        "solver_mode": "heuristic",
        "execution_status": "COMPLETED",
    }
    for field, expected_value in expected.items():
        actual = solution_meta.get(field)
        if field in ("fallback_used", "optimality_proved"):
            actual = bool_value(actual)
        if actual != expected_value:
            problems.append(
                f"solution meta {field} expected {expected_value!r}, got {actual!r}"
            )
    if report is not None:
        for field in (
            "requested_algorithm",
            "algorithm_implementation",
            "candidate_source",
            "solver_completion_status",
            "internal_validation_status",
            "solver_mode",
        ):
            if solution_meta.get(field) != report.get(field):
                problems.append(f"solution meta {field} disagrees with result sidecar")
        for field in ("fallback_used", "optimality_proved"):
            if bool_value(solution_meta.get(field)) != report.get(field):
                problems.append(f"solution meta {field} disagrees with result sidecar")
    return not problems, problems, report


def config_sidecar_status(config_path: Path) -> tuple[bool, list[str], str | None]:
    try:
        config_hash = sha256(config_path)
        value = json.loads(config_path.read_text(encoding="utf-8"))
        validate_balanced_greedy_config(value)
        return True, [], config_hash
    except Exception as error:
        return False, [f"config sidecar: {type(error).__name__}: {error}"], None


def integrity_status(expected_hashes: list[str], actual_hash: str | None) -> str:
    if actual_hash is None or not expected_hashes or any(
        not value or value.lower() != actual_hash.lower() for value in expected_hashes
    ):
        return "FAIL"
    return "PASS"


def uid_and_cutter_status(
    actual_uid: str | None,
    solution_uid: str | None,
    expected_uid: str,
    actual_cutter_count: int | None,
    expected_cutter_count: int,
) -> dict[str, str]:
    return {
        "uid_status": (
            "UID_MATCH"
            if actual_uid == expected_uid and solution_uid == expected_uid
            else "UID_MISMATCH"
        ),
        "cutter_count_status": (
            "CUTTER_COUNT_MATCH"
            if actual_cutter_count == expected_cutter_count
            else "CUTTER_COUNT_MISMATCH"
        ),
    }


def figure_eligibility(record: dict[str, Any]) -> bool:
    return all(
        (
            record.get("input_integrity_status") == "INPUT_INTEGRITY_PASS",
            record.get("solution_integrity_status") == "SOLUTION_INTEGRITY_PASS",
            record.get("solution_parse_status") == "SOLUTION_PARSE_PASS",
            record.get("uid_status") == "UID_MATCH",
            record.get("cutter_count_status") == "CUTTER_COUNT_MATCH",
            record.get("provenance_status") == "PROVENANCE_PASS",
            record.get("official_validation_status") == "OFFICIAL_VALIDATION_PASS",
        )
    )


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] * (upper - position) + ordered[upper] * (position - lower)


def distribution(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {
            "count": 0,
            "minimum": None,
            "median": None,
            "mean": None,
            "p90": None,
            "p95": None,
            "maximum": None,
        }
    return {
        "count": len(values),
        "minimum": min(values),
        "median": statistics.median(values),
        "mean": statistics.fmean(values),
        "p90": percentile(values, 0.90),
        "p95": percentile(values, 0.95),
        "maximum": max(values),
    }


def exclusive_log_paths(root: Path, tier: str, uid: str) -> tuple[Path, Path]:
    stem = f"{tier}-{safe_uid(uid)}"
    attempt = 1
    while True:
        stdout = root / "validation" / "stdout" / f"{stem}.attempt-{attempt}.log"
        stderr = root / "validation" / "stderr" / f"{stem}.attempt-{attempt}.log"
        if not stdout.exists() and not stderr.exists():
            return stdout, stderr
        attempt += 1


def run_official_validator(
    output_dir: Path,
    tier: str,
    uid: str,
    input_path: Path,
    solution_path: Path,
) -> dict[str, Any]:
    stdout_path, stderr_path = exclusive_log_paths(output_dir, tier, uid)
    stdout_path.parent.mkdir(parents=True, exist_ok=True)
    stderr_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        str(ROOT / "scripts" / "validate.py"),
        str(input_path),
        str(solution_path),
    ]
    started = time.monotonic()
    try:
        with stdout_path.open("x", encoding="utf-8") as stdout, stderr_path.open(
            "x", encoding="utf-8"
        ) as stderr:
            completed = subprocess.run(
                command,
                cwd=ROOT,
                stdout=stdout,
                stderr=stderr,
                check=False,
            )
        elapsed = time.monotonic() - started
        stderr_text = stderr_path.read_text(encoding="utf-8", errors="replace")
        if "Traceback (most recent call last):" in stderr_text:
            status = "OFFICIAL_VALIDATION_NOT_RUN"
            error = "validator infrastructure failure; see stderr log"
        elif completed.returncode == 0 and not stderr_text.strip():
            status, error = "OFFICIAL_VALIDATION_PASS", None
        else:
            status, error = "OFFICIAL_VALIDATION_FAIL", None
        return {
            "official_validation_status": status,
            "official_validation_exit_code": completed.returncode,
            "official_validation_runtime_seconds": elapsed,
            "validator_command": command,
            "validator_stdout_path": str(stdout_path),
            "validator_stderr_path": str(stderr_path),
            "official_validation_error": error,
            "official_validation_errors": stderr_text.strip() or None,
        }
    except Exception as error:
        elapsed = time.monotonic() - started
        return {
            "official_validation_status": "OFFICIAL_VALIDATION_NOT_RUN",
            "official_validation_exit_code": None,
            "official_validation_runtime_seconds": elapsed,
            "validator_command": command,
            "validator_stdout_path": str(stdout_path),
            "validator_stderr_path": str(stderr_path),
            "official_validation_error": f"{type(error).__name__}: {error}",
            "official_validation_errors": None,
        }


def save_figure_no_replace(
    fig: Any, destination: Path, file_format: str, **kwargs: Any
) -> None:
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite existing figure: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=destination.name + ".tmp-", dir=destination.parent
    )
    os.close(fd)
    try:
        fig.savefig(temporary, format=file_format, **kwargs)
        os.link(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def generate_figure(
    output_dir: Path,
    record: dict[str, Any],
    instance: Any,
    solution: Any,
    pyutils_version: str,
) -> dict[str, Any]:
    uid = record["instance_uid"]
    solution_hash = record["solution_sha256_actual"]
    stem = f"{safe_uid(uid)}-{solution_hash}"
    pdf_path = output_dir / "figures" / "pdf" / f"{stem}.pdf"
    png_path = output_dir / "figures" / "png" / f"{stem}.png"
    metadata_path = output_dir / "figures" / "metadata" / f"{stem}.json"
    fig = None
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.lines import Line2D
        from matplotlib import colormaps
        from cgshop2027_pyutils.visualize import create_solution_plot

        fig = create_solution_plot(
            instance, solution, coverage="shaded", bare=False
        )
        axes = list(fig.axes)
        if not axes:
            raise RuntimeError("official visualization returned no axes")
        artist_audit: list[dict[str, Any]] = []
        rasterized_collection_count = 0
        for ax in axes:
            ax.set_aspect("equal", adjustable="box")
            ax.set_xlabel("X coordinate")
            ax.set_ylabel("Y coordinate")
            ax.tick_params(labelsize=8, width=0.7, length=3)
            for line in ax.lines:
                line.set_linewidth(max(line.get_linewidth(), 1.25))
            for collection in ax.collections:
                paths = getattr(collection, "get_paths", lambda: [])()
                if len(paths) >= 20000:
                    collection.set_rasterized(True)
                    rasterized_collection_count += 1
            artist_audit.append(
                {
                    "axes_type": type(ax).__name__,
                    "x_limits": list(ax.get_xlim()),
                    "y_limits": list(ax.get_ylim()),
                    "aspect": str(ax.get_aspect()),
                    "line_count": len(ax.lines),
                    "collection_count": len(ax.collections),
                    "patch_count": len(ax.patches),
                }
            )
        colors = colormaps["tab10"]
        route_lengths = record["route_lengths"]
        legend = [
            Line2D(
                [0],
                [0],
                color=colors(index % colors.N),
                linewidth=2.0,
                label=f"Cutter {index + 1}: {length:g}",
            )
            for index, length in enumerate(route_lengths)
        ]
        if legend:
            fig.legend(
                handles=legend,
                loc="lower center",
                ncol=min(len(legend), 4),
                frameon=False,
                fontsize=8,
            )
        fig.suptitle(
            f"{uid}  |  OFFICIAL_VALID",
            fontsize=12,
            fontweight="bold",
        )
        fig.text(
            0.5,
            0.045,
            (
                f"Region and shaded swept coverage  |  {len(route_lengths)} cutters"
                f"  |  Route lengths: {', '.join(f'{v:g}' for v in route_lengths)}"
                f"  |  Makespan: {record['makespan']:g}"
            ),
            ha="center",
            va="center",
            fontsize=8,
        )
        fig.set_size_inches(9, 9, forward=True)
        fig.tight_layout(rect=(0.02, 0.09, 0.98, 0.94))
        pdf_metadata = {
            "Title": f"CG:SHOP 2027 solution: {uid}",
            "Subject": (
                f"Officially validated balanced-greedy solution; "
                f"makespan {record['makespan']:g}"
            ),
            "Keywords": (
                f"CGSHOP2027, {uid}, balanced-greedy, OFFICIAL_VALID"
            ),
            "Creator": f"cgshop2027-pyutils {pyutils_version}",
        }
        save_figure_no_replace(
            fig,
            pdf_path,
            "pdf",
            dpi=300,
            bbox_inches="tight",
            metadata=pdf_metadata,
        )
        save_figure_no_replace(
            fig,
            png_path,
            "png",
            dpi=300,
            bbox_inches="tight",
            metadata={"Title": f"CG:SHOP 2027 solution: {uid}"},
        )
        for path in (pdf_path, png_path):
            if not path.is_file() or path.stat().st_size == 0:
                raise RuntimeError(f"figure output is missing or empty: {path}")
        dimensions = [float(value) for value in fig.get_size_inches()]
        metadata = {
            "instance_uid": uid,
            "input_sha256": record["input_sha256_actual"],
            "solution_sha256": solution_hash,
            "algorithm": "balanced-greedy",
            "makespan": record["makespan"],
            "route_lengths": route_lengths,
            "number_of_cutters": len(route_lengths),
            "official_validation_status": record["official_validation_status"],
            "pyutils_version": pyutils_version,
            "figure_dimensions_inches": dimensions,
            "axes_count": len(axes),
            "axes": artist_audit,
            "rasterized_coverage_collection_count": rasterized_collection_count,
            "pdf_path": str(pdf_path),
            "png_path": str(png_path),
            "figure_generation_status": "FIGURE_GENERATED",
        }
        atomic_json(metadata_path, metadata)
        return {
            "figure_status": "FIGURE_GENERATED",
            "pdf_path": str(pdf_path),
            "png_path": str(png_path),
            "figure_metadata_path": str(metadata_path),
            "figure_error": None,
        }
    except Exception as error:
        return {
            "figure_status": "FIGURE_FAILED",
            "pdf_path": str(pdf_path) if pdf_path.exists() else None,
            "png_path": str(png_path) if png_path.exists() else None,
            "figure_metadata_path": None,
            "figure_error": f"{type(error).__name__}: {error}",
        }
    finally:
        if fig is not None:
            import matplotlib.pyplot as plt
            plt.close(fig)


def make_initial_record(
    tier: str,
    manifest_row: dict[str, Any],
    source_row: dict[str, str] | None,
    input_path: Path,
    solution_path: Path,
) -> dict[str, Any]:
    uid = manifest_row["instance_uid"]
    solution_hashes = solver_sidecar_paths(solution_path)
    return {
        "record_version": RECOVERY_VERSION,
        "instance_uid": uid,
        "tier": tier,
        "relative_source_path": manifest_row["relative_source_path"],
        "input_path": str(input_path),
        "solution_path": str(solution_path),
        "result_sidecar_path": str(solution_hashes[0]),
        "config_sidecar_path": str(solution_hashes[1]),
        "input_sha256_expected_manifest": manifest_row.get("sha256"),
        "input_sha256_expected_results": (
            source_row.get("input_sha256") if source_row else None
        ),
        "solution_sha256_expected_results": (
            source_row.get("solution_sha256") if source_row else None
        ),
        "input_sha256_actual": None,
        "solution_sha256_actual": None,
        "input_integrity_status": "INPUT_INTEGRITY_FAIL",
        "solution_integrity_status": "SOLUTION_INTEGRITY_FAIL",
        "solution_parse_status": "SOLUTION_PARSE_FAIL",
        "uid_status": "UID_MISMATCH",
        "cutter_count_status": "CUTTER_COUNT_MISMATCH",
        "provenance_status": "PROVENANCE_FAIL",
        "official_validation_status": "OFFICIAL_VALIDATION_NOT_RUN",
        "trusted_balanced_greedy_status": "TRUSTED_BG_FAIL",
        "figure_status": "FIGURE_NOT_ELIGIBLE",
        "number_of_cutters_expected": int(manifest_row["number_of_cutters"]),
        "route_lengths": None,
        "makespan": None,
        "solver_wall_seconds": (
            _float_or_none(source_row.get("solver_wall_seconds"))
            if source_row else None
        ),
        "solver_cpu_seconds": (
            _float_or_none(source_row.get("solver_cpu_seconds"))
            if source_row else None
        ),
        "sampled_peak_process_tree_rss_bytes": (
            _float_or_none(
                source_row.get("sampled_peak_process_tree_rss_bytes")
            )
            if source_row else None
        ),
        "resource_sample_count": (
            _int_or_none(source_row.get("resource_sample_count"))
            if source_row else None
        ),
        "official_validation_runtime_seconds": None,
        "reasons": {},
        "source_row_status": "PRESENT" if source_row else "MISSING",
    }


def _float_or_none(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _int_or_none(value: object) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def process_instance(
    tier: str,
    manifest_row: dict[str, Any],
    source_row: dict[str, str] | None,
    run_dir: Path,
    output_dir: Path,
    pyutils_version: str,
) -> dict[str, Any]:
    uid = manifest_row["instance_uid"]
    input_path = ROOT / manifest_row["relative_source_path"]
    stem = f"{safe_uid(uid)}-{manifest_row['sha256'].lower()}"
    solution_path = run_dir / "tiers" / tier / "solutions" / f"{stem}.solution.json"
    record = make_initial_record(
        tier, manifest_row, source_row, input_path, solution_path
    )
    record["validator_version"] = pyutils_version
    problems: dict[str, list[str]] = {}

    def problem(field: str, message: str) -> None:
        problems.setdefault(field, []).append(message)

    source_input_hash = (
        source_row.get("input_sha256", "").lower() if source_row else ""
    )
    manifest_input_hash = str(manifest_row.get("sha256", "")).lower()
    input_actual: str | None = None
    instance = None
    if not input_path.is_file():
        problem("input", "original input file is missing")
    else:
        input_actual = sha256(input_path)
        record["input_sha256_actual"] = input_actual
        record["input_integrity_status"] = (
            "INPUT_INTEGRITY_PASS"
            if input_actual == manifest_input_hash
            and input_actual == source_input_hash
            else "INPUT_INTEGRITY_FAIL"
        )
        if input_actual != manifest_input_hash:
            problem("input", "input SHA-256 differs from frozen manifest")
        if input_actual != source_input_hash:
            problem("input", "input SHA-256 differs from original results.tsv")
        if record["input_integrity_status"] == "INPUT_INTEGRITY_PASS":
            try:
                from cgshop2027_pyutils.io import read_instance

                instance = read_instance(input_path)
                record["input_uid_actual"] = instance.instance_uid
                if instance.instance_uid != uid:
                    problem(
                        "uid",
                        f"parsed input UID {instance.instance_uid!r} differs from manifest",
                    )
            except Exception as error:
                problem("input_parse", f"{type(error).__name__}: {error}")

    source_solution_hash = (
        source_row.get("solution_sha256", "").lower() if source_row else ""
    )
    solution_actual: str | None = None
    raw_solution: dict[str, Any] | None = None
    solution = None
    if not solution_path.is_file():
        problem("solution", "solution file is missing at manifest-derived path")
    else:
        solution_actual = sha256(solution_path)
        record["solution_sha256_actual"] = solution_actual
        record["solution_integrity_status"] = (
            "SOLUTION_INTEGRITY_PASS"
            if source_solution_hash and solution_actual == source_solution_hash
            else "SOLUTION_INTEGRITY_FAIL"
        )
        if not source_solution_hash:
            problem("solution", "original results.tsv has no solution SHA-256")
        elif solution_actual != source_solution_hash:
            problem("solution", "solution SHA-256 differs from original results.tsv")
        try:
            raw_value = json.loads(solution_path.read_text(encoding="utf-8"))
            if not isinstance(raw_value, dict):
                raise ValueError("solution JSON must be an object")
            raw_solution = raw_value
            if raw_solution.get("content_type") != "CGSHOP2027_Solution":
                raise ValueError("unexpected solution content_type")
            from cgshop2027_pyutils.io import read_solution

            solution = read_solution(solution_path)
            record["solution_parse_status"] = "SOLUTION_PARSE_PASS"
            record["solution_uid_actual"] = solution.instance_uid
            record["number_of_cutters_actual"] = len(solution.tours)
        except Exception as error:
            problem("solution_parse", f"{type(error).__name__}: {error}")
    if record["solution_parse_status"] == "SOLUTION_PARSE_PASS":
        identity = uid_and_cutter_status(
            record.get("input_uid_actual"),
            record.get("solution_uid_actual"),
            uid,
            record.get("number_of_cutters_actual"),
            int(manifest_row["number_of_cutters"]),
        )
        record.update(identity)
        if identity["uid_status"] != "UID_MATCH":
            problem("uid", "parsed input and solution UIDs must both match manifest")
        if identity["cutter_count_status"] != "CUTTER_COUNT_MATCH":
            problem(
                "cutters",
                f"solution has {record.get('number_of_cutters_actual')} tours; "
                f"expected {manifest_row['number_of_cutters']}",
            )

    sidecar_problems: list[str] = []
    result_path, config_path = solver_sidecar_paths(solution_path)
    if not result_path.is_file():
        sidecar_problems.append(f"missing result sidecar: {result_path}")
    else:
        record["result_sidecar_sha256"] = sha256(result_path)
        if raw_solution is None:
            sidecar_problems.append(
                "result sidecar cannot be cross-checked because solution JSON is unreadable"
            )
        else:
            ok, errors, result_report = result_sidecar_status(
                solution_path, result_path, raw_solution.get("meta")
            )
            if not ok:
                sidecar_problems.extend(errors)
            if result_report is not None:
                record["algorithm"] = result_report.get("algorithm_implementation")
                record["fallback_used"] = result_report.get("fallback_used")
                record["solver_completion_status"] = result_report.get(
                    "solver_completion_status"
                )
                record["optimality_proved"] = result_report.get("optimality_proved")
                candidate_path = result_report.get("candidate_solution_path")
                if candidate_path is not None and normalized_path(candidate_path) != normalized_path(
                    solution_path
                ):
                    sidecar_problems.append(
                        "result sidecar candidate path differs from inspected solution"
                    )
    if not config_path.is_file():
        sidecar_problems.append(f"missing config sidecar: {config_path}")
    else:
        ok, errors, config_hash = config_sidecar_status(config_path)
        record["config_sidecar_sha256"] = config_hash
        if not ok:
            sidecar_problems.extend(errors)
    if source_row is None:
        sidecar_problems.append("no original results.tsv record exists")
    elif source_row.get("input_relative_path") != manifest_row.get(
        "relative_source_path"
    ):
        sidecar_problems.append(
            "original results.tsv input path differs from frozen manifest"
        )
    elif source_input_hash != manifest_input_hash:
        sidecar_problems.append(
            "original results.tsv input hash differs from frozen manifest"
        )
    if source_row is not None:
        try:
            row_cutter_count = int(source_row.get("number_of_cutters", ""))
        except ValueError:
            row_cutter_count = None
        if row_cutter_count != int(manifest_row["number_of_cutters"]):
            sidecar_problems.append(
                "original results.tsv cutter count differs from frozen manifest"
            )
    if source_row is not None:
        source_path = source_row.get("solution_path", "")
        if source_path and normalized_path(source_path) != normalized_path(
            solution_path
        ):
            sidecar_problems.append(
                "original results.tsv solution path differs from manifest-derived path"
            )
    record["provenance_status"] = (
        "PROVENANCE_PASS" if not sidecar_problems else "PROVENANCE_FAIL"
    )
    if sidecar_problems:
        problem("provenance", "; ".join(sidecar_problems))

    official_eligible = (
        record["input_integrity_status"] == "INPUT_INTEGRITY_PASS"
        and record["solution_integrity_status"] == "SOLUTION_INTEGRITY_PASS"
        and record["solution_parse_status"] == "SOLUTION_PARSE_PASS"
    )
    if official_eligible:
        record.update(
            run_official_validator(
                output_dir, tier, uid, input_path, solution_path
            )
        )
    else:
        problem(
            "official_validation",
            "not run because original input or solution integrity/parse checks failed",
        )
    if record["official_validation_status"] == "OFFICIAL_VALIDATION_PASS":
        record["route_lengths"] = [tour.length for tour in solution.tours]
        record["makespan"] = solution.max_tour_length
    trusted = figure_eligibility(record)
    record["trusted_balanced_greedy_status"] = (
        "TRUSTED_BG_PASS" if trusted else "TRUSTED_BG_FAIL"
    )
    if trusted:
        record.update(
            generate_figure(
                output_dir, record, instance, solution, pyutils_version
            )
        )
    else:
        record["figure_status"] = "FIGURE_NOT_ELIGIBLE"
        unmet = [
            field
            for field, expected in (
                ("input_integrity_status", "INPUT_INTEGRITY_PASS"),
                ("solution_integrity_status", "SOLUTION_INTEGRITY_PASS"),
                ("solution_parse_status", "SOLUTION_PARSE_PASS"),
                ("uid_status", "UID_MATCH"),
                ("cutter_count_status", "CUTTER_COUNT_MATCH"),
                ("provenance_status", "PROVENANCE_PASS"),
                ("official_validation_status", "OFFICIAL_VALIDATION_PASS"),
            )
            if record.get(field) != expected
        ]
        if unmet:
            problem("figure", "not eligible; failed conditions: " + ", ".join(unmet))
    record["reasons"] = problems
    record["recovery_completed_at"] = utc_now()
    record["source_fingerprint"] = {
        "manifest_input_sha256": manifest_input_hash,
        "results_input_sha256": source_input_hash or None,
        "actual_input_sha256": input_actual,
        "results_solution_sha256": source_solution_hash or None,
        "actual_solution_sha256": solution_actual,
        "result_sidecar_sha256": record.get("result_sidecar_sha256"),
        "config_sidecar_sha256": record.get("config_sidecar_sha256"),
    }
    return record


def record_is_resumable(
    record_path: Path, expected_fingerprint: dict[str, Any]
) -> dict[str, Any] | None:
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if (
        record.get("record_version") != RECOVERY_VERSION
        or record.get("source_fingerprint") != expected_fingerprint
        or not record.get("recovery_completed_at")
    ):
        return None
    return record


def expected_source_fingerprint(
    manifest_row: dict[str, Any], source_row: dict[str, str] | None,
    solution_path: Path,
) -> dict[str, Any]:
    result_path, config_path = solver_sidecar_paths(solution_path)
    return {
        "manifest_input_sha256": str(manifest_row.get("sha256", "")).lower(),
        "results_input_sha256": (
            source_row.get("input_sha256", "").lower() if source_row else None
        ),
        "actual_input_sha256": (
            sha256(ROOT / manifest_row["relative_source_path"])
            if (ROOT / manifest_row["relative_source_path"]).is_file()
            else None
        ),
        "results_solution_sha256": (
            source_row.get("solution_sha256", "").lower() if source_row else None
        ),
        "actual_solution_sha256": (
            sha256(solution_path) if solution_path.is_file() else None
        ),
        "result_sidecar_sha256": (
            sha256(result_path) if result_path.is_file() else None
        ),
        "config_sidecar_sha256": (
            sha256(config_path) if config_path.is_file() else None
        ),
    }


def write_tsv(path: Path, records: list[dict[str, Any]]) -> None:
    columns = [
        "instance_uid",
        "tier",
        "number_of_cutters_expected",
        "number_of_cutters_actual",
        "input_sha256_expected_manifest",
        "input_sha256_expected_results",
        "input_sha256_actual",
        "solution_sha256_expected_results",
        "solution_sha256_actual",
        "input_integrity_status",
        "solution_integrity_status",
        "solution_parse_status",
        "uid_status",
        "cutter_count_status",
        "provenance_status",
        "official_validation_status",
        "official_validation_exit_code",
        "official_validation_runtime_seconds",
        "trusted_balanced_greedy_status",
        "algorithm",
        "fallback_used",
        "solver_completion_status",
        "optimality_proved",
        "makespan",
        "route_lengths",
        "solver_wall_seconds",
        "solver_cpu_seconds",
        "sampled_peak_process_tree_rss_bytes",
        "resource_sample_count",
        "figure_status",
        "pdf_path",
        "png_path",
        "figure_error",
        "reasons",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".tmp-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=columns, delimiter="\t", extrasaction="ignore"
            )
            writer.writeheader()
            for record in records:
                row = dict(record)
                for field in ("route_lengths", "reasons"):
                    row[field] = json.dumps(
                        row.get(field), sort_keys=True, ensure_ascii=False
                    )
                writer.writerow(row)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def summarize_records(records: list[dict[str, Any]], expected_count: int) -> dict[str, Any]:
    trusted_pass = [
        record for record in records
        if record.get("trusted_balanced_greedy_status") == "TRUSTED_BG_PASS"
    ]
    official_pass = [
        record for record in records
        if record.get("official_validation_status") == "OFFICIAL_VALIDATION_PASS"
    ]
    statuses = (
        "input_integrity_status",
        "solution_integrity_status",
        "solution_parse_status",
        "uid_status",
        "cutter_count_status",
        "provenance_status",
        "official_validation_status",
        "trusted_balanced_greedy_status",
        "figure_status",
    )
    counts = {
        field: {
            value: sum(record.get(field) == value for record in records)
            for value in sorted({str(record.get(field)) for record in records})
        }
        for field in statuses
    }
    makespans = [
        float(record["makespan"])
        for record in trusted_pass
        if record.get("makespan") is not None
    ]
    route_lengths = [
        float(length)
        for record in trusted_pass
        for length in (record.get("route_lengths") or [])
    ]
    return {
        "expected_instance_count": expected_count,
        "processed_instance_count": len(records),
        "missing_source_row_count": sum(
            record.get("source_row_status") != "PRESENT" for record in records
        ),
        "missing_artifact_count": sum(
            record.get("input_sha256_actual") is None
            or record.get("solution_sha256_actual") is None
            or record.get("result_sidecar_sha256") is None
            or record.get("config_sidecar_sha256") is None
            for record in records
        ),
        "status_counts": counts,
        "trusted_official_makespan_distribution": distribution(makespans),
        "trusted_official_per_cutter_route_length_distribution": distribution(
            route_lengths
        ),
        "official_pass_route_length_distribution": distribution(
            [
                float(length)
                for record in official_pass
                for length in (record.get("route_lengths") or [])
            ]
        ),
        "original_solver_wall_seconds": distribution(
            [
                float(record["solver_wall_seconds"])
                for record in records
                if record.get("solver_wall_seconds") is not None
            ]
        ),
        "original_solver_cpu_seconds": distribution(
            [
                float(record["solver_cpu_seconds"])
                for record in records
                if record.get("solver_cpu_seconds") is not None
            ]
        ),
        "original_sampled_peak_process_tree_rss_bytes": distribution(
            [
                float(record["sampled_peak_process_tree_rss_bytes"])
                for record in records
                if record.get("sampled_peak_process_tree_rss_bytes") is not None
            ]
        ),
        "original_resource_sample_count_distribution": distribution(
            [
                float(record["resource_sample_count"])
                for record in records
                if record.get("resource_sample_count") is not None
            ]
        ),
        "official_validation_runtime_seconds": distribution(
            [
                float(record["official_validation_runtime_seconds"])
                for record in records
                if record.get("official_validation_runtime_seconds") is not None
            ]
        ),
        "figure_pdf_count": sum(
            record.get("figure_status") == "FIGURE_GENERATED"
            and record.get("pdf_path")
            and Path(record["pdf_path"]).is_file()
            and Path(record["pdf_path"]).stat().st_size > 0
            for record in records
        ),
        "no_optimality_claim": True,
    }


def write_figure_index(output_dir: Path, records: list[dict[str, Any]]) -> None:
    groups = {
        "Officially verified solutions with successful figures": [],
        "Officially verified solutions whose figure generation failed or was deferred": [],
        "Officially verified solutions excluded from trusted Balanced Greedy figures": [],
        "Solutions excluded because official validation failed or did not run": [],
    }
    for record in records:
        if record.get("official_validation_status") == "OFFICIAL_VALIDATION_PASS":
            if record.get("figure_status") == "FIGURE_GENERATED":
                group = "Officially verified solutions with successful figures"
            elif record.get("trusted_balanced_greedy_status") == "TRUSTED_BG_PASS":
                group = "Officially verified solutions whose figure generation failed or was deferred"
            else:
                group = "Officially verified solutions excluded from trusted Balanced Greedy figures"
        else:
            group = "Solutions excluded because official validation failed or did not run"
        groups[group].append(record)
    lines = [
        "# Recovery figure index",
        "",
        "Figures are generated only for trusted Balanced Greedy solutions that pass the official validator.",
        "",
    ]
    for title, items in groups.items():
        lines += [f"## {title}", ""]
        if not items:
            lines += ["None.", ""]
            continue
        lines += [
            "| UID | Tier | Cutters | Makespan | Route lengths | Official status | PDF | PNG | Figure status |",
            "|---|---:|---:|---:|---|---|---|---|---|",
        ]
        for record in items:
            pdf = (
                f"[PDF]({os.path.relpath(record['pdf_path'], output_dir / 'figures')})"
                if record.get("pdf_path")
                else "—"
            )
            png = (
                f"[PNG]({os.path.relpath(record['png_path'], output_dir / 'figures')})"
                if record.get("png_path")
                else "—"
            )
            routes = ", ".join(str(value) for value in record.get("route_lengths") or [])
            lines.append(
                f"| {record['instance_uid']} | {record['tier']} | "
                f"{record.get('number_of_cutters_actual', '')} | "
                f"{record.get('makespan', '')} | {routes} | "
                f"{record.get('official_validation_status')} | {pdf} | {png} | "
                f"{record.get('figure_status')} |"
            )
        lines.append("")
    atomic_text(output_dir / "figures" / "INDEX.md", "\n".join(lines))


def render_summary_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "# Balanced Greedy Recovery Summary",
        "",
        f"- Expected instances: {summary['expected_instance_count']}",
        f"- Processed instances: {summary['processed_instance_count']}",
        f"- Missing artifacts: {summary['missing_artifact_count']}",
        "",
        "## Status counts",
        "",
    ]
    for field, counts in summary["status_counts"].items():
        lines.append(f"- `{field}`: " + ", ".join(f"{key}={value}" for key, value in counts.items()))
    lines += [
        "",
        "## Objective and resource distributions",
        "",
        "Makespan and route-length distributions include trusted, officially validated outputs only. Runtime and RSS are original solver measurements; RSS is sampled process-tree RSS, not OS peak memory.",
        "",
        "```json",
        json.dumps(
            {
                key: value
                for key, value in summary.items()
                if key.endswith("distribution")
            },
            indent=2,
            sort_keys=True,
        ),
        "```",
        "",
        "Official validation establishes feasibility only. The Balanced Greedy heuristic results are feasible-not-proven; no optimality certificate is claimed.",
        "",
    ]
    return "\n".join(lines)


def prepare_output(output_dir: Path, run_dir: Path) -> tuple[bool, dict[str, Any] | None]:
    output_dir = output_dir.resolve()
    try:
        output_dir.relative_to(run_dir.resolve())
    except ValueError as error:
        raise ValueError("recovery output must be inside the original run directory") from error
    if output_dir == run_dir.resolve() or "HEAVY" in output_dir.parts:
        raise ValueError("recovery output cannot target the run root or a HEAVY directory")
    manifest_path = output_dir / "recovery-manifest.json"
    if output_dir.exists():
        if manifest_path.is_file():
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
            if existing.get("original_run_id") != run_dir.name:
                raise ValueError("existing recovery directory belongs to another run")
            return True, existing
        if any(output_dir.iterdir()):
            raise FileExistsError(
                f"refusing to use nonempty recovery directory without manifest: {output_dir}"
            )
    output_dir.mkdir(parents=True, exist_ok=True)
    for name in (
        "records/LIGHT",
        "records/MEDIUM",
        "tiers/LIGHT",
        "tiers/MEDIUM",
        "validation/stdout",
        "validation/stderr",
        "figures/pdf",
        "figures/png",
        "figures/metadata",
        "reports",
    ):
        (output_dir / name).mkdir(parents=True, exist_ok=True)
    return False, None


def load_source_records(run_dir: Path, tier: str) -> dict[str, dict[str, str]]:
    source_path = run_dir / "tiers" / tier / "results.tsv"
    if not source_path.is_file():
        return {}
    with source_path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    return {row["instance_uid"]: row for row in rows}


def make_markdown_index_readme(
    output_dir: Path, run_id: str, source_commit: str, pyutils_version: str
) -> None:
    text = "\n".join(
        [
            "# Balanced Greedy recovery",
            "",
            f"- Original run: `{run_id}`",
            f"- Original source commit: `{source_commit}`",
            f"- Official package: `cgshop2027-pyutils {pyutils_version}`",
            "- Scope: LIGHT and MEDIUM only; original solver outputs were reused and no solver was rerun.",
            "- Official validation status is separate from provenance trust and optimality proof.",
            "- A `TRUSTED_BG_PASS` record passed input/solution integrity, identity, sidecar/config provenance, and official feasibility validation.",
            "- Heuristic solutions are feasible-not-proven; no optimality claim is made.",
            "",
            "See `summary.json`, `combined-recovery-results.tsv`, and `figures/INDEX.md`.",
            "",
        ]
    )
    atomic_text(output_dir / "README.md", text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--limit-per-tier", type=int, default=0, help=argparse.SUPPRESS)
    args = parser.parse_args()
    run_dir = args.run_dir.resolve()
    if not run_dir.is_dir():
        parser.error(f"campaign run directory not found: {run_dir}")
    manifest_path = run_dir / "manifest" / "instances.json"
    if not manifest_path.is_file():
        parser.error(f"original campaign manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_run_id = "balanced-greedy-tiered-20261205T062228Z"
    if manifest.get("run_id") != expected_run_id:
        parser.error(f"unexpected original run ID: {manifest.get('run_id')!r}")
    if manifest.get("pyutils_version") != importlib.metadata.version(
        "cgshop2027-pyutils"
    ):
        parser.error("installed cgshop2027-pyutils version differs from run manifest")
    if not args.output_dir:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        output_dir = run_dir / f"recovery-validation-{stamp}"
        suffix = 1
        while output_dir.exists():
            output_dir = run_dir / f"recovery-validation-{stamp}-{suffix}"
            suffix += 1
    else:
        output_dir = args.output_dir.resolve()
    resumed, prior_manifest = prepare_output(output_dir, run_dir)
    if prior_manifest is not None:
        original_hashes = {
            "original_run_manifest_sha256": sha256(manifest_path),
            "original_light_results_sha256": sha256(
                run_dir / "tiers" / "LIGHT" / "results.tsv"
            ),
            "original_medium_results_sha256": sha256(
                run_dir / "tiers" / "MEDIUM" / "results.tsv"
            ),
        }
        for field, actual in original_hashes.items():
            if prior_manifest.get(field) != actual:
                parser.error(
                    f"original campaign artifact changed since recovery started: {field}"
                )
    start_time = (prior_manifest or {}).get("started_at", utc_now())
    source_commit = manifest.get("source_commit")
    try:
        head = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True
        ).strip()
        git_status = subprocess.check_output(
            ["git", "-C", str(ROOT), "status", "--short", "--branch"], text=True
        ).strip()
    except (OSError, subprocess.SubprocessError) as error:
        head = None
        git_status = f"unavailable: {type(error).__name__}: {error}"
    version = importlib.metadata.version("cgshop2027-pyutils")
    recovery_manifest = prior_manifest or {
        "recovery_script_version": RECOVERY_VERSION,
        "recovery_script_sha256": sha256(Path(__file__)),
        "original_run_id": manifest["run_id"],
        "original_source_commit": source_commit,
        "current_local_head": head,
        "current_git_status": git_status,
        "original_run_manifest_sha256": sha256(manifest_path),
        "original_light_results_sha256": sha256(
            run_dir / "tiers" / "LIGHT" / "results.tsv"
        ),
        "original_medium_results_sha256": sha256(
            run_dir / "tiers" / "MEDIUM" / "results.tsv"
        ),
        "python_executable": sys.executable,
        "python_version": sys.version,
        "cgshop2027_pyutils_version": version,
        "started_at": start_time,
        "finished_at": None,
        "scope": {"tiers": list(TIERS), "instance_count": 166},
        "execution_policy": {
            "validation_concurrency": 1,
            "figure_concurrency": 1,
            "solver_rerun": False,
            "original_artifacts_modified": False,
            "heavy_tier_modified": False,
        },
        "examined_input_sha256": {},
        "examined_solution_sha256": {},
    }
    if not resumed:
        atomic_json(output_dir / "recovery-manifest.json", recovery_manifest)
    all_records: list[dict[str, Any]] = []
    counts_by_tier: dict[str, dict[str, Any]] = {}
    for tier in TIERS:
        tier_manifest = [
            row for row in manifest["instances"] if row.get("tier") == tier
        ]
        source_rows = load_source_records(run_dir, tier)
        records: list[dict[str, Any]] = []
        for index, manifest_row in enumerate(tier_manifest):
            if args.limit_per_tier and index >= args.limit_per_tier:
                break
            uid = manifest_row["instance_uid"]
            source_row = source_rows.get(uid)
            stem = f"{safe_uid(uid)}-{str(manifest_row['sha256']).lower()}"
            solution_path = (
                run_dir / "tiers" / tier / "solutions" / f"{stem}.solution.json"
            )
            record_path = output_dir / "records" / tier / f"{safe_uid(uid)}.json"
            expected_fingerprint = expected_source_fingerprint(
                manifest_row, source_row, solution_path
            )
            record = record_is_resumable(record_path, expected_fingerprint)
            if record is None:
                record = process_instance(
                    tier,
                    manifest_row,
                    source_row,
                    run_dir,
                    output_dir,
                    version,
                )
                atomic_json(record_path, record)
            records.append(record)
            all_records.append(record)
            recovery_manifest["examined_input_sha256"][uid] = record.get(
                "input_sha256_actual"
            )
            recovery_manifest["examined_solution_sha256"][uid] = record.get(
                "solution_sha256_actual"
            )
            atomic_json(output_dir / "recovery-manifest.json", recovery_manifest)
            atomic_json(
                output_dir / "progress.json",
                {
                    "state": "RUNNING",
                    "resumed": resumed,
                    "processed_count": len(all_records),
                    "expected_count": (
                        sum(
                            min(
                                len([r for r in manifest["instances"] if r.get("tier") == t]),
                                args.limit_per_tier or 10**9,
                            )
                            for t in TIERS
                        )
                    ),
                    "last_completed_instance_uid": uid,
                    "updated_at": utc_now(),
                },
            )
        summary = summarize_records(records, len(tier_manifest))
        counts_by_tier[tier] = summary
        atomic_json(output_dir / "tiers" / tier / "summary.json", summary)
        write_tsv(output_dir / "tiers" / tier / "recovery-results.tsv", records)
    combined_summary = summarize_records(
        all_records,
        sum(
            min(
                len([r for r in manifest["instances"] if r.get("tier") == tier]),
                args.limit_per_tier or 10**9,
            )
            for tier in TIERS
        ),
    )
    combined_summary["tiers"] = counts_by_tier
    combined_summary["original_run_id"] = manifest["run_id"]
    combined_summary["source_commit"] = source_commit
    combined_summary["current_local_head"] = head
    combined_summary["pyutils_version"] = version
    combined_summary["solver_rerun"] = False
    atomic_json(output_dir / "summary.json", combined_summary)
    atomic_json(output_dir / "reports" / "figure-generation-summary.json", {
        "expected_instance_count": len(all_records),
        "officially_valid_and_trusted_count": sum(
            record["trusted_balanced_greedy_status"] == "TRUSTED_BG_PASS"
            for record in all_records
        ),
        "figure_generated_count": sum(
            record["figure_status"] == "FIGURE_GENERATED"
            for record in all_records
        ),
        "figure_failed_count": sum(
            record["figure_status"] == "FIGURE_FAILED"
            for record in all_records
        ),
        "figure_deferred_count": sum(
            record["figure_status"] == "FIGURE_DEFERRED"
            for record in all_records
        ),
        "records": [
            {
                "instance_uid": record["instance_uid"],
                "figure_status": record["figure_status"],
                "pdf_path": record.get("pdf_path"),
                "png_path": record.get("png_path"),
                "figure_error": record.get("figure_error"),
            }
            for record in all_records
        ],
    })
    atomic_text(
        output_dir / "reports" / "figure-generation-summary.md",
        "# Figure generation summary\n\n"
        f"- Records processed: {len(all_records)}\n"
        f"- Generated: {combined_summary['status_counts']['figure_status'].get('FIGURE_GENERATED', 0)}\n"
        f"- Failed: {combined_summary['status_counts']['figure_status'].get('FIGURE_FAILED', 0)}\n"
        f"- Deferred: {combined_summary['status_counts']['figure_status'].get('FIGURE_DEFERRED', 0)}\n",
    )
    write_tsv(output_dir / "combined-recovery-results.tsv", all_records)
    write_figure_index(output_dir, all_records)
    make_markdown_index_readme(
        output_dir, manifest["run_id"], source_commit, version
    )
    recovery_manifest["finished_at"] = utc_now()
    recovery_manifest["records_processed"] = len(all_records)
    recovery_manifest["recovery_output_directory"] = str(output_dir)
    recovery_manifest["finalized_by_script_sha256"] = sha256(Path(__file__))
    atomic_json(output_dir / "recovery-manifest.json", recovery_manifest)
    atomic_json(
        output_dir / "progress.json",
        {
            "state": "COMPLETE",
            "resumed": resumed,
            "processed_count": len(all_records),
            "expected_count": combined_summary["expected_instance_count"],
            "finished_at": recovery_manifest["finished_at"],
        },
    )
    atomic_text(
        output_dir / "summary.md", render_summary_markdown(combined_summary)
    )
    pdf_count = combined_summary["figure_pdf_count"]
    generated_count = sum(
        record.get("figure_status") == "FIGURE_GENERATED" for record in all_records
    )
    if pdf_count != generated_count:
        raise RuntimeError(
            f"final figure audit mismatch: {pdf_count} nonempty PDFs for "
            f"{generated_count} generated figures"
        )
    print(
        json.dumps(
            {
                "output_dir": str(output_dir),
                "processed": len(all_records),
                "resumed": resumed,
                "status_counts": combined_summary["status_counts"],
                "pdf_count": pdf_count,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
