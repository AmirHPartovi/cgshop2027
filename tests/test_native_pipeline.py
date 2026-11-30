#!/usr/bin/env python3
"""End-to-end test for the opt-in native Rooted-Flow pipeline."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NATIVE_SOLVER = sys.argv.pop() if len(sys.argv) > 1 else None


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
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/native_rooted_flow_pipeline.py"),
                    "--instance",
                    str(instance),
                    "--output",
                    str(output),
                    "--work-dir",
                    str(work / "runs"),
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


if __name__ == "__main__":
    unittest.main()
