#!/usr/bin/env python3
"""Opt-in native Rooted-Flow pipeline with mandatory Python normalization."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Iterable

from cgshop2027_pyutils.grid import rasterize, rasterize_ring
from cgshop2027_pyutils.io import read_instance

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.rooted_flow import (  # noqa: E402
    NormalizationPolicy,
    RootedFlowInstance,
    accepted_assignment_document,
    build_general_integer,
    normalize_assignment,
)


EXIT_STAGE = {
    "input": 10,
    "solve": 11,
    "normalization": 12,
    "handoff": 13,
    "decoding": 14,
    "serialization": 14,
    "official_verifier": 15,
    "publication": 16,
    "reference_model": 17,
}


class PipelineError(RuntimeError):
    def __init__(self, stage: str, diagnostic: str, exit_status: int | None = None):
        super().__init__(diagnostic)
        self.stage = stage
        self.diagnostic = diagnostic
        self.exit_status = exit_status


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_command(
    argv: list[str],
    stage: str,
    timeout_seconds: float | None = None,
) -> subprocess.CompletedProcess[str]:
    try:
        completed = subprocess.run(
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as error:
        raise PipelineError(
            stage,
            f"process timed out after {timeout_seconds:g} seconds",
            124,
        ) from error
    except OSError as error:
        raise PipelineError(stage, f"could not start process: {error}", 127) from error
    return completed


def require_output_file(path: Path, stage: str) -> None:
    if not path.is_file():
        raise PipelineError(stage, f"required output file was not created: {path}")


def parse_json_object_file(path: Path, stage: str, source: str) -> dict:
    try:
        with path.open(encoding="utf-8") as source_file:
            value = json.load(source_file)
    except (OSError, json.JSONDecodeError) as error:
        raise PipelineError(
            stage,
            f"{source} did not contain valid JSON: {error}",
        ) from error
    if not isinstance(value, dict):
        raise PipelineError(stage, f"{source} is not a JSON object")
    return value


def build_python_instance_context(
    instance_path: Path,
) -> tuple[object, RootedFlowInstance]:
    raw = instance_path.read_bytes()
    try:
        official = read_instance(io.BytesIO(raw))
    except Exception as error:
        raise PipelineError("input", f"Python official-input compatibility parse failed: {error}") from error

    targets = frozenset(rasterize(official.region_to_cover).cells())
    cx = int(official.cutter_center[0])
    cy = int(official.cutter_center[1])
    offsets = frozenset(
        rasterize_ring(official.cutter).translated(-cx, -cy).cells()
    )
    instance = RootedFlowInstance(
        instance_identity=official.instance_uid,
        source_sha256=sha256_bytes(raw),
        robots=official.number_of_cutters,
        target_cells=targets,
        cutter_offsets=offsets,
    )
    return official, instance


def native_solver_default() -> Path:
    candidates = [
        ROOT / "build" / "bin" / "scip_p1b_solver",
        ROOT / "bin" / "scip_p1b_solver",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise PipelineError(
        "solve",
        "native SCIP solver was not found; pass --native-solver explicitly",
    )


def append_stage(
    rows: list[dict],
    run_id: str,
    stage: str,
    input_artifact: str,
    output_artifact: str,
    status: str,
    start_ns: int,
    exit_status: int,
    input_hash: str,
    output_hash: str,
    model_fingerprint: str,
    instance_identity: str,
    diagnostic: str,
) -> None:
    rows.append(
        {
            "run_id": run_id,
            "stage": stage,
            "input_artifact": input_artifact,
            "output_artifact": output_artifact,
            "status": status,
            "start_time": time.strftime(
                "%Y-%m-%dT%H:%M:%SZ",
                time.gmtime(),
            ),
            "duration_ms": max(0, round((time.monotonic_ns() - start_ns) / 1_000_000)),
            "exit_status": exit_status,
            "input_hash": input_hash,
            "output_hash": output_hash,
            "model_fingerprint": model_fingerprint,
            "instance_identity": instance_identity,
            "diagnostic": diagnostic,
        }
    )


def resolve_native_solver(argument: str | None) -> Path:
    if argument:
        solver = Path(argument).expanduser()
    else:
        environment = os.environ.get("CGSHOP_NATIVE_SCIP_SOLVER")
        solver = Path(environment).expanduser() if environment else native_solver_default()
    if not solver.is_file():
        raise PipelineError("solve", f"native SCIP solver does not exist: {solver}")
    if not solver.is_absolute():
        solver = (ROOT / solver).resolve()
    return solver


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the opt-in native C++ Rooted-Flow pipeline.",
    )
    parser.add_argument("--instance", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--work-dir")
    parser.add_argument("--native-solver")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--time-limit", type=float)
    parser.add_argument("--node-limit", type=int)
    parser.add_argument("--solver-process-timeout", type=float, default=30.0)
    parser.add_argument("--verifier-process-timeout", type=float, default=30.0)
    verification = parser.add_mutually_exclusive_group()
    verification.add_argument("--verify", dest="verify", action="store_true",
                              help="verify staged solution with the official verifier")
    verification.add_argument("--no-verify", dest="verify", action="store_false",
                              help="stage and publish without official verification")
    parser.set_defaults(verify=True)
    parser.add_argument("--run-id")
    args = parser.parse_args(list(argv) if argv is not None else None)

    instance_path = Path(args.instance).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    run_id = args.run_id or f"p4-4-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}-{uuid.uuid4().hex[:8]}"
    stage_rows: list[dict] = []
    model_fingerprint = "N/A"
    instance_identity = "N/A"
    run_document: dict = {
        "run_id": run_id,
        "final_status": "BLOCKED",
        "input_identifier": "N/A",
        "raw_input_digest": "N/A",
        "canonical_instance_identity": "N/A",
        "p1b_formulation_identifier": "general_integer",
        "model_fingerprint": "N/A",
        "variable_count": "N/A",
        "constraint_count": "N/A",
        "nonzero_count": "N/A",
        "scip_version": "N/A",
        "solver_parameter_snapshot": {
            "threads": args.threads,
            "time_limit": args.time_limit,
            "node_limit": args.node_limit,
        },
        "solver_status": "N/A",
        "incumbent_objective": "N/A",
        "best_bound": "N/A",
        "gap": "N/A",
        "node_count": "N/A",
        "normalization_status": "N/A",
        "accepted_assignment_handoff_status": "N/A",
        "decoder_status": "N/A",
        "serializer_status": "N/A",
        "official_verifier_status": "N/A",
        "final_publication_status": "N/A",
        "final_solution_digest": "N/A",
    }

    try:
        if args.threads < 1:
            raise PipelineError("solve", "--threads must be at least one")
        if args.time_limit is not None and args.time_limit < 0:
            raise PipelineError("solve", "--time-limit must be nonnegative")
        if args.node_limit is not None and args.node_limit < 0:
            raise PipelineError("solve", "--node-limit must be nonnegative")
        if args.solver_process_timeout <= 0:
            raise PipelineError("solve", "--solver-process-timeout must be positive")
        if args.verifier_process_timeout <= 0:
            raise PipelineError("official_verifier", "--verifier-process-timeout must be positive")
        if not instance_path.is_file():
            raise PipelineError("input", f"official input is not accessible: {instance_path}")

        if args.work_dir:
            work_root = Path(args.work_dir).expanduser().resolve()
            work_root.mkdir(parents=True, exist_ok=True)
            run_dir = work_root / run_id
            try:
                run_dir.mkdir(parents=True, exist_ok=False)
            except OSError as error:
                raise PipelineError(
                    "input",
                    f"could not create isolated run directory {run_dir}: {error}",
                ) from error
        else:
            work_root = Path(tempfile.mkdtemp(prefix="cgshop-p4-4-"))
            run_dir = work_root / run_id
            run_dir.mkdir(parents=True)

        run_document["work_directory"] = str(run_dir)
        run_document["raw_input_digest"] = sha256_file(instance_path)
        run_document["input_identifier"] = instance_path.name
        input_copy = run_dir / "original-official-input.json"
        shutil.copy2(instance_path, input_copy)

        start = time.monotonic_ns()
        try:
            official, rooted_instance = build_python_instance_context(instance_path)
        except PipelineError:
            raise
        except Exception as error:
            raise PipelineError("input", f"native/Python input preparation failed: {error}") from error
        instance_identity = rooted_instance.instance_identity
        run_document["canonical_instance_identity"] = instance_identity
        run_document["input_identifier"] = official.instance_uid or instance_path.name
        append_stage(
            stage_rows, run_id, "input_acquisition",
            str(instance_path), str(input_copy),
            "PASS", start, 0, run_document["raw_input_digest"],
            run_document["raw_input_digest"], "N/A", instance_identity,
            "original official input read and Python compatibility instance constructed",
        )

        native_solver = resolve_native_solver(args.native_solver)
        solve_argv = [
            str(native_solver),
            "--official-input",
            str(instance_path),
            "--threads",
            str(args.threads),
        ]
        if args.time_limit is not None:
            solve_argv.extend(["--time-limit", str(args.time_limit)])
        if args.node_limit is not None:
            solve_argv.extend(["--node-limit", str(args.node_limit)])

        start = time.monotonic_ns()
        solve_result = run_command(
            solve_argv,
            "solve",
            args.solver_process_timeout,
        )
        solve_json_path = run_dir / "raw-solver-result.json"
        solve_stderr_path = run_dir / "native-solver.stderr.txt"
        solve_stdout_path = run_dir / "native-solver.stdout.txt"
        solve_stdout_path.write_text(solve_result.stdout, encoding="utf-8")
        solve_stderr_path.write_text(solve_result.stderr, encoding="utf-8")
        solve_exit_status = solve_result.returncode
        solve_error = solve_result.stderr.strip()
        solve_result.stdout = ""
        solve_result.stderr = ""
        if solve_exit_status != 0:
            append_stage(stage_rows, run_id, "native_solve", str(instance_path),
                         str(solve_json_path), "FAIL", start,
                         solve_exit_status, run_document["raw_input_digest"],
                         "", "N/A", instance_identity,
                         solve_error or "native solver failed")
            raise PipelineError("solve", "native SCIP solver failed", solve_exit_status)
        del solve_error
        try:
            with solve_stdout_path.open(encoding="utf-8") as solve_stdout_file:
                solve = json.load(solve_stdout_file)
        except (OSError, json.JSONDecodeError) as error:
            raise PipelineError(
                "solve",
                f"native solver stdout did not contain valid JSON: {error}",
            ) from error
        if not isinstance(solve, dict):
            raise PipelineError("solve", "native solver stdout is not a JSON object")
        with solve_json_path.open("w", encoding="utf-8") as solve_json_file:
            json.dump(
                solve,
                solve_json_file,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            )
            solve_json_file.write("\n")
        model_fingerprint = str(solve.get("model_fingerprint", "N/A"))
        run_document["model_fingerprint"] = model_fingerprint
        run_document["variable_count"] = solve.get("variable_count", "N/A")
        run_document["constraint_count"] = solve.get("constraint_count", "N/A")
        run_document["nonzero_count"] = solve.get("nonzero_count", "N/A")
        run_document["solver_status"] = solve.get("termination", solve.get("status", "N/A"))
        run_document["incumbent_objective"] = solve.get("primal_objective", "N/A")
        run_document["best_bound"] = solve.get("dual_bound", "N/A")
        run_document["gap"] = solve.get("relative_gap", "N/A")
        run_document["node_count"] = solve.get("node_count", "N/A")
        run_document["scip_version"] = "10.1.0"
        run_document["scip_library_path"] = solve.get("library_path", "N/A")
        append_stage(stage_rows, run_id, "native_solve", str(instance_path),
                     str(solve_json_path), "PASS", start, solve_exit_status,
                     run_document["raw_input_digest"], sha256_file(solve_json_path),
                     model_fingerprint, instance_identity,
                     f"termination={solve.get('termination')}; status={solve.get('status')}")

        if solve.get("termination") in {"solver_error", "unknown"} or solve.get("errors"):
            raise PipelineError("solve", "native SCIP reported a solver error")
        if not solve.get("incumbent_exists"):
            raise PipelineError("solve", "native SCIP returned no incumbent")
        raw_values = solve.get("raw_values")
        if not isinstance(raw_values, dict):
            raise PipelineError("solve", "native SCIP result lacks a complete raw_values mapping")

        solver_objective = solve.get("primal_objective")
        solver_feasibility_tolerance = float(
            solve["primal_feasibility_tolerance"]
        )
        del solve_result, solve

        model_start = time.monotonic_ns()
        try:
            model = build_general_integer(rooted_instance)
        except Exception as error:
            append_stage(
                stage_rows,
                run_id,
                "python_reference_model",
                str(instance_path),
                "in-memory-reference-model",
                "FAIL",
                model_start,
                0,
                run_document["raw_input_digest"],
                "",
                model_fingerprint,
                instance_identity,
                str(error),
            )
            raise PipelineError(
                "reference_model",
                f"Python General-Integer reference model construction failed: {error}",
            ) from error
        append_stage(
            stage_rows,
            run_id,
            "python_reference_model",
            str(instance_path),
            "in-memory-reference-model",
            "PASS",
            model_start,
            0,
            run_document["raw_input_digest"],
            "",
            model_fingerprint,
            instance_identity,
            "reference model built after successful native solve",
        )
        del official, rooted_instance

        start = time.monotonic_ns()
        policy = NormalizationPolicy(
            solver_feasibility_tolerance=solver_feasibility_tolerance,
        )
        normalized = normalize_assignment(
            model,
            raw_values,
            solver_objective=solver_objective,
            policy=policy,
        )
        normalization_path = run_dir / "normalization-result.json"
        normalization_path.write_text(
            json.dumps(
                {
                    "status": normalized.status,
                    "objective_value": normalized.objective_value,
                    "errors": list(normalized.errors),
                    "policy": {
                        "integrality_tolerance": policy.integrality_tolerance,
                        "bound_tolerance": policy.bound_tolerance,
                        "solver_feasibility_tolerance": policy.solver_feasibility_tolerance,
                        "objective_tolerance": policy.objective_tolerance,
                    },
                },
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ) + "\n",
            encoding="utf-8",
        )
        run_document["normalization_status"] = normalized.status
        if normalized.status != "ACCEPTED":
            append_stage(stage_rows, run_id, "python_normalization",
                         str(solve_json_path), str(normalization_path),
                         "FAIL", start, 0, sha256_file(solve_json_path),
                         sha256_file(normalization_path), model_fingerprint,
                         instance_identity, "; ".join(normalized.errors))
            raise PipelineError(
                "normalization",
                f"assignment normalization {normalized.status}: "
                + "; ".join(normalized.errors),
            )
        append_stage(stage_rows, run_id, "python_normalization",
                     str(solve_json_path), str(normalization_path),
                     "PASS", start, 0, sha256_file(solve_json_path),
                     sha256_file(normalization_path), model_fingerprint,
                     instance_identity, "mandatory Python normalize_assignment accepted")

        start = time.monotonic_ns()
        try:
            handoff = accepted_assignment_document(
                model,
                normalized,
                policy,
                model_fingerprint,
            )
        except Exception as error:
            raise PipelineError("handoff", f"accepted handoff creation failed: {error}") from error
        handoff_path = run_dir / "accepted-assignment.json"
        with handoff_path.open("w", encoding="utf-8") as handoff_file:
            json.dump(
                handoff,
                handoff_file,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            )
            handoff_file.write("\n")
        run_document["accepted_assignment_handoff_status"] = "PASS"
        normalization_status = normalized.status
        handoff_digest = sha256_file(handoff_path)
        append_stage(stage_rows, run_id, "accepted_handoff",
                     str(normalization_path), str(handoff_path),
                     "PASS", start, 0, sha256_file(normalization_path),
                     handoff_digest, model_fingerprint,
                     instance_identity, "provenance-bearing handoff created")

        del model, normalized, raw_values, handoff, policy

        staged_path = run_dir / "staged-native-solution.json"
        start = time.monotonic_ns()
        decode_argv = [
            str(native_solver),
            "--official-input",
            str(instance_path),
            "--accepted-assignment",
            str(handoff_path),
            "--output",
            str(staged_path),
        ]
        decode_result = run_command(
            decode_argv,
            "decoding",
            args.solver_process_timeout,
        )
        decode_stdout_path = run_dir / "native-decoder.stdout.txt"
        decode_stderr_path = run_dir / "native-decoder.stderr.txt"
        decode_stdout_path.write_text(decode_result.stdout, encoding="utf-8")
        decode_stderr_path.write_text(decode_result.stderr, encoding="utf-8")
        decode_exit_status = decode_result.returncode
        decode_error = decode_result.stderr.strip()
        decode_result.stdout = ""
        decode_result.stderr = ""
        if decode_exit_status != 0:
            append_stage(stage_rows, run_id, "native_decode_and_serialize",
                         str(handoff_path), str(staged_path), "FAIL",
                         start, decode_exit_status,
                         sha256_file(handoff_path), "", model_fingerprint,
                         instance_identity,
                         decode_error or "native decoding/serialization failed")
            raise PipelineError(
                "decoding",
                "native handoff validation, decoding, or serialization failed",
                decode_exit_status,
            )
        del decode_error
        require_output_file(staged_path, "serialization")
        decoder = parse_json_object_file(
            decode_stdout_path,
            "decoding",
            "native decoder stdout",
        )
        run_document["decoder_status"] = decoder.get("status", "N/A")
        run_document["serializer_status"] = "PASS"
        append_stage(stage_rows, run_id, "native_decode_and_serialize",
                     str(handoff_path), str(staged_path), "PASS",
                     start, decode_exit_status, sha256_file(handoff_path),
                     sha256_file(staged_path), model_fingerprint,
                     instance_identity, "native decoder and serializer completed")
        del decoder, decode_result

        if args.verify:
            verifier_argv = [
                sys.executable,
                str(ROOT / "scripts" / "validate.py"),
                str(instance_path),
                str(staged_path),
            ]
            start = time.monotonic_ns()
            verifier = run_command(
                verifier_argv,
                "official_verifier",
                args.verifier_process_timeout,
            )
            verifier_log = run_dir / "official-verifier.txt"
            verifier_log.write_text(
                "command=" + json.dumps(verifier_argv) + "\n"
                "stdout:\n" + verifier.stdout + "\n"
                "stderr:\n" + verifier.stderr,
                encoding="utf-8",
            )
            if verifier.returncode != 0:
                append_stage(stage_rows, run_id, "official_verifier",
                             str(staged_path), str(verifier_log),
                             "FAIL", start, verifier.returncode,
                             sha256_file(staged_path), sha256_file(verifier_log),
                             model_fingerprint, instance_identity,
                             verifier.stderr.strip() or "official verifier rejected staged solution")
                run_document["official_verifier_status"] = "REJECTED"
                raise PipelineError(
                    "official_verifier",
                    "existing official verifier rejected the staged solution",
                    verifier.returncode,
                )
            run_document["official_verifier_status"] = "VALID"
            append_stage(stage_rows, run_id, "official_verifier",
                         str(staged_path), str(verifier_log),
                         "PASS", start, verifier.returncode,
                         sha256_file(staged_path), sha256_file(verifier_log),
                         model_fingerprint, instance_identity,
                         "official verifier accepted staged solution")
            del verifier
        else:
            run_document["official_verifier_status"] = "NOT_REQUESTED"

        start = time.monotonic_ns()
        if output_path.exists():
            append_stage(stage_rows, run_id, "final_publication",
                         str(staged_path), str(output_path),
                         "FAIL", start, 17, sha256_file(staged_path),
                         sha256_file(output_path), model_fingerprint,
                         instance_identity, "existing output file refused")
            raise PipelineError(
                "publication",
                f"output collision: refusing to overwrite existing file {output_path}",
                17,
            )
        publish_result = run_command(
            [
                str(native_solver),
                "--official-input",
                str(instance_path),
                "--accepted-assignment",
                str(handoff_path),
                "--output",
                str(output_path),
            ],
            "publication",
            args.solver_process_timeout,
        )
        publish_stdout = run_dir / "native-final-publication.stdout.txt"
        publish_stderr = run_dir / "native-final-publication.stderr.txt"
        publish_stdout.write_text(publish_result.stdout, encoding="utf-8")
        publish_stderr.write_text(publish_result.stderr, encoding="utf-8")
        publish_exit_status = publish_result.returncode
        publish_error = publish_result.stderr.strip()
        publish_result.stdout = ""
        publish_result.stderr = ""
        if publish_exit_status != 0:
            append_stage(stage_rows, run_id, "final_publication",
                         str(staged_path), str(output_path),
                         "FAIL", start, publish_exit_status,
                         sha256_file(staged_path), "", model_fingerprint,
                         instance_identity,
                         publish_error or "native no-overwrite publication failed")
            raise PipelineError(
                "publication",
                "native no-overwrite final publication failed",
                publish_exit_status,
            )
        require_output_file(output_path, "publication")
        del publish_result
        del publish_error
        if sha256_file(output_path) != sha256_file(staged_path):
            append_stage(stage_rows, run_id, "final_publication",
                         str(staged_path), str(output_path),
                         "FAIL", start, 18, sha256_file(staged_path),
                         sha256_file(output_path), model_fingerprint,
                         instance_identity, "published solution differs from verified staged solution")
            raise PipelineError(
                "publication",
                "published solution differs byte-for-byte from verified staged solution",
                18,
            )
        run_document["final_solution_digest"] = sha256_file(output_path)
        run_document["final_publication_status"] = "PASS"
        append_stage(stage_rows, run_id, "final_publication",
                     str(staged_path), str(output_path),
                     "PASS", start, publish_exit_status,
                     sha256_file(staged_path), sha256_file(output_path),
                     model_fingerprint, instance_identity,
                     "native no-overwrite publication preserved staged and final bytes")

        if args.verify:
            final_verifier_start = time.monotonic_ns()
            final_verifier = run_command(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "validate.py"),
                    str(instance_path),
                    str(output_path),
                ],
                "official_verifier",
                args.verifier_process_timeout,
            )
            final_verifier_log = run_dir / "official-verifier-final.txt"
            final_verifier_log.write_text(
                "stdout:\n" + final_verifier.stdout + "\n"
                "stderr:\n" + final_verifier.stderr,
                encoding="utf-8",
            )
            if final_verifier.returncode != 0:
                run_document["official_verifier_status"] = "REJECTED_FINAL"
                raise PipelineError(
                    "official_verifier",
                    "existing official verifier rejected published solution",
                    final_verifier.returncode,
                )
            append_stage(stage_rows, run_id, "official_verifier_final",
                         str(output_path), str(final_verifier_log),
                         "PASS", final_verifier_start, final_verifier.returncode,
                         sha256_file(output_path), sha256_file(final_verifier_log),
                         model_fingerprint, instance_identity,
                         "official verifier accepted final solution")
            del final_verifier

        run_document["final_status"] = "PASS"
        (run_dir / "pipeline_stage_results.csv").write_text(
            "".join([]), encoding="utf-8"
        )
        with (run_dir / "pipeline_stage_results.csv").open(
            "w", newline="", encoding="utf-8"
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=[
                    "run_id", "stage", "input_artifact", "output_artifact",
                    "status", "start_time", "duration_ms", "exit_status",
                    "input_hash", "output_hash", "model_fingerprint",
                    "instance_identity", "diagnostic",
                ],
            )
            writer.writeheader()
            writer.writerows(stage_rows)
        (run_dir / "end_to_end_run.json").write_text(
            json.dumps(run_document, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n",
            encoding="utf-8",
        )
        print(json.dumps({
            "status": "PASS",
            "run_id": run_id,
            "work_directory": str(run_dir),
            "official_output": str(output_path),
            "model_fingerprint": model_fingerprint,
            "instance_identity": instance_identity,
            "normalization_status": normalization_status,
            "official_verifier_status": run_document["official_verifier_status"],
            "final_solution_sha256": run_document["final_solution_digest"],
        }, sort_keys=True))
        return 0

    except PipelineError as error:
        run_document["final_status"] = "BLOCKED" if error.stage in {
            "input", "solve", "normalization", "handoff",
            "decoding", "serialization", "official_verifier",
            "publication",
        } else "PARTIAL"
        run_document["failure"] = {
            "stage": error.stage,
            "diagnostic": error.diagnostic,
            "exit_status": error.exit_status,
        }
        try:
            if "run_dir" in locals():
                (run_dir / "end_to_end_run.json").write_text(
                    json.dumps(run_document, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n",
                    encoding="utf-8",
                )
                with (run_dir / "pipeline_stage_results.csv").open(
                    "w", newline="", encoding="utf-8"
                ) as handle:
                    writer = csv.DictWriter(
                        handle,
                        fieldnames=[
                            "run_id", "stage", "input_artifact", "output_artifact",
                            "status", "start_time", "duration_ms", "exit_status",
                            "input_hash", "output_hash", "model_fingerprint",
                            "instance_identity", "diagnostic",
                        ],
                    )
                    writer.writeheader()
                    writer.writerows(stage_rows)
        except Exception:
            pass
        print(json.dumps({
            "status": run_document["final_status"],
            "stage": error.stage,
            "diagnostic": error.diagnostic,
            "exit_status": error.exit_status,
        }, sort_keys=True), file=sys.stderr)
        return EXIT_STAGE.get(error.stage, 20)


if __name__ == "__main__":
    raise SystemExit(main())
