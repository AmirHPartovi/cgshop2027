"""A4-only construction of a derived aggregate from accepted batch records."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[5]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.instance_census.records import dumps_jsonl, loads_jsonl  # noqa: E402

MANIFEST_KEYS = {
    "schema_version",
    "run_id",
    "status",
    "selected_files",
    "sources",
    "python",
    "geometry_library",
    "tool",
    "record_count",
    "artifacts",
    "error",
}


def canonical_record_map(
    roster_names: list[str], batch_records: Iterable[list[dict[str, Any]]]
) -> list[dict[str, Any]]:
    """Reject duplicate/unknown/missing names and return roster order."""
    expected = set(roster_names)
    if len(expected) != len(roster_names):
        raise ValueError("official roster contains duplicate basenames")
    by_name: dict[str, dict[str, Any]] = {}
    for records in batch_records:
        for record in records:
            name = record.get("file")
            if name not in expected:
                raise ValueError(f"batch record is outside official roster: {name!r}")
            if name in by_name:
                raise ValueError(f"duplicate batch record: {name}")
            by_name[name] = record
    missing = expected - set(by_name)
    if missing:
        raise ValueError(f"batch records are missing roster names: {sorted(missing)}")
    return [by_name[name] for name in roster_names]


def make_manifest(
    *,
    selected_files: list[str],
    sources: list[dict[str, Any]],
    records_sha256: str,
    repository_head: str,
) -> dict[str, Any]:
    """Build the closed schema-v2 manifest for the derived aggregate."""
    distribution = "cgshop2027-pyutils"
    distribution_version = importlib.metadata.version(distribution)
    import cgshop2027_pyutils

    module_version = getattr(cgshop2027_pyutils, "__version__", None)
    discrepancy = (
        f"distribution metadata {distribution_version}; "
        f"module __version__ {module_version}"
        if module_version is not None and module_version != distribution_version
        else None
    )
    manifest = {
        "schema_version": 2,
        "run_id": uuid.uuid4().hex,
        "status": "COMPLETE",
        "selected_files": selected_files,
        "sources": sources,
        "python": {"executable": sys.executable, "version": sys.version},
        "geometry_library": {
            "distribution": distribution,
            "distribution_version": distribution_version,
            "module_version": module_version,
            "version_discrepancy": discrepancy,
        },
        "tool": {"repository_head": repository_head},
        "record_count": len(selected_files),
        "artifacts": {"records.jsonl": records_sha256},
        "error": None,
    }
    if set(manifest) != MANIFEST_KEYS:
        raise AssertionError("internal schema-v2 aggregate manifest key mismatch")
    return manifest


def write_aggregate(
    *,
    aggregate_dir: Path,
    roster_names: list[str],
    sources: list[dict[str, Any]],
    batch_records: Iterable[list[dict[str, Any]]],
    repository_head: str,
) -> dict[str, Any]:
    """Create an exclusive aggregate directory from fully accepted batches."""
    if aggregate_dir.exists() or aggregate_dir.is_symlink():
        raise FileExistsError(f"aggregate destination already exists: {aggregate_dir}")
    records = canonical_record_map(roster_names, batch_records)
    if [source["file"] for source in sources] != roster_names:
        raise ValueError("aggregate source list is not in canonical roster order")
    serialized = dumps_jsonl(records)
    aggregate_dir.mkdir(parents=False, exist_ok=False)
    records_path = aggregate_dir / "records.jsonl"
    with records_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(serialized)
        stream.flush()
        os.fsync(stream.fileno())
    verified = loads_jsonl(records_path.read_text(encoding="utf-8"))
    if [record["file"] for record in verified] != roster_names:
        raise ValueError("aggregate JSONL failed exact roster-order verification")
    digest = hashlib.sha256(records_path.read_bytes()).hexdigest()
    manifest = make_manifest(
        selected_files=roster_names,
        sources=sources,
        records_sha256=digest,
        repository_head=repository_head,
    )
    manifest_path = aggregate_dir / "run_manifest.json"
    with manifest_path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    return manifest
