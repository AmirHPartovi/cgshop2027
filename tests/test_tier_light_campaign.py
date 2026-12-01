from __future__ import annotations

import csv
import importlib.util
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts/tier_light_campaign.py"
SPEC = importlib.util.spec_from_file_location("tier_light_campaign", MODULE_PATH)
campaign = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(campaign)


def base_config() -> dict:
    return {
        "random_seed": 2027,
        "lns_iterations": 100000,
        "lns_max_anchors": 267677,
        "lns_max_move_anchors": 16,
        "tsp_max_anchors": 267677,
        "two_opt_passes": 12,
    }


def synthetic_rows(count: int = 83) -> list[dict]:
    rows = []
    for index in range(count):
        cutters = 1 if index < 53 else (2 if index < 82 else 3)
        rows.append({
            "instance_uid": f"synthetic-{index:03d}",
            "relative_source_path": f"data/instances/synthetic-{index:03d}.instance.json",
            "input_sha256": "0" * 64,
            "sha256": "0" * 64,
            "tier": "LIGHT",
            "classification_method": "relative_workload",
            "classification_version": "cgshop-contest-relative-workload-v1",
            "number_of_cutters": str(cutters),
            "estimated_raster_point_tests": str(index),
            "estimated_coverage_candidate_pairs": str(index),
            "estimated_anchor_count": str(index),
            "boundary_vertices": str(index),
            "file_bytes": str(index),
        })
    return rows


def test_full_manifest_counts() -> None:
    tasks = campaign.full_task_manifest(synthetic_rows(), base_config())
    counts = campaign.validate_task_counts(tasks)
    assert counts == {
        "total": 2324,
        "deterministic": 996,
        "randomized": 1245,
        "decompose": 83,
    }
    assert len({task["task_id"] for task in tasks}) == 2324


def test_randomized_seeds_are_fixed() -> None:
    tasks = campaign.full_task_manifest(synthetic_rows(1), base_config())
    rows = [task for task in tasks if task["requested_algorithm"] in {"local", "lns", "hybrid"}]
    assert len(rows) == 15
    for algorithm in ("local", "lns", "hybrid"):
        seeds = [
            task["seed"] for task in rows if task["requested_algorithm"] == algorithm
        ]
        assert seeds == [2027, 2028, 2029, 2030, 2031]


def test_pilot_manifest_counts() -> None:
    tasks = campaign.pilot_task_manifest(
        [{
            "pilot_slot": slot,
            "instance_uid": f"pilot-{slot}",
            "relative_source_path": f"data/instances/pilot-{slot}.instance.json",
            "input_sha256": "0" * 64,
            "sha256": "0" * 64,
            "tier": "LIGHT",
            "classification_method": "relative_workload",
            "classification_version": "cgshop-contest-relative-workload-v1",
        } for slot in ("A", "B", "C", "D")],
        base_config(),
    )
    counts = campaign.validate_task_counts(tasks)
    assert counts == {
        "total": 64,
        "deterministic": 48,
        "randomized": 12,
        "decompose": 4,
    }
    assert len({task["task_id"] for task in tasks}) == 64


def test_atomic_json_replaces_instead_of_corrupting() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "status.json"
        campaign.atomic_json(path, {"attempt": 1})
        campaign.atomic_json(path, {"attempt": 2})
        assert json.loads(path.read_text()) == {"attempt": 2}
        assert not list(path.parent.glob("status.json.tmp-*"))


def test_only_official_validated_candidates_enter_bks() -> None:
    with tempfile.TemporaryDirectory() as directory:
        campaign_dir = Path(directory)
        records = [
            {
                "requested_algorithm": "strip",
                "instance_uid": "test",
                "official_validated": True,
                "makespan": 100,
                "algorithm_implementation": "strip",
            },
            {
                "requested_algorithm": "partition",
                "instance_uid": "test",
                "official_validated": False,
                "makespan": 50,
                "algorithm_implementation": "partition",
            },
        ]
        campaign.analysis_records(campaign_dir, records)
        tsv = (campaign_dir / "analysis/bks-by-instance.tsv").read_text()
        assert "test\t100\tstrip" in tsv


if __name__ == "__main__":
    test_full_manifest_counts()
    test_randomized_seeds_are_fixed()
    test_pilot_manifest_counts()
    test_atomic_json_replaces_instead_of_corrupting()
    test_only_official_validated_candidates_enter_bks()
