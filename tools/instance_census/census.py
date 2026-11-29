"""Explicit-selection CLI and non-overwriting census-run orchestration."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Callable, Optional, Sequence

import cgshop2027_pyutils

from tools.instance_census.geometry import (
    LoadedInstanceGeometry,
    load_instance_geometry,
)
from tools.instance_census.records import (
    SCHEMA_VERSION,
    RecordError,
    build_record,
    dumps_json,
    dumps_jsonl,
    loads_jsonl,
    sha256_file,
)

_INSTANCE_FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.instance\.json\Z")
_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
_DATA_DEFAULT = _REPOSITORY_ROOT / "data" / "instances"
_GEOMETRY_DISTRIBUTION = "cgshop2027-pyutils"


class CensusError(ValueError):
    """Raised for invalid selections, unsafe output paths, or run failures."""


class CensusRunError(CensusError):
    """Raised after a run failure has been persisted as an incomplete run."""

    def __init__(self, message: str, run_dir: Path):
        super().__init__(message)
        self.run_dir = run_dir


class CensusBootstrapError(CensusRunError):
    """Raised when a run cannot be durably initialized as RUNNING."""

    def __init__(self, message: str, run_dir: Path):
        super().__init__(message, run_dir)


@dataclass(frozen=True)
class SelectedSource:
    file_name: str
    path: Path
    relative_path: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class CensusRun:
    run_dir: Path
    manifest: dict


def _validate_instance_name(name: str) -> None:
    posix = PurePosixPath(name)
    windows = PureWindowsPath(name)
    if (
        not _INSTANCE_FILENAME.fullmatch(name)
        or posix.is_absolute()
        or windows.is_absolute()
        or windows.drive
        or name != posix.name
        or "\\" in name
        or ".." in posix.parts
    ):
        raise CensusError(f"invalid instance basename: {name!r}")


def _source_record(data_root: Path, file_name: str) -> SelectedSource:
    _validate_instance_name(file_name)
    candidate = data_root / file_name
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(data_root)
    except (OSError, ValueError) as error:
        raise CensusError(
            f"selected source is missing or escapes the data directory: {file_name}"
        ) from error
    if not resolved.is_file():
        raise CensusError(f"selected source is not a regular file: {file_name}")
    try:
        source_hash = sha256_file(resolved)
        size_bytes = resolved.stat().st_size
    except OSError as error:
        raise CensusError(f"cannot hash selected source {file_name}: {error}") from error
    return SelectedSource(
        file_name=file_name,
        path=resolved,
        relative_path=file_name,
        sha256=source_hash,
        size_bytes=size_bytes,
    )


def validate_selection(names_file: Path, data_dir: Path) -> tuple[Path, list[SelectedSource]]:
    """Validate every requested basename and source before output creation."""
    selection_path = Path(names_file)
    root = Path(data_dir).resolve(strict=True)
    if not root.is_dir():
        raise CensusError(f"data directory is not a directory: {root}")
    if not selection_path.is_file():
        raise CensusError(f"selection file is not a readable regular file: {selection_path}")
    try:
        lines = selection_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as error:
        raise CensusError(f"cannot read selection file {selection_path}: {error}") from error
    if not lines:
        raise CensusError("selection file must contain at least one instance name")

    names: list[str] = []
    seen: set[str] = set()
    for line_number, name in enumerate(lines, start=1):
        if not name or name != name.strip():
            raise CensusError(
                f"selection line {line_number} is blank or has surrounding whitespace"
            )
        _validate_instance_name(name)
        if name in seen:
            raise CensusError(f"duplicate instance name on line {line_number}: {name}")
        seen.add(name)
        names.append(name)

    sources = [_source_record(root, name) for name in names]
    return root, sources


def _repository_head() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=_REPOSITORY_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise CensusError(f"cannot determine repository HEAD: {error}") from error
    return result.stdout.strip()


def _manifest_source(source: SelectedSource) -> dict:
    return {
        "file": source.file_name,
        "relative_path": source.relative_path,
        "sha256": source.sha256,
        "size_bytes": source.size_bytes,
    }


def _fsync_directory(directory: Path) -> None:
    try:
        descriptor = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _write_staging_file(run_dir: Path, content: str) -> Path:
    descriptor, name = tempfile.mkstemp(
        prefix=".run_manifest-", suffix=".tmp", dir=run_dir
    )
    staging = Path(name)
    try:
        with os.fdopen(
            descriptor, "w", encoding="utf-8", newline="\n"
        ) as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        return staging
    except BaseException:
        try:
            os.close(descriptor)
        except OSError:
            pass
        _cleanup_owned_staging(staging)
        raise


def _cleanup_owned_staging(staging: Path) -> bool:
    try:
        if staging.is_file() or staging.is_symlink():
            staging.unlink()
            return True
    except OSError:
        pass
    return False


def _write_manifest(
    run_dir: Path, manifest: dict, *, replace_existing: bool = False
) -> None:
    target = run_dir / "run_manifest.json"
    if target.exists() or target.is_symlink():
        if not replace_existing:
            raise CensusError("run manifest destination unexpectedly exists")
    staging: Path | None = None
    try:
        staging = _write_staging_file(
            run_dir,
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        )
        if replace_existing:
            try:
                existing = json.loads(target.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as error:
                raise CensusError(
                    f"cannot verify existing manifest before replacement: {error}"
                ) from error
            if (
                type(existing) is not dict
                or existing.get("run_id") != manifest["run_id"]
                or existing.get("status") != "RUNNING"
            ):
                raise CensusError(
                    "existing manifest is not the RUNNING manifest owned by this run"
                )
            os.replace(staging, target)
        else:
            os.link(staging, target)
            staging.unlink()
        _fsync_directory(run_dir)
    finally:
        if staging is not None:
            _cleanup_owned_staging(staging)


def _finalize_new_file(staged: Path, target: Path) -> None:
    if target.exists() or target.is_symlink():
        raise CensusError(f"final output unexpectedly exists: {target}")
    os.link(staged, target)
    staged.unlink()
    _fsync_directory(target.parent)


def _write_manifest_for_initialization(
    run_dir: Path, manifest: dict
) -> None:
    target = run_dir / "run_manifest.json"
    if target.exists() or target.is_symlink():
        raise CensusError("run manifest destination unexpectedly exists")
    staging: Path | None = None
    try:
        staging = _write_staging_file(
            run_dir,
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        )
        os.link(staging, target)
        staging.unlink()
        _fsync_directory(run_dir)
        try:
            installed = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as error:
            raise CensusError(
                f"cannot verify installed RUNNING manifest: {error}"
            ) from error
        if (
            type(installed) is not dict
            or installed.get("run_id") != manifest["run_id"]
            or installed.get("status") != "RUNNING"
        ):
            raise CensusError("installed manifest is not a valid RUNNING manifest")
    finally:
        if staging is not None:
            _cleanup_owned_staging(staging)


def _artifact_hash(run_dir: Path, name: str) -> str:
    return sha256_file(run_dir / name)


def _source_unchanged(source: SelectedSource) -> bool:
    try:
        return (
            source.path.stat().st_size == source.size_bytes
            and sha256_file(source.path) == source.sha256
        )
    except OSError:
        return False


def _base_manifest(
    sources: list[SelectedSource], run_id: str, repository_head: str
) -> dict:
    distribution_version = importlib.metadata.version(_GEOMETRY_DISTRIBUTION)
    module_version = getattr(cgshop2027_pyutils, "__version__", None)
    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "status": "RUNNING",
        "selected_files": [source.file_name for source in sources],
        "sources": [_manifest_source(source) for source in sources],
        "python": {"executable": sys.executable, "version": sys.version},
        "geometry_library": {
            "distribution": _GEOMETRY_DISTRIBUTION,
            "distribution_version": distribution_version,
            "module_version": module_version,
            "version_discrepancy": (
                f"distribution metadata {distribution_version}; "
                f"module __version__ {module_version}"
                if module_version is not None and module_version != distribution_version
                else None
            ),
        },
        "tool": {"repository_head": repository_head},
        "record_count": 0,
        "artifacts": {},
        "error": None,
    }


def _output_path(path: Path, data_root: Path) -> Path:
    requested = Path(path).expanduser()
    if requested.exists() or requested.is_symlink():
        raise CensusError(
            f"output directory already exists; refusing to overwrite: {requested}"
        )
    output = requested.resolve()
    if output.exists() or output.is_symlink():
        raise CensusError(f"output directory already exists; refusing to overwrite: {output}")
    if output == data_root or data_root in output.parents:
        raise CensusError("output directory must be outside the selected data directory")
    return output


def _cleanup_bootstrap_output(output: Path) -> str:
    cleaned_staging = 0
    try:
        for entry in output.iterdir():
            if (
                entry.name.startswith(".run_manifest-")
                and entry.name.endswith(".tmp")
                and (entry.is_file() or entry.is_symlink())
            ):
                try:
                    entry.unlink()
                    cleaned_staging += 1
                except OSError:
                    pass
    except OSError as error:
        return f"preserved without cleanup because directory could not be inspected: {error}"
    try:
        entries = list(output.iterdir())
    except OSError as error:
        return f"preserved without cleanup because directory could not be inspected: {error}"
    if not entries:
        try:
            output.rmdir()
            detail = (
                f"; cleaned {cleaned_staging} owned staging file(s)"
                if cleaned_staging
                else ""
            )
            return "new empty output directory removed" + detail
        except OSError as error:
            return f"preserved because empty-directory removal failed: {error}"
    return (
        f"preserved with {len(entries)} unexpected or evidence entry(s): "
        + ", ".join(sorted(entry.name for entry in entries))
        + f"; cleaned {cleaned_staging} owned staging file(s)"
    )


def _running_manifest_installed(output: Path, run_id: str) -> bool:
    target = output / "run_manifest.json"
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return False
    return (
        type(value) is dict
        and value.get("run_id") == run_id
        and value.get("status") == "RUNNING"
    )


def run_census(
    *,
    names_file: Path,
    data_dir: Path,
    output_dir: Path,
    geometry_loader: Callable[[Path], LoadedInstanceGeometry] = load_instance_geometry,
    repository_head: Optional[str] = None,
) -> CensusRun:
    """Process only explicit inputs into a new run directory."""
    data_root, sources = validate_selection(names_file, data_dir)
    output = _output_path(output_dir, data_root)
    head = repository_head if repository_head is not None else _repository_head()
    run_id = uuid.uuid4().hex
    manifest = _base_manifest(sources, run_id, head)

    try:
        output.mkdir(parents=True, exist_ok=False)
    except OSError as error:
        raise CensusError(f"cannot create new output directory {output}: {error}") from error

    partial_records = output / "records.jsonl.partial"
    record_count = 0
    current_name = "selection"
    try:
        _write_manifest_for_initialization(output, manifest)
    except BaseException as bootstrap_error:
        running_installed = _running_manifest_installed(output, run_id)
        cleanup_status = _cleanup_bootstrap_output(output)
        if running_installed:
            cleanup_status = (
                "preserved a valid RUNNING manifest; processing was not started; "
                + cleanup_status
            )
        raise CensusBootstrapError(
            f"bootstrap failed before processing: "
            f"{type(bootstrap_error).__name__}: {bootstrap_error}; "
            f"cleanup status: {cleanup_status}; run directory: {output}",
            output,
        ) from bootstrap_error
    try:
        with partial_records.open("x", encoding="utf-8", newline="\n") as stream:
            for source in sources:
                current_name = source.file_name
                loaded = geometry_loader(source.path)
                record = build_record(
                    file_name=source.file_name,
                    instance_uid=loaded.instance_uid,
                    source_sha256=source.sha256,
                    source_size_bytes=source.size_bytes,
                    robots=loaded.robots,
                    geometry=loaded.geometry,
                )
                stream.write(dumps_json(record) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
                record_count += 1
                if not _source_unchanged(source):
                    raise CensusError(
                        f"source changed while processing {source.file_name}"
                    )

        for source in sources:
            if not _source_unchanged(source):
                raise CensusError(
                    f"source changed before run finalization: {source.file_name}"
                )

        parsed_records = loads_jsonl(partial_records.read_text(encoding="utf-8"))
        if [record["file"] for record in parsed_records] != [
            source.file_name for source in sources
        ]:
            raise CensusError("final records do not match the explicit selection order")

        final_records = output / "records.jsonl"
        _finalize_new_file(partial_records, final_records)
        manifest.update({
            "status": "COMPLETE",
            "record_count": record_count,
            "artifacts": {"records.jsonl": _artifact_hash(output, "records.jsonl")},
        })
        _write_manifest(output, manifest, replace_existing=True)
        return CensusRun(run_dir=output, manifest=manifest)
    except Exception as error:
        manifest.update({
            "status": "FAILED",
            "record_count": record_count,
            "artifacts": {
                name: _artifact_hash(output, name)
                for name in ("records.jsonl.partial", "records.jsonl")
                if (output / name).is_file()
            },
            "error": f"{current_name}: {type(error).__name__}: {error}",
        })
        try:
            _write_manifest(output, manifest, replace_existing=True)
        except (OSError, CensusError) as manifest_error:
            raise CensusRunError(
                f"run failed at {current_name}: "
                f"{type(error).__name__}: {error}; FAILED-manifest persistence "
                f"failed: {type(manifest_error).__name__}: {manifest_error}; "
                f"the last valid RUNNING manifest is preserved and this run "
                f"must not be treated as COMPLETE; run directory: {output}",
                output,
            ) from error
        raise CensusRunError(
            f"run failed at {current_name}: {error}; incomplete evidence: {output}",
            output,
        ) from error


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=_DATA_DEFAULT)
    parser.add_argument("--names-file", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        run = run_census(
            names_file=args.names_file,
            data_dir=args.data_dir,
            output_dir=args.output_dir,
        )
    except CensusRunError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (CensusError, OSError, RecordError) as error:
        parser.error(str(error))
    print(f"completed {run.manifest['record_count']} selected instances: {run.run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
