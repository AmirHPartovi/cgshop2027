"""Synthetic, no-instance-parsing tests for the one-run A4 utilities."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys

RUN_ROOT = Path(__file__).resolve().parents[1]
TOOL_DIR = RUN_ROOT / "A4-TOOLS"
sys.path.insert(0, str(TOOL_DIR))

import a4_aggregate
import a4_orchestrator


def _synthetic_roster() -> list[dict[str, object]]:
    ordinary = [f"synthetic-{index:03d}.instance.json" for index in range(232)]
    ordinary[:4] = list(a4_orchestrator.A3_PILOT)
    names = sorted(ordinary + sorted(a4_orchestrator.HISTORICALLY_UNRESOLVED))
    return [
        {
            "roster_index": index,
            "basename": name,
            "relative_path": name,
            "size_bytes": index,
            "sha256": f"{index:064x}",
            "historical_status": (
                "PREVIOUSLY_UNRESOLVED"
                if name in a4_orchestrator.HISTORICALLY_UNRESOLVED
                else "HASH_MATCHED_HISTORICAL_GEOMETRY"
            ),
            "historical_M": "" if name in a4_orchestrator.HISTORICALLY_UNRESOLVED else 10,
            "historical_P": "" if name in a4_orchestrator.HISTORICALLY_UNRESOLVED else 10,
            "historical_N": "" if name in a4_orchestrator.HISTORICALLY_UNRESOLVED else 100,
            "historical_A": "" if name in a4_orchestrator.HISTORICALLY_UNRESOLVED else 200,
        }
        for index, name in enumerate(names, start=1)
    ]


class A4RosterTests(unittest.TestCase):
    def test_requires_exact_official_roster_size_and_membership(self) -> None:
        rows = _synthetic_roster()
        names = [str(row["basename"]) for row in rows]
        a4_orchestrator.validate_official_names(names)
        with self.assertRaises(a4_orchestrator.A4Error):
            a4_orchestrator.validate_official_names(names[:-1])

    def test_plan_is_canonical_and_isolates_unresolved_names(self) -> None:
        rows = _synthetic_roster()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan_path = root / "A4-BATCH-PLAN.tsv"
            with (
                patch.object(a4_orchestrator, "RUN_ROOT", root),
                patch.object(a4_orchestrator, "BATCH_PLAN", plan_path),
            ):
                plan = a4_orchestrator.plan_batches(rows)  # type: ignore[arg-type]
            grouped: dict[str, list[dict[str, object]]] = {}
            for row in plan:
                grouped.setdefault(str(row["batch_id"]), []).append(row)
            self.assertEqual(len(plan), 250)
            self.assertEqual(len({row["basename"] for row in plan}), 250)
            self.assertEqual(
                sum(
                    members[0]["batch_type"] == "HISTORICALLY_UNRESOLVED_SINGLETON"
                    for members in grouped.values()
                ),
                18,
            )
            self.assertTrue(all(len(members) <= 10 for members in grouped.values()))
            self.assertTrue(
                all(
                    len(members) == 1
                    for members in grouped.values()
                    if members[0]["batch_type"] != "STANDARD"
                )
            )

    def test_a1_evidence_rows_distinguish_exact_matches(self) -> None:
        exact = a4_orchestrator._model_row(
            "sample.instance.json", "a" * 64, "general_integer",
            "variables.total", "total", "", 25, 25, "A1_FRESH_RECALCULATION",
        )
        mismatch = a4_orchestrator._model_row(
            "sample.instance.json", "a" * 64, "general_integer",
            "variables.total", "total", "", 25, 24, "A1_FRESH_RECALCULATION",
        )
        self.assertEqual(exact["comparison_result"], "EXACT_MATCH")
        self.assertEqual(mismatch["comparison_result"], "MISMATCH")


class A4AggregateTests(unittest.TestCase):
    def test_aggregate_map_rejects_missing_duplicate_and_unknown_names(self) -> None:
        record_a = {"file": "a.instance.json"}
        record_b = {"file": "b.instance.json"}
        self.assertEqual(
            a4_aggregate.canonical_record_map(
                ["a.instance.json", "b.instance.json"], [[record_b], [record_a]]
            ),
            [record_a, record_b],
        )
        with self.assertRaisesRegex(ValueError, "duplicate"):
            a4_aggregate.canonical_record_map(
                ["a.instance.json"], [[record_a], [record_a]]
            )
        with self.assertRaisesRegex(ValueError, "missing"):
            a4_aggregate.canonical_record_map(["a.instance.json"], [[]])
        with self.assertRaisesRegex(ValueError, "outside"):
            a4_aggregate.canonical_record_map(
                ["a.instance.json"], [[{"file": "other.instance.json"}]]
            )

    def test_exclusive_artifact_writer_never_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "artifact.txt"
            a4_orchestrator.write_new_atomic(path, "first\n")
            with self.assertRaises(FileExistsError):
                a4_orchestrator.write_new_atomic(path, "second\n")
            self.assertEqual(path.read_text(encoding="utf-8"), "first\n")


if __name__ == "__main__":
    unittest.main(verbosity=2)
