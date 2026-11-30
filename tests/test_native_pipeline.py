#!/usr/bin/env python3
"""End-to-end test for the opt-in native Rooted-Flow pipeline."""

import contextlib
import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NATIVE_SOLVER = sys.argv.pop() if len(sys.argv) > 1 else None

from scripts import native_rooted_flow_pipeline as pipeline
from tools.rooted_flow import (
    NormalizationPolicy,
    accepted_assignment_document,
    build_general_integer,
    normalize_assignment,
)
from tools.rooted_flow.graph import UnitGraph


class NativePipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not NATIVE_SOLVER:
            raise RuntimeError("native scip_p1b_solver executable argument is required")
        cls.native_solver = NATIVE_SOLVER

    def test_tiny_square_end_to_end_verified_publish(self):
        instance = ROOT / "tests/fixtures/instances/tiny-square.instance.json"
        with tempfile.TemporaryDirectory(prefix="cgshop-p4-4-test-") as directory:
            work = Path(directory)
            output = work / "final-solution.json"
            work_dir = work / "runs"
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/native_rooted_flow_pipeline.py"),
                    "--instance",
                    str(instance),
                    "--output",
                    str(output),
                    "--work-dir",
                    str(work_dir),
                    "--native-solver",
                    self.native_solver,
                    "--threads",
                    "1",
                    "--verify",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            diagnostic = json.loads(result.stdout)
            self.assertEqual(diagnostic["status"], "PASS")
            self.assertEqual(diagnostic["normalization_status"], "ACCEPTED")
            self.assertEqual(diagnostic["official_verifier_status"], "VALID")
            self.assertTrue(output.is_file())

            run_dir = Path(diagnostic["work_directory"])
            with (run_dir / "pipeline_stage_results.csv").open(
                newline="", encoding="utf-8"
            ) as stages_file:
                stages = list(csv.DictReader(stages_file))
            stage_names = [stage["stage"] for stage in stages]
            self.assertLess(
                stage_names.index("native_solve"),
                stage_names.index("python_reference_model"),
            )
            self.assertLess(
                stage_names.index("python_reference_model"),
                stage_names.index("python_normalization"),
            )
            raw_result = json.loads(
                (run_dir / "raw-solver-result.json").read_text(encoding="utf-8")
            )
            normalization = json.loads(
                (run_dir / "normalization-result.json").read_text(encoding="utf-8")
            )
            actual_handoff = json.loads(
                (run_dir / "accepted-assignment.json").read_text(encoding="utf-8")
            )
            _, rooted_instance = pipeline.build_python_instance_context(instance)
            reference_model = build_general_integer(rooted_instance)
            policy = NormalizationPolicy(
                solver_feasibility_tolerance=float(
                    raw_result["primal_feasibility_tolerance"]
                )
            )
            normalized = normalize_assignment(
                reference_model,
                raw_result["raw_values"],
                solver_objective=raw_result["primal_objective"],
                policy=policy,
            )
            expected_handoff = accepted_assignment_document(
                reference_model,
                normalized,
                policy,
                raw_result["model_fingerprint"],
            )
            self.assertEqual(normalization["status"], "ACCEPTED")
            self.assertEqual(actual_handoff, expected_handoff)
            self.assertEqual(
                json.loads((run_dir / "native-decoder.stdout.txt").read_text())["status"],
                "DECODED",
            )
            self.assertEqual(
                pipeline.sha256_file(run_dir / "staged-native-solution.json"),
                pipeline.sha256_file(output),
            )
            self.assertEqual(
                json.loads((run_dir / "end_to_end_run.json").read_text())[
                    "official_verifier_status"
                ],
                "VALID",
            )

            second = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/native_rooted_flow_pipeline.py"),
                    "--instance",
                    str(instance),
                    "--output",
                    str(output),
                    "--work-dir",
                    str(work / "collision-runs"),
                    "--native-solver",
                    self.native_solver,
                    "--verify",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertNotEqual(second.returncode, 0)
            self.assertIn("publication", second.stderr)

    def test_p1b_model_profile_is_disabled_by_default(self):
        instance = ROOT / "tests/fixtures/instances/tiny-square.instance.json"
        with tempfile.TemporaryDirectory(prefix="cgshop-native-model-profile-") as directory:
            work = Path(directory)
            trace = work / "native-memory.jsonl"
            environment = os.environ.copy()
            environment.pop("CGSHOP_NATIVE_MEMORY_TRACE", None)
            result = subprocess.run(
                [
                    self.native_solver,
                    "--official-input", str(instance),
                    "--profile-p1b-model",
                ],
                capture_output=True,
                text=True,
                env=environment,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(trace.exists())
            profile = json.loads(result.stdout)
            self.assertEqual(profile["profile"], "native_p1b_model")
            self.assertFalse(profile["optimization_started"])
            self.assertTrue(profile["structural_audit_passed"])
            self.assertEqual(len(profile["fingerprint"]), 64)

    def test_scip_build_only_profile_traces_stages_and_never_optimizes(self):
        instance = ROOT / "tests/fixtures/instances/tiny-square.instance.json"
        with tempfile.TemporaryDirectory(prefix="cgshop-native-scip-profile-") as directory:
            work = Path(directory)
            trace = work / "native-memory.jsonl"
            environment = os.environ.copy()
            environment["CGSHOP_NATIVE_MEMORY_TRACE"] = str(trace)
            result = subprocess.run(
                [
                    self.native_solver,
                    "--official-input", str(instance),
                    "--profile-scip-build-only",
                ],
                capture_output=True,
                text=True,
                env=environment,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            profile = json.loads(result.stdout)
            self.assertEqual(profile["profile"], "scip_build_only")
            self.assertFalse(profile["optimization_started"])
            self.assertEqual(
                profile["status"], "build_only_profile_complete"
            )
            self.assertEqual(profile["variables"], profile["scip_variable_count"])
            self.assertEqual(
                profile["constraints"], profile["scip_constraint_count"]
            )
            self.assertFalse(list(work.glob("*.json")))

            records = [
                json.loads(line)
                for line in trace.read_text(encoding="utf-8").splitlines()
            ]
            self.assertTrue(records)
            self.assertEqual(records[0]["stage"], "process_start")
            stages = {record["stage"] for record in records}
            self.assertIn("before_solve_initial_model_audit", stages)
            self.assertIn("after_solve_initial_model_audit", stages)
            self.assertIn("after_all_scip_variables", stages)
            self.assertIn("after_all_scip_constraints", stages)
            self.assertIn("after_scip_original_problem_audit", stages)
            self.assertIn(
                "immediately_before_native_result_serialization", stages
            )
            self.assertNotIn("immediately_before_SCIPsolve", stages)
            required_fields = {
                "elapsed_ms", "pid", "current_resident_bytes",
                "process_high_water_rss_bytes", "model_variables",
                "model_constraints", "model_nonzeros",
                "scip_variables", "scip_constraints",
            }
            self.assertTrue(required_fields.issubset(records[-1]))

    def test_scip_presolve_only_profile_never_dispatches_solve_or_extracts(self):
        instance = ROOT / "tests/fixtures/instances/tiny-square.instance.json"
        with tempfile.TemporaryDirectory(
            prefix="cgshop-native-scip-presolve-profile-"
        ) as directory:
            work = Path(directory)
            trace = work / "native-memory.jsonl"
            environment = os.environ.copy()
            environment["CGSHOP_NATIVE_MEMORY_TRACE"] = str(trace)
            result = subprocess.run(
               [
                   self.native_solver,
                   "--official-input", str(instance),
                   "--profile-scip-presolve-only",
               ],
               capture_output=True,
               text=True,
               env=environment,
               check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            profile = json.loads(result.stdout)
            self.assertEqual(profile["profile"], "scip_presolve_only")
            self.assertEqual(profile["run_mode"], "scip_presolve_only")
            self.assertFalse(profile["optimization_started"])
            self.assertFalse(profile["normal_solve_dispatched"])
            self.assertEqual(profile["presolve_api_call_count"], 1)
            self.assertEqual(profile["forbidden_solve_api_call_count"], 0)
            self.assertFalse(profile["boundary_violation"])
            self.assertEqual(profile["presolve_return_code"], 1)
            self.assertEqual(profile["cleanup_return_code"], 1)
            self.assertEqual(profile["stage_before"], "SCIP_STAGE_PROBLEM")
            self.assertIn(
               profile["stage_after"],
               {
                   "SCIP_STAGE_PRESOLVING",
                   "SCIP_STAGE_PRESOLVED",
                   "SCIP_STAGE_SOLVED",
               },
            )
            self.assertNotIn("candidate", profile)
            self.assertFalse(list(work.glob("*.sol")))
            self.assertEqual(list(work.iterdir()), [trace])

            records = [
               json.loads(line)
               for line in trace.read_text(encoding="utf-8").splitlines()
            ]
            stages = [record["stage"] for record in records]
            self.assertEqual(stages.count("immediately_before_SCIPpresolve"), 1)
            self.assertEqual(
               sum(stage.startswith("immediately_after_SCIPpresolve_")
                   for stage in stages),
               1,
            )
            self.assertNotIn("immediately_before_SCIPsolve", stages)
            self.assertNotIn("immediately_after_SCIPsolve", stages)
            self.assertNotIn("after_solution_extraction", stages)
            self.assertIn("after_scip_cleanup", stages)
            self.assertEqual(stages[-1], "process_exit")

        backend_source = (
            ROOT / "src/solvers/scip/ScipBackend.cpp"
        ).read_text(encoding="utf-8")
        presolve_branch = backend_source.split(
            "if(presolve_only)", 1
        )[1].split("const auto solve_start", 1)[0]
        self.assertEqual(presolve_branch.count("SCIPpresolve(scip)"), 1)
        for forbidden_api in (
            "SCIPsolve(",
            "SCIPsolveConcurrent(",
            "SCIPsolveCIP(",
            "SCIPgetBestSol(",
            "SCIPgetSolVal(",
        ):
            self.assertNotIn(forbidden_api, presolve_branch)

    def test_missing_input_stops_before_solver(self):
        missing = ROOT / "tests/fixtures/instances/does-not-exist.instance.json"
        with tempfile.TemporaryDirectory(prefix="cgshop-p4-5-missing-") as directory:
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/native_rooted_flow_pipeline.py"),
                    "--instance",
                    str(missing),
                    "--output",
                    str(Path(directory) / "solution.json"),
                    "--native-solver",
                    self.native_solver,
                    "--work-dir",
                    str(Path(directory) / "runs"),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("\"stage\": \"input\"", result.stderr)
            self.assertFalse((Path(directory) / "solution.json").exists())

    def test_process_timeout_is_explicit(self):
        instance = ROOT / "tests/fixtures/instances/tiny-square.instance.json"
        with tempfile.TemporaryDirectory(prefix="cgshop-p4-5-timeout-") as directory:
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/native_rooted_flow_pipeline.py"),
                    "--instance",
                    str(instance),
                    "--output",
                    str(Path(directory) / "solution.json"),
                    "--native-solver",
                    self.native_solver,
                    "--work-dir",
                    str(Path(directory) / "runs"),
                    "--solver-process-timeout",
                    "0.0001",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("timed out", result.stderr)
            self.assertFalse((Path(directory) / "solution.json").exists())
            run_dirs = list((Path(directory) / "runs").iterdir())
            self.assertEqual(len(run_dirs), 1)
            self.assertTrue((run_dirs[0] / "original-official-input.json").is_file())
            self.assertTrue((run_dirs[0] / "end_to_end_run.json").is_file())
            self.assertTrue((run_dirs[0] / "pipeline_stage_results.csv").is_file())

    def test_verifier_timeout_prevents_publication(self):
        instance = ROOT / "tests/fixtures/instances/tiny-square.instance.json"
        with tempfile.TemporaryDirectory(prefix="cgshop-p4-5-verifier-timeout-") as directory:
            work = Path(directory)
            output = work / "solution.json"
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/native_rooted_flow_pipeline.py"),
                    "--instance",
                    str(instance),
                    "--output",
                    str(output),
                    "--native-solver",
                    self.native_solver,
                    "--work-dir",
                    str(work / "runs"),
                    "--verifier-process-timeout",
                    "0.0001",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("timed out", result.stderr)
            self.assertFalse(output.exists())

    def test_reused_run_id_is_rejected_as_stale_directory(self):
        instance = ROOT / "tests/fixtures/instances/tiny-square.instance.json"
        with tempfile.TemporaryDirectory(prefix="cgshop-p4-5-reuse-") as directory:
            work = Path(directory)
            first_output = work / "first.json"
            base_args = [
                sys.executable,
                str(ROOT / "scripts/native_rooted_flow_pipeline.py"),
                "--instance",
                str(instance),
                "--native-solver",
                self.native_solver,
                "--work-dir",
                str(work / "runs"),
                "--run-id",
                "fixed-p4-5-run",
                "--no-verify",
            ]
            first = subprocess.run(
                base_args + ["--output", str(first_output)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertEqual(first.returncode, 0, first.stderr)
            second_output = work / "second.json"
            second = subprocess.run(
                base_args + ["--output", str(second_output)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertNotEqual(second.returncode, 0)
            self.assertIn("isolated run directory", second.stderr)
            self.assertFalse(second_output.exists())

    def test_corrupt_accepted_handoff_is_rejected_without_output(self):
        instance = ROOT / "tests/fixtures/instances/tiny-square.instance.json"
        with tempfile.TemporaryDirectory(prefix="cgshop-p4-5-handoff-") as directory:
            handoff = Path(directory) / "corrupt.json"
            output = Path(directory) / "solution.json"
            handoff.write_text(
                '{"contract":"wrong","version":1}',
                encoding="utf-8",
            )
            result = subprocess.run(
                [
                    self.native_solver,
                    "--official-input",
                    str(instance),
                    "--accepted-assignment",
                    str(handoff),
                    "--output",
                    str(output),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(output.exists())

    def test_python_context_does_not_build_a_redundant_unit_graph(self):
        instance = ROOT / "tests/fixtures/instances/tiny-square.instance.json"
        with mock.patch.object(
            UnitGraph,
            "from_instance",
            side_effect=AssertionError("context must not construct UnitGraph"),
        ):
            official, rooted_instance = pipeline.build_python_instance_context(instance)
        self.assertEqual(official.instance_uid, "tiny-square")
        self.assertEqual(len(rooted_instance.target_cells), 4)

    def test_reference_model_build_starts_after_native_solver_exits(self):
        instance = ROOT / "tests/fixtures/instances/tiny-square.instance.json"
        events = []
        graph_builds = 0
        real_run_command = pipeline.run_command
        real_build_model = pipeline.build_general_integer
        real_graph_build = UnitGraph.from_instance

        def tracked_run_command(argv, stage, timeout_seconds=None):
            completed = real_run_command(argv, stage, timeout_seconds)
            if stage == "solve":
                events.append("native_solve_finished")
            return completed

        def tracked_build_model(rooted_instance):
            events.append("python_model_build_started")
            self.assertIn("native_solve_finished", events)
            return real_build_model(rooted_instance)

        def tracked_graph_build(rooted_instance):
            nonlocal graph_builds
            graph_builds += 1
            return real_graph_build(rooted_instance)

        with tempfile.TemporaryDirectory(prefix="cgshop-p4-4-lifecycle-") as directory:
            work = Path(directory)
            with (
                mock.patch.object(
                    pipeline, "run_command", side_effect=tracked_run_command
                ),
                mock.patch.object(
                    pipeline, "build_general_integer", side_effect=tracked_build_model
                ),
                mock.patch.object(
                    UnitGraph, "from_instance", side_effect=tracked_graph_build
                ),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                code = pipeline.main(
                    [
                        "--instance",
                        str(instance),
                        "--output",
                        str(work / "solution.json"),
                        "--work-dir",
                        str(work / "runs"),
                        "--native-solver",
                        self.native_solver,
                        "--verify",
                        "--run-id",
                        "lifecycle-order",
                    ]
                )
        self.assertEqual(code, 0)
        self.assertEqual(
            events,
            ["native_solve_finished", "python_model_build_started"],
        )
        self.assertEqual(graph_builds, 1)

    def test_failed_native_solver_preserves_captured_logs_and_run_evidence(self):
        instance = ROOT / "tests/fixtures/instances/tiny-square.instance.json"
        with tempfile.TemporaryDirectory(prefix="cgshop-p4-4-failed-solver-") as directory:
            work = Path(directory)
            failing_solver = work / "failing-solver"
            failing_solver.write_text(
                "#!/usr/bin/env python3\n"
                "import sys\n"
                "print('partial native stdout')\n"
                "print('native diagnostic', file=sys.stderr)\n"
                "raise SystemExit(9)\n",
                encoding="utf-8",
            )
            failing_solver.chmod(0o755)
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/native_rooted_flow_pipeline.py"),
                    "--instance",
                    str(instance),
                    "--output",
                    str(work / "solution.json"),
                    "--work-dir",
                    str(work / "runs"),
                    "--native-solver",
                    str(failing_solver),
                    "--run-id",
                    "failed-native-solver",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            run_dir = work / "runs" / "failed-native-solver"
            self.assertEqual(
                (run_dir / "native-solver.stdout.txt").read_text().strip(),
                "partial native stdout",
            )
            self.assertEqual(
                (run_dir / "native-solver.stderr.txt").read_text().strip(),
                "native diagnostic",
            )
            run_document = json.loads(
                (run_dir / "end_to_end_run.json").read_text()
            )
            self.assertEqual(run_document["failure"]["stage"], "solve")
            self.assertTrue((run_dir / "pipeline_stage_results.csv").is_file())
            self.assertFalse((work / "solution.json").exists())


if __name__ == "__main__":
    unittest.main()
