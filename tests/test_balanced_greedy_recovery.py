#!/usr/bin/env python3
"""Focused tests for tiered Balanced Greedy recovery and sidecar provenance."""

from __future__ import annotations

import importlib.util
import json
import sys
import csv
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from solver_result import (  # noqa: E402
    read_solver_result,
    solver_sidecar_paths,
    validate_balanced_greedy_config,
    validate_direct_balanced_greedy_result,
)


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


campaign = load_module(
    "run_balanced_greedy_tiered_campaign_test",
    ROOT / "scripts/run_balanced_greedy_tiered_campaign.py",
)
recovery = load_module(
    "recover_balanced_greedy_tiered_test",
    ROOT / "scripts/recover_balanced_greedy_tiered.py",
)


def solver_result(solution_path: Path) -> dict:
    return {
        "schema_version": 1,
        "solver_mode": "heuristic",
        "candidate_exists": True,
        "candidate_solution_path": str(solution_path),
        "internal_validation_status": "passed",
        "official_validation_status": "not_requested",
        "solver_completion_status": "feasible_not_proven",
        "optimality_proved": False,
        "optimality_model": None,
        "optimality_objective": None,
        "algorithm_implementation": "balanced-greedy",
        "candidate_source": "balanced-greedy",
        "requested_algorithm": "balanced-greedy",
        "fallback_used": False,
        "fallback_reason": "",
        "runtime_seconds": 1.25,
        "termination_reason": "heuristic search completed",
    }


def solver_config() -> dict:
    section = {
        "solver_mode": "heuristic",
        "official_validation": False,
        "no_time_limit": True,
        "no_memory_limit": True,
        "threads_per_solver": 1,
        "algorithms": ["balanced-greedy"],
        "random_seed": 2027,
        "algorithm_parameters": {"lns_iterations": 250},
    }
    return {"requested": dict(section), "effective": dict(section)}


class RecoveryTests(unittest.TestCase):
    def test_sidecar_paths_match_solver_output_convention_and_parse(self):
        with tempfile.TemporaryDirectory() as directory:
            solution = Path(directory) / "x.solution.json"
            result_path, config_path = solver_sidecar_paths(solution)
            self.assertEqual(
                result_path, Path(f"{solution}.result.json")
            )
            self.assertEqual(
                config_path, Path(f"{solution}.config.json")
            )
            result_path.write_text(json.dumps(solver_result(solution)))
            parsed = read_solver_result(result_path)
            validate_direct_balanced_greedy_result(parsed, solution)
            self.assertTrue(validate_balanced_greedy_config(solver_config()))

    def test_missing_malformed_and_inconsistent_result_sidecars_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            solution = Path(directory) / "x.solution.json"
            result_path, _ = solver_sidecar_paths(solution)
            with self.assertRaisesRegex(ValueError, "cannot read solver result"):
                read_solver_result(result_path)
            result_path.write_text("{bad json")
            with self.assertRaisesRegex(ValueError, "cannot read solver result"):
                read_solver_result(result_path)
            result_path.write_text(json.dumps(solver_result(solution)))
            report = read_solver_result(result_path)
            with self.assertRaisesRegex(ValueError, "does not match"):
                validate_direct_balanced_greedy_result(
                    report, Path(directory) / "other.solution.json"
                )
            bad = solver_result(solution)
            bad["fallback_used"] = True
            result_path.write_text(json.dumps(bad))
            with self.assertRaisesRegex(ValueError, "fallback_used"):
                validate_direct_balanced_greedy_result(
                    read_solver_result(result_path), solution
                )

    def test_config_provenance_rejects_missing_or_inconsistent_settings(self):
        with self.assertRaisesRegex(ValueError, "requested and effective objects"):
            validate_balanced_greedy_config({"requested": None, "effective": {}})
        config = solver_config()
        config["effective"]["official_validation"] = True
        with self.assertRaisesRegex(ValueError, "effective.official_validation"):
            validate_balanced_greedy_config(config)

    def test_hash_uid_and_cutter_mismatches_are_independent(self):
        self.assertEqual(recovery.integrity_status(["abc", "abc"], "def"), "FAIL")
        status = recovery.uid_and_cutter_status(
            "expected", "wrong", "expected", 2, 1
        )
        self.assertEqual(status["uid_status"], "UID_MISMATCH")
        self.assertEqual(status["cutter_count_status"], "CUTTER_COUNT_MISMATCH")

    def test_official_validation_failure_blocks_figure_eligibility(self):
        record = {
            "input_integrity_status": "INPUT_INTEGRITY_PASS",
            "solution_integrity_status": "SOLUTION_INTEGRITY_PASS",
            "solution_parse_status": "SOLUTION_PARSE_PASS",
            "uid_status": "UID_MATCH",
            "cutter_count_status": "CUTTER_COUNT_MATCH",
            "provenance_status": "PROVENANCE_PASS",
            "official_validation_status": "OFFICIAL_VALIDATION_FAIL",
        }
        self.assertFalse(recovery.figure_eligibility(record))
        record["official_validation_status"] = "OFFICIAL_VALIDATION_PASS"
        self.assertTrue(recovery.figure_eligibility(record))

    def test_figure_failure_does_not_change_official_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            record = {
                "instance_uid": "fixture",
                "solution_sha256_actual": "a" * 64,
                "input_sha256_actual": "b" * 64,
                "route_lengths": [10],
                "makespan": 10,
                "official_validation_status": "OFFICIAL_VALIDATION_PASS",
            }
            with patch(
                "cgshop2027_pyutils.visualize.create_solution_plot",
                side_effect=RuntimeError("synthetic renderer failure"),
            ):
                result = recovery.generate_figure(
                    Path(directory), record, object(), object(), "0.2.0"
                )
            self.assertEqual(result["figure_status"], "FIGURE_FAILED")
            self.assertEqual(
                record["official_validation_status"], "OFFICIAL_VALIDATION_PASS"
            )

    def test_existing_recovery_record_resumes_only_for_same_source_hashes(self):
        with tempfile.TemporaryDirectory() as directory:
            record_path = Path(directory) / "record.json"
            fingerprint = {"input": "a" * 64, "solution": "b" * 64}
            record_path.write_text(json.dumps({
                "record_version": recovery.RECOVERY_VERSION,
                "source_fingerprint": fingerprint,
                "recovery_completed_at": "2026-01-01T00:00:00Z",
            }))
            self.assertIsNotNone(
                recovery.record_is_resumable(record_path, fingerprint)
            )
            self.assertIsNone(
                recovery.record_is_resumable(
                    record_path, {"input": "changed", "solution": "b" * 64}
                )
            )

    def test_runner_reuses_sidecars_beside_solution_without_overwriting(self):
        with tempfile.TemporaryDirectory() as directory:
            run_dir = Path(directory)
            tier_dir = run_dir / "tiers" / "LIGHT"
            solution_dir = tier_dir / "solutions"
            solution_dir.mkdir(parents=True)
            uid = "fixture"
            input_hash = "0" * 64
            solution_path = solution_dir / f"{uid}-{input_hash}.solution.json"
            solution_path.write_text("{}")
            result_path, config_path = solver_sidecar_paths(solution_path)
            result_path.write_text(json.dumps(solver_result(solution_path)))
            config_path.write_text(json.dumps(solver_config()))
            original_bytes = {
                path: path.read_bytes()
                for path in (solution_path, result_path, config_path)
            }

            class Parsed:
                instance_uid = uid
                tours = [type("Tour", (), {"length": 10})()]
                max_tour_length = 10

            instance = type("Instance", (), {"instance_uid": uid})()
            with (
                patch.object(campaign, "sha256", return_value=input_hash),
                patch.object(
                    campaign,
                    "load_pyutils",
                    return_value=(
                        lambda _path: instance,
                        lambda _path: Parsed(),
                        lambda _instance, _solution: [],
                        "0.2.0",
                    ),
                ),
            ):
                record = campaign.execute_one(
                    run_dir,
                    "LIGHT",
                    {
                        "run_id": "test-run",
                        "source_commit": "0" * 40,
                        "solver_executable_sha256": "1" * 64,
                        "pyutils_version": "0.2.0",
                    },
                    {
                        "instance_uid": uid,
                        "relative_source_path": "unused.instance.json",
                        "sha256": input_hash,
                        "file_bytes": "2",
                        "number_of_cutters": "1",
                    },
                    {},
                    threading.Lock(),
                )
            self.assertEqual(record["solver_status"], "SOLVER_SUCCEEDED")
            self.assertTrue(record["resume_reused"])
            self.assertEqual(record["official_validation_status"], "PASS")
            self.assertEqual(
                {path: path.read_bytes() for path in original_bytes},
                original_bytes,
            )

    def test_tier_results_tsv_preserves_per_instance_error(self):
        with tempfile.TemporaryDirectory() as directory:
            run_dir = Path(directory)
            (run_dir / "tiers" / "LIGHT").mkdir(parents=True)
            record = {
                "instance_uid": "fixture",
                "official_validation_status": "NOT_RUN",
                "solver_status": "SOLVER_FAILED",
                "figure_status": "NOT_STARTED",
                "status": "SOLVER_FAILED",
                "makespan": None,
                "route_lengths": [],
                "solver_wall_seconds": None,
                "sampled_peak_process_tree_rss_bytes": None,
                "solver_cpu_seconds": None,
                "official_validation_wall_seconds": None,
                "error": "ValueError: malformed result sidecar",
            }
            now = datetime.now(timezone.utc).isoformat()
            campaign.write_tier_summary(
                run_dir, "LIGHT", [record], 1, 1, now, now
            )
            with (run_dir / "tiers" / "LIGHT" / "results.tsv").open(
                newline="", encoding="utf-8"
            ) as stream:
                saved = next(csv.DictReader(stream, delimiter="\t"))
            self.assertEqual(saved["error"], record["error"])


if __name__ == "__main__":
    unittest.main()
