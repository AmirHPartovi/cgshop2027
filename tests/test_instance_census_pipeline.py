"""Safety and integration tests using only synthetic temporary inputs."""

import contextlib
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.instance_census.build_report import ReportError, render_report, write_report
from tools.instance_census.census import (
    CensusBootstrapError,
    CensusError,
    CensusRunError,
    build_parser,
    run_census,
)
from tools.instance_census.reconcile import (
    ReconciliationError,
    reconcile_run,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/instances/tiny-single.instance.json"
_TEST_HEAD = "a" * 40


class CensusPipelineTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.data = self.root / "selected"
        self.data.mkdir()
        self.instance = self.data / "tiny-single.instance.json"
        shutil.copyfile(FIXTURE, self.instance)
        self.names = self.root / "selection.txt"
        self.output = self.root / "run"

    def tearDown(self):
        self.temporary.cleanup()

    def _select(self, text="tiny-single.instance.json\n"):
        self.names.write_text(text, encoding="utf-8")

    def _run(self, **overrides):
        self._select()
        arguments = {
            "names_file": self.names,
            "data_dir": self.data,
            "output_dir": self.output,
            "repository_head": _TEST_HEAD,
        }
        arguments.update(overrides)
        return run_census(**arguments)

    def test_cli_requires_explicit_selection_and_output(self):
        parser = build_parser()
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                parser.parse_args([])
        self.assertEqual(raised.exception.code, 2)

    def test_missing_selection_file_fails_before_output_creation(self):
        with self.assertRaisesRegex(CensusError, "selection file"):
            run_census(
                names_file=self.root / "missing-selection.txt",
                data_dir=self.data,
                output_dir=self.output,
                repository_head=_TEST_HEAD,
            )
        self.assertFalse(self.output.exists())

    def test_duplicate_blank_unknown_and_traversal_names_fail_before_output(self):
        cases = (
            ("tiny-single.instance.json\ntiny-single.instance.json\n", "duplicate"),
            ("tiny-single.instance.json\n\n", "blank"),
            ("unknown.instance.json\n", "missing"),
            ("../tiny-single.instance.json\n", "invalid instance basename"),
            (str(self.instance) + "\n", "invalid instance basename"),
        )
        for content, message in cases:
            with self.subTest(content=content):
                self._select(content)
                with self.assertRaisesRegex(CensusError, message):
                    run_census(
                        names_file=self.names,
                        data_dir=self.data,
                        output_dir=self.output,
                        repository_head=_TEST_HEAD,
                    )
                self.assertFalse(self.output.exists())

    def test_symlink_escape_is_rejected(self):
        outside = self.root / "outside.instance.json"
        shutil.copyfile(FIXTURE, outside)
        link = self.data / "escaped.instance.json"
        try:
            link.symlink_to(outside)
        except (NotImplementedError, OSError) as error:
            self.skipTest(f"symlink creation unavailable: {error}")
        self._select("escaped.instance.json\n")
        with self.assertRaisesRegex(CensusError, "escapes the data directory"):
            run_census(
                names_file=self.names,
                data_dir=self.data,
                output_dir=self.output,
                repository_head=_TEST_HEAD,
            )
        self.assertFalse(self.output.exists())

    def test_existing_output_directory_is_never_overwritten(self):
        self._select()
        self.output.mkdir()
        marker = self.output / "preserve.txt"
        marker.write_text("unchanged", encoding="utf-8")
        with self.assertRaisesRegex(CensusError, "already exists"):
            run_census(
                names_file=self.names,
                data_dir=self.data,
                output_dir=self.output,
                repository_head=_TEST_HEAD,
            )
        self.assertEqual(marker.read_text(encoding="utf-8"), "unchanged")

    def test_initial_manifest_staging_write_failure_has_bootstrap_semantics(self):
        self._select()
        loader_calls = []

        def fail_loader(path):
            loader_calls.append(path)
            raise AssertionError("geometry loader must not run")

        def partial_staging_failure(run_dir, _content):
            partial = run_dir / ".run_manifest-injected.tmp"
            partial.write_text("partial", encoding="utf-8")
            raise OSError("injected staging write failure")

        with patch(
            "tools.instance_census.census._write_staging_file",
            side_effect=partial_staging_failure,
        ):
            with self.assertRaises(CensusBootstrapError) as raised:
                run_census(
                    names_file=self.names,
                    data_dir=self.data,
                    output_dir=self.output,
                    repository_head=_TEST_HEAD,
                    geometry_loader=fail_loader,
                )
        self.assertEqual(loader_calls, [])
        self.assertIn("bootstrap failed before processing", str(raised.exception))
        self.assertIn("cleaned 1 owned staging file", str(raised.exception))
        self.assertFalse(self.output.exists())
        self.assertFalse((self.output / "run_manifest.json").exists())

    def test_initial_manifest_installation_failure_removes_empty_owned_output(self):
        self._select()
        loader_calls = []

        def fail_loader(path):
            loader_calls.append(path)
            raise AssertionError("geometry loader must not run")

        with patch(
            "tools.instance_census.census.os.link",
            side_effect=OSError("injected manifest installation failure"),
        ):
            with self.assertRaises(CensusBootstrapError) as raised:
                run_census(
                    names_file=self.names,
                    data_dir=self.data,
                    output_dir=self.output,
                    repository_head=_TEST_HEAD,
                    geometry_loader=fail_loader,
                )
        self.assertEqual(loader_calls, [])
        self.assertIn("bootstrap failed before processing", str(raised.exception))
        self.assertIn("new empty output directory removed", str(raised.exception))
        self.assertFalse(self.output.exists())

    def test_processing_failure_after_running_persists_failed_manifest(self):
        self._select()
        observed_running = []
        import tools.instance_census.census as census_module

        original_bootstrap = census_module._write_manifest_for_initialization

        def bootstrap_and_observe(run_dir, manifest):
            original_bootstrap(run_dir, manifest)
            observed_running.append(
                json.loads(
                    (run_dir / "run_manifest.json").read_text(encoding="utf-8")
                )
            )

        def fail_loader(_path):
            raise ValueError("synthetic loader failure after RUNNING")

        with patch(
            "tools.instance_census.census._write_manifest_for_initialization",
            side_effect=bootstrap_and_observe,
        ):
            with self.assertRaises(CensusRunError):
                run_census(
                    names_file=self.names,
                    data_dir=self.data,
                    output_dir=self.output,
                    repository_head=_TEST_HEAD,
                    geometry_loader=fail_loader,
                )
        self.assertEqual(len(observed_running), 1)
        self.assertEqual(observed_running[0]["status"], "RUNNING")
        manifest = json.loads(
            (self.output / "run_manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["status"], "FAILED")
        self.assertIn("synthetic loader failure after RUNNING", manifest["error"])
        self.assertTrue((self.output / "records.jsonl.partial").is_file())
        with self.assertRaisesRegex(ReconciliationError, "not complete"):
            reconcile_run(self.output, self.data)

    def test_failed_manifest_update_preserves_running_and_original_error(self):
        self._select()

        def fail_loader(_path):
            raise ValueError("original geometry failure")

        with patch(
            "tools.instance_census.census._write_manifest",
            side_effect=CensusError("injected FAILED-manifest update failure"),
        ):
            with self.assertRaises(CensusRunError) as raised:
                run_census(
                    names_file=self.names,
                    data_dir=self.data,
                    output_dir=self.output,
                    repository_head=_TEST_HEAD,
                    geometry_loader=fail_loader,
                )
        message = str(raised.exception)
        self.assertIn("original geometry failure", message)
        self.assertIn("FAILED-manifest persistence failed", message)
        self.assertIn("last valid RUNNING manifest", message)
        manifest = json.loads(
            (self.output / "run_manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["status"], "RUNNING")
        self.assertTrue((self.output / "records.jsonl.partial").is_file())

    def test_successful_fixture_run_reconciles_and_reports(self):
        run = self._run()
        self.assertEqual(run.manifest["status"], "COMPLETE")
        self.assertEqual(run.manifest["record_count"], 1)
        self.assertEqual(
            run.manifest["geometry_library"]["distribution_version"], "0.2.0"
        )
        self.assertEqual(run.manifest["geometry_library"]["module_version"], "0.1.0")
        self.assertEqual(
            run.manifest["geometry_library"]["version_discrepancy"],
            "distribution metadata 0.2.0; module __version__ 0.1.0",
        )
        self.assertTrue((self.output / "records.jsonl").is_file())
        self.assertFalse((self.output / "records.jsonl.partial").exists())

        reconciled = reconcile_run(self.output, self.data)
        self.assertEqual(len(reconciled.records), 1)
        self.assertEqual(reconciled.records[0]["file"], "tiny-single.instance.json")
        report = render_report(reconciled)
        self.assertIn("Reconciliation: **passed**", report)
        self.assertIn("does not include historical Phase-03 counts", report)

        report_path = self.root / "summary.md"
        write_report(reconciled, report_path)
        self.assertEqual(report_path.read_text(encoding="utf-8"), report)
        with self.assertRaisesRegex(ReportError, "refusing to overwrite"):
            write_report(reconciled, report_path)

    def test_instance_failure_leaves_failed_manifest_and_partial_evidence(self):
        def fail_loader(_path):
            raise ValueError("synthetic parser failure")

        with self.assertRaises(CensusRunError) as raised:
            self._run(geometry_loader=fail_loader)
        self.assertEqual(raised.exception.run_dir, self.output.resolve())
        manifest = json.loads(
            (self.output / "run_manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["status"], "FAILED")
        self.assertEqual(manifest["record_count"], 0)
        self.assertIn("synthetic parser failure", manifest["error"])
        self.assertTrue((self.output / "records.jsonl.partial").exists())
        self.assertFalse((self.output / "records.jsonl").exists())
        with self.assertRaisesRegex(ReconciliationError, "not complete"):
            reconcile_run(self.output, self.data)

    def test_source_mutation_during_processing_is_detected(self):
        from tools.instance_census.geometry import load_instance_geometry

        def mutate_after_read(path):
            loaded = load_instance_geometry(path)
            path.write_text("mutated synthetic source", encoding="utf-8")
            return loaded

        with self.assertRaisesRegex(CensusRunError, "source changed"):
            self._run(geometry_loader=mutate_after_read)
        manifest = json.loads(
            (self.output / "run_manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["status"], "FAILED")
        self.assertEqual(manifest["record_count"], 1)

    def test_reconciliation_rejects_missing_extra_and_corrupt_records(self):
        second = self.data / "second.instance.json"
        shutil.copyfile(FIXTURE, second)
        self._select("tiny-single.instance.json\nsecond.instance.json\n")
        run_census(
            names_file=self.names,
            data_dir=self.data,
            output_dir=self.output,
            repository_head=_TEST_HEAD,
        )

        records_path = self.output / "records.jsonl"
        manifest_path = self.output / "run_manifest.json"
        records = records_path.read_text(encoding="utf-8").splitlines()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        records_path.write_text(records[0] + "\n", encoding="utf-8")
        manifest["artifacts"]["records.jsonl"] = hashlib.sha256(
            records_path.read_bytes()
        ).hexdigest()
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ReconciliationError, "do not exactly match"):
            reconcile_run(self.output, self.data)

        extra_record = json.loads(records[0])
        extra_record["file"] = "extra.instance.json"
        extra_record["source"]["relative_path"] = "extra.instance.json"
        records_path.write_text(
            "\n".join(records + [json.dumps(extra_record)]) + "\n",
            encoding="utf-8",
        )
        manifest["artifacts"]["records.jsonl"] = hashlib.sha256(
            records_path.read_bytes()
        ).hexdigest()
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ReconciliationError, "do not exactly match"):
            reconcile_run(self.output, self.data)

        records_path.write_text("\n".join(records + [records[0]]) + "\n", encoding="utf-8")
        manifest["artifacts"]["records.jsonl"] = hashlib.sha256(
            records_path.read_bytes()
        ).hexdigest()
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ReconciliationError, "duplicate instance filenames"):
            reconcile_run(self.output, self.data)

        records_path.write_text("{malformed}\n", encoding="utf-8")
        manifest["artifacts"]["records.jsonl"] = hashlib.sha256(
            records_path.read_bytes()
        ).hexdigest()
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(ReconciliationError):
            reconcile_run(self.output, self.data)

    def test_reconciliation_rejects_changed_source_and_artifact_hash(self):
        self._run()
        self.instance.write_text("changed synthetic input", encoding="utf-8")
        with self.assertRaisesRegex(ReconciliationError, "(size|SHA-256) mismatch"):
            reconcile_run(self.output, self.data)

        shutil.copyfile(FIXTURE, self.instance)
        records_path = self.output / "records.jsonl"
        records_path.write_text(records_path.read_text(encoding="utf-8") + " \n", encoding="utf-8")
        with self.assertRaises(ReconciliationError):
            reconcile_run(self.output, self.data)

    def test_report_rejects_unreconciled_input(self):
        with self.assertRaisesRegex(ReportError, "must be a ReconciledRun"):
            render_report({"records": []})


if __name__ == "__main__":
    unittest.main()
