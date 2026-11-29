"""Read-only validation of completed schema-versioned census runs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from tools.instance_census.records import (
    SCHEMA_VERSION,
    RecordError,
    loads_jsonl,
    parse_json,
    sha256_file,
)

_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_RUN_ID = re.compile(r"[0-9a-f]{32}\Z")
_HEAD = re.compile(r"[0-9a-f]{40}\Z")


class ReconciliationError(ValueError):
    """Raised when a census run is incomplete or fails integrity checks."""


@dataclass(frozen=True)
class ReconciledRun:
    run_dir: Path
    manifest: dict[str, Any]
    records: tuple[dict[str, Any], ...]


def _object(value: Any, keys: set[str], context: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise ReconciliationError(f"{context} must be an object")
    missing, extra = keys - set(value), set(value) - keys
    if missing or extra:
        raise ReconciliationError(
            f"{context} fields mismatch; missing={sorted(missing)}, "
            f"unknown={sorted(extra)}"
        )
    return value


def _text(value: Any, context: str) -> str:
    if type(value) is not str or not value:
        raise ReconciliationError(f"{context} must be a nonempty string")
    return value


def _integer(value: Any, context: str) -> int:
    if type(value) is not int or value < 0:
        raise ReconciliationError(f"{context} must be a nonnegative integer")
    return value


def _manifest_source(value: Any, index: int) -> dict[str, Any]:
    context = f"manifest.sources[{index}]"
    source = _object(
        value,
        {"file", "relative_path", "sha256", "size_bytes"},
        context,
    )
    name = _text(source["file"], f"{context}.file")
    relative = _text(source["relative_path"], f"{context}.relative_path")
    pure_path = PurePosixPath(relative)
    if (
        pure_path.is_absolute()
        or pure_path.name != name
        or relative != name
        or ".." in pure_path.parts
        or "\\" in relative
    ):
        raise ReconciliationError(f"{context}.relative_path must equal its basename")
    if not _SHA256.fullmatch(_text(source["sha256"], f"{context}.sha256")):
        raise ReconciliationError(f"{context}.sha256 is malformed")
    _integer(source["size_bytes"], f"{context}.size_bytes")
    return source


def _validate_manifest(value: Any) -> dict[str, Any]:
    manifest = _object(
        value,
        {
            "schema_version", "run_id", "status", "selected_files", "sources",
            "python", "geometry_library", "tool", "record_count", "artifacts",
            "error",
        },
        "run manifest",
    )
    if (
        type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != SCHEMA_VERSION
    ):
        raise ReconciliationError(
            f"unsupported run schema version: {manifest['schema_version']!r}"
        )
    if not _RUN_ID.fullmatch(_text(manifest["run_id"], "manifest.run_id")):
        raise ReconciliationError("manifest.run_id must be a 32-character UUID hex value")
    if manifest["status"] != "COMPLETE":
        raise ReconciliationError(
            f"run is not complete: status={manifest['status']!r}"
        )
    if manifest["error"] is not None:
        raise ReconciliationError("complete run must have error=null")

    selected = manifest["selected_files"]
    if type(selected) is not list or not selected:
        raise ReconciliationError("manifest.selected_files must be a nonempty list")
    for index, name in enumerate(selected):
        _text(name, f"manifest.selected_files[{index}]")
    if len(set(selected)) != len(selected):
        raise ReconciliationError("manifest contains duplicate selected filenames")

    sources_value = manifest["sources"]
    if type(sources_value) is not list:
        raise ReconciliationError("manifest.sources must be a list")
    sources = [
        _manifest_source(source, index)
        for index, source in enumerate(sources_value)
    ]
    source_names = [source["file"] for source in sources]
    if source_names != selected:
        raise ReconciliationError("manifest source entries do not match selected_files")

    python = _object(
        manifest["python"], {"executable", "version"}, "manifest.python"
    )
    _text(python["executable"], "manifest.python.executable")
    _text(python["version"], "manifest.python.version")

    geometry = _object(
        manifest["geometry_library"],
        {
            "distribution", "distribution_version", "module_version",
            "version_discrepancy",
        },
        "manifest.geometry_library",
    )
    if geometry["distribution"] != "cgshop2027-pyutils":
        raise ReconciliationError("manifest names an unexpected geometry distribution")
    _text(geometry["distribution_version"], "geometry_library.distribution_version")
    if geometry["module_version"] is not None:
        _text(geometry["module_version"], "geometry_library.module_version")
    expected_discrepancy = (
        f"distribution metadata {geometry['distribution_version']}; "
        f"module __version__ {geometry['module_version']}"
        if geometry["module_version"] is not None
        and geometry["module_version"] != geometry["distribution_version"]
        else None
    )
    if geometry["version_discrepancy"] != expected_discrepancy:
        raise ReconciliationError(
            "manifest geometry-library version discrepancy is inconsistent"
        )

    tool = _object(manifest["tool"], {"repository_head"}, "manifest.tool")
    if not _HEAD.fullmatch(_text(tool["repository_head"], "tool.repository_head")):
        raise ReconciliationError("manifest.tool.repository_head must be a Git SHA")
    _integer(manifest["record_count"], "manifest.record_count")
    if manifest["record_count"] != len(selected):
        raise ReconciliationError("complete run record_count differs from selection size")

    artifacts = manifest["artifacts"]
    if type(artifacts) is not dict or set(artifacts) != {"records.jsonl"}:
        raise ReconciliationError("complete run must hash exactly records.jsonl")
    if not _SHA256.fullmatch(_text(artifacts["records.jsonl"], "artifact hash")):
        raise ReconciliationError("manifest records.jsonl hash is malformed")
    return manifest


def _contained_file(root: Path, relative: str, context: str) -> Path:
    pure = PurePosixPath(relative)
    if pure.is_absolute() or ".." in pure.parts or "\\" in relative:
        raise ReconciliationError(f"{context} is not a safe relative path")
    try:
        resolved = (root / Path(*pure.parts)).resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError) as error:
        raise ReconciliationError(f"{context} is missing or escapes its root") from error
    if not resolved.is_file():
        raise ReconciliationError(f"{context} is not a regular file")
    return resolved


def reconcile_run(run_dir: Path, data_dir: Path) -> ReconciledRun:
    """Validate a completed run and its sources without modifying any file."""
    try:
        run_root = Path(run_dir).resolve(strict=True)
        data_root = Path(data_dir).resolve(strict=True)
    except OSError as error:
        raise ReconciliationError(f"run or data directory is unavailable: {error}") from error
    if not run_root.is_dir() or not data_root.is_dir():
        raise ReconciliationError("run_dir and data_dir must be directories")

    manifest_path = _contained_file(run_root, "run_manifest.json", "run manifest")
    try:
        manifest = _validate_manifest(
            parse_json(manifest_path.read_text(encoding="utf-8"), "run_manifest.json")
        )
        records_path = _contained_file(run_root, "records.jsonl", "records file")
        records = loads_jsonl(records_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, RecordError, ReconciliationError) as error:
        raise ReconciliationError(str(error)) from error

    if sha256_file(records_path) != manifest["artifacts"]["records.jsonl"]:
        raise ReconciliationError("records.jsonl SHA-256 does not match the manifest")
    record_names = [record["file"] for record in records]
    if len(record_names) != len(set(record_names)):
        raise ReconciliationError("records contain duplicate filenames")
    if record_names != manifest["selected_files"]:
        raise ReconciliationError(
            "record filenames do not exactly match the selected input sequence"
        )

    manifest_sources = {source["file"]: source for source in manifest["sources"]}
    for record in records:
        file_name = record["file"]
        source_entry = manifest_sources[file_name]
        if record["source"] != {
            "relative_path": source_entry["relative_path"],
            "sha256": source_entry["sha256"],
            "size_bytes": source_entry["size_bytes"],
        }:
            raise ReconciliationError(
                f"record source metadata differs from manifest: {file_name}"
            )
        source_path = _contained_file(
            data_root, source_entry["relative_path"], f"source {file_name}"
        )
        if source_path.stat().st_size != source_entry["size_bytes"]:
            raise ReconciliationError(f"source size mismatch: {file_name}")
        if sha256_file(source_path) != source_entry["sha256"]:
            raise ReconciliationError(f"source SHA-256 mismatch: {file_name}")

        for representation_name in ("general_integer", "binary_encoded"):
            representation = record["model"][representation_name]
            families = representation["constraints_by_family"]
            if sum(item["rows"] for item in families.values()) != representation["total_rows"]:
                raise ReconciliationError(
                    f"{representation_name} family row sum mismatch: {file_name}"
                )
            if sum(item["nonzeros"] for item in families.values()) != representation["total_nonzeros"]:
                raise ReconciliationError(
                    f"{representation_name} family nonzero sum mismatch: {file_name}"
                )

    return ReconciledRun(
        run_dir=run_root,
        manifest=manifest,
        records=tuple(records),
    )


def build_parser():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parents[2] / "data" / "instances")
    return parser


def main(argv: list[str] | None = None) -> int:
    import sys

    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = reconcile_run(args.run_dir, args.data_dir)
    except (OSError, ReconciliationError) as error:
        print(f"reconciliation failed: {error}", file=sys.stderr)
        return 1
    print(f"validated {len(result.records)} records for run {result.manifest['run_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
