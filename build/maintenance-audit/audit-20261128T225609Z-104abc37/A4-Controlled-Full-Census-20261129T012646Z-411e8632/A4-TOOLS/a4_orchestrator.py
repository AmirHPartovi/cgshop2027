"""One-run A4 roster, checkpoint, batch, and integrity orchestrator."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[5]
RUN_ROOT = Path(__file__).resolve().parents[1]
RUN_REL = RUN_ROOT.relative_to(ROOT).as_posix()
TOOL_DIR = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

from a4_aggregate import write_aggregate  # noqa: E402

DATA_DIR = ROOT / "data" / "instances"
A3_RUN = (
    ROOT
    / "build/maintenance-audit/audit-20261128T225609Z-104abc37/"
    "A3-Pilot-20261129T005650Z-8fa5cefb"
)
PHASE03 = ROOT / "build/exact-ip/phase03"
RUN_MANIFEST = RUN_ROOT / "A4-RUN-MANIFEST.json"
ROSTER_TSV = RUN_ROOT / "A4-ROSTER.tsv"
NAMES_FILE = RUN_ROOT / "selected_names.txt"
BATCH_PLAN = RUN_ROOT / "A4-BATCH-PLAN.tsv"
TEST_MATRIX = RUN_ROOT / "A4-TEST-MATRIX.tsv"
PRE_RUN_PROTECTION = RUN_ROOT / "A4-PRE-RUN-PROTECTION.tsv"
EXPECTED_BRANCH = "main"
EXPECTED_HEAD = "4b02590756b386afbc8ff84147355406f8ca3214"
EXPECTED_A3_HEAD = "1fddbddfb799953f07d2b208d4684760e12340fe"
EXPECTED_PARENT = "c95351f67c2023486758f95c4f12d5ffb41636e5"
EXPECTED_A1_HASHES = {
    "tools/instance_census/model_counts.py":
        "f408f06796951cfb59195324cdefdb65c53545ae0145f224bdfffb7cc0362da9",
    "tests/test_instance_census_model_counts.py":
        "4604f2ccee362782b51d87218e5a097a0396360deed03bbecdac4d12c8422c93",
}
HISTORICALLY_UNRESOLVED = frozenset(
    {
        "dke3097_19k_1d6.instance.json",
        "dlb3694_192k_2d9.instance.json",
        "dsj1000_38k_2l3.instance.json",
        "euronight0070000_8749k_3s12.instance.json",
        "fea5557_581k_3p4.instance.json",
        "fht47608_34k_2p4.instance.json",
        "fjr3672_65k_2p4.instance.json",
        "fjs3649_17k_1x7.instance.json",
        "fma21553_34k_2l3.instance.json",
        "fna52057_1415k_2x6.instance.json",
        "fnb1615_603k_3p4.instance.json",
        "fnl4461_57k_2d5.instance.json",
        "fqm5087_1335k_3l3.instance.json",
        "fra1488_81k_2x4.instance.json",
        "frh19289_14k_1p6.instance.json",
        "fry33203_11k_1p4.instance.json",
        "fyg28534_1137k_3d8.instance.json",
        "pr1002_332k_2d12.instance.json",
    }
)
A3_PILOT = (
    "iso4763_6282_1x3.instance.json",
    "iso3713_104k_2p5.instance.json",
    "bva2144_231k_2d5.instance.json",
    "xqd4966_18k_1p5.instance.json",
)
ROSTER_FIELDS = (
    "roster_index", "basename", "relative_path", "size_bytes", "sha256",
    "historical_status", "historical_M", "historical_P", "historical_N",
    "historical_A",
)
PLAN_FIELDS = (
    "batch_id", "batch_type", "batch_index", "ordinal_within_batch",
    "basename", "roster_index", "raw_size_bytes", "raw_sha256",
    "historical_M", "historical_P", "historical_N", "historical_A",
    "resource_risk_rationale", "names_file_path", "planned_output_path",
    "expected_record_count",
)
TEST_FIELDS = (
    "phase", "test_id", "command", "exit_code", "tests_run",
    "elapsed_seconds", "status", "stdout_path", "stderr_path",
)
INSTANCE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.instance\.json\Z")


class A4Error(RuntimeError):
    """Raised when an A4 identity or preservation invariant fails."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_exclusive(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def write_new_atomic(path: Path, content: str) -> None:
    """Atomically publish a new file without replacing an existing artifact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
        descriptor = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    finally:
        if temporary.exists():
            temporary.unlink()


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        descriptor = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    finally:
        if temporary.exists():
            temporary.unlink()


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def write_tsv_exclusive(path: Path, fields: tuple[str, ...], rows: list[dict[str, Any]]) -> None:
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=fields, delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)
        stream.flush()
        os.fsync(stream.fileno())


def _git_output(*arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _safe_repo_file(relative: str) -> Path:
    pure = PurePosixPath(relative)
    if pure.is_absolute() or ".." in pure.parts or "\\" in relative:
        raise A4Error(f"unsafe protected path: {relative}")
    path = ROOT.joinpath(*pure.parts)
    if path.is_symlink():
        raise A4Error(f"protected path is a symlink: {relative}")
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(ROOT.resolve()):
        raise A4Error(f"protected path escapes repository: {relative}")
    if not resolved.is_file():
        raise A4Error(f"protected path is not a regular file: {relative}")
    return resolved


def verify_a3_evidence() -> dict[str, Any]:
    """Revalidate P0 identity, A3 hashes, source hashes, and protected paths."""
    manifest_path = A3_RUN / "A3-PILOT-RUN-MANIFEST.json"
    report_path = A3_RUN / "A3-PILOT-REPORT.md"
    integrity_path = A3_RUN / "A3-PILOT-INTEGRITY-MANIFEST.tsv"
    baseline_path = A3_RUN / "A3-PILOT-PROTECTION-BASELINE.tsv"
    required = (
        report_path, A3_RUN / "A3-PILOT-SELECTION.tsv",
        A3_RUN / "A3-PILOT-RAW-REPARSE.tsv",
        A3_RUN / "A3-PILOT-MODEL-COUNTS.tsv",
        A3_RUN / "A3-PILOT-TEST-MATRIX.tsv",
        manifest_path, integrity_path, baseline_path,
    )
    if any(not path.is_file() for path in required):
        raise A4Error("one or more required A3 evidence files are missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report_text = report_path.read_text(encoding="utf-8")
    if (
        manifest.get("status") != "PASS"
        or manifest.get("repository", {}).get("branch") != EXPECTED_BRANCH
        or manifest.get("repository", {}).get("preflight_head") != EXPECTED_A3_HEAD
        or manifest.get("repository", {}).get("preflight_head_parent") != EXPECTED_PARENT
        or manifest.get("scope", {}).get("official_instances_processed") != 4
        or manifest.get("scope", {}).get("official_roster_size") != 250
    ):
        raise A4Error("A3 manifest identity/scope differs from approved P0 evidence")
    results = manifest.get("results", {})
    if (
        results.get("independent_geometry", {}).get("comparisons") != 80
        or results.get("independent_geometry", {}).get("mismatches") != 0
        or results.get("independent_model_structure", {}).get("comparisons") != 304
        or results.get("independent_model_structure", {}).get("mismatches") != 0
        or results.get("protection", {}).get("frozen_paths") != 3755
        or results.get("protection", {}).get("hash_mismatches") != 0
    ):
        raise A4Error("A3 result metrics differ from approved P0 evidence")
    if "80 comparisons, 0 mismatches" not in report_text or "304 exact" not in report_text:
        raise A4Error("A3 report does not contain its manifest's validation totals")
    if _git_output("rev-parse", "HEAD") != EXPECTED_HEAD:
        raise A4Error("repository HEAD moved beyond the approved A4 baseline")
    if _git_output("branch", "--show-current") != EXPECTED_BRANCH:
        raise A4Error("repository branch moved from main")

    baseline = read_tsv(baseline_path)
    inventory = read_tsv(integrity_path)
    protected = [row for row in inventory if row["classification"] == "preexisting_protected"]
    if len(baseline) != 3755 or len(protected) != 3755:
        raise A4Error("A3 protection inventory does not contain exactly 3,755 rows")
    if len({row["relative_path"] for row in baseline}) != len(baseline):
        raise A4Error("A3 protection baseline contains duplicate paths")
    integrity_by_path = {row["relative_path"]: row for row in inventory}
    mismatches: list[str] = []
    for row in baseline:
        relative = row["relative_path"]
        integrity_row = integrity_by_path.get(relative)
        if (
            integrity_row is None
            or integrity_row["classification"] != "preexisting_protected"
            or integrity_row["sha256_before"] != row["frozen_sha256"]
            or integrity_row["sha256_after"] != row["frozen_sha256"]
        ):
            raise A4Error(f"A3 baseline and integrity manifest disagree: {relative}")
        actual = sha256_file(_safe_repo_file(relative))
        if actual != row["frozen_sha256"]:
            mismatches.append(relative)
    if mismatches:
        raise A4Error(f"A3 protected paths changed: {mismatches[:10]}")

    verified_outputs = 0
    for row in inventory:
        classification = row["classification"]
        if classification not in {"A3_run_output", "official_input", "A3_new_source"}:
            continue
        actual = sha256_file(_safe_repo_file(row["relative_path"]))
        if actual != row["sha256_after"]:
            raise A4Error(f"A3 output/source hash mismatch: {row['relative_path']}")
        verified_outputs += 1
    for relative, expected in EXPECTED_A1_HASHES.items():
        if sha256_file(_safe_repo_file(relative)) != expected:
            raise A4Error(f"required A1 hash mismatch: {relative}")
    if (
        sha256_file(_safe_repo_file("tools/instance_census/a3_pilot_audit.py"))
        != "fdec0512b54e8d13d2f04a0e597ff3866c30f2c0462f961baf11c35d053e4999"
        or sha256_file(_safe_repo_file("tests/test_instance_census_a3_pilot_audit.py"))
        != "4bf1a989b7551ecbd03048efe173b26e6d0c5fb7a569f9dff45e15982f529cdc"
    ):
        raise A4Error("A3 verifier or test differs from P0-verified content")
    return {
        "manifest_path": manifest_path.relative_to(ROOT).as_posix(),
        "a3_baseline_head": EXPECTED_A3_HEAD,
        "a4_head": EXPECTED_HEAD,
        "protected_paths": len(baseline),
        "protected_hash_mismatches": 0,
        "a3_outputs_and_sources_hash_checked": verified_outputs,
        "a1_hashes": "PASS",
        "a3_verifier_test_hashes": "PASS",
    }


def git_state() -> dict[str, Any]:
    branch = _git_output("branch", "--show-current")
    head = _git_output("rev-parse", "HEAD")
    staged = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode
    tracked = subprocess.run(["git", "diff", "--quiet"], cwd=ROOT).returncode
    status = _git_output("status", "--short", "--untracked-files=all")
    unexpected: list[str] = []
    for line in status.splitlines():
        if not line:
            continue
        path = line[3:]
        if not path.startswith(RUN_REL + "/"):
            unexpected.append(line)
    return {
        "branch": branch,
        "head": head,
        "index_clean": staged == 0,
        "tracked_worktree_clean": tracked == 0,
        "unexpected_status_entries": unexpected,
        "status_text": status,
    }


def initialize_manifest() -> dict[str, Any]:
    if RUN_MANIFEST.exists():
        try:
            manifest = json.loads(RUN_MANIFEST.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as error:
            raise A4Error(f"existing A4 checkpoint is corrupt: {error}") from error
        if manifest.get("run_id") != RUN_ROOT.name.removeprefix("A4-Controlled-Full-Census-"):
            raise A4Error("A4 checkpoint run ID does not match its directory")
        return manifest
    baseline_hash = sha256_file(PRE_RUN_PROTECTION)
    distribution = importlib.metadata.version("cgshop2027-pyutils")
    import cgshop2027_pyutils

    module_version = getattr(cgshop2027_pyutils, "__version__", None)
    state = git_state()
    if (
        state["branch"] != EXPECTED_BRANCH
        or state["head"] != EXPECTED_HEAD
        or not state["index_clean"]
        or not state["tracked_worktree_clean"]
        or state["unexpected_status_entries"]
    ):
        raise A4Error("initial A4 Git preflight failed")
    manifest = {
        "schema_version": 1,
        "run_id": RUN_ROOT.name.removeprefix("A4-Controlled-Full-Census-"),
        "status": "PREFLIGHT",
        "started_at": utc_now(),
        "last_updated_at": utc_now(),
        "repository": {
            "branch": state["branch"],
            "head": state["head"],
            "a3_execution_head": EXPECTED_A3_HEAD,
            "index_clean_at_preflight": True,
            "tracked_worktree_clean_at_preflight": True,
            "commit_created": False,
            "remote_operations": 0,
        },
        "environment": {
            "python_executable": sys.executable,
            "python_version": sys.version,
            "geometry_distribution": "cgshop2027-pyutils",
            "geometry_distribution_version": distribution,
            "geometry_module_version": module_version,
            "version_discrepancy": (
                f"distribution metadata {distribution}; module __version__ {module_version}"
                if module_version is not None and module_version != distribution
                else None
            ),
            "dependencies_changed": False,
        },
        "pre_run_protection": {
            "path": PRE_RUN_PROTECTION.relative_to(RUN_ROOT).as_posix(),
            "sha256": baseline_hash,
            "paths": len(read_tsv(PRE_RUN_PROTECTION)),
        },
        "a3_evidence": {},
        "resource_policy": {},
        "roster": {"status": "NOT_FROZEN", "count": 0, "sha256": None},
        "batch_plan": {
            "status": "NOT_FROZEN",
            "count": 0,
            "sha256": None,
            "ordinary_batch_max": 10,
        },
        "current_batch": None,
        "batches": {},
        "aggregate": {
            "status": "NOT_STARTED",
            "directory": "aggregate",
            "derived_from_batch_runs": True,
        },
        "final_report": {"status": "NOT_STARTED", "path": "aggregate/validated-report.md"},
        "census_status": "BLOCKED",
        "validation_status": "BLOCKED",
        "outstanding_failures": [],
        "limitations": [
            "A3 Python-traced allocation figures are not process RSS.",
            "A4 RSS guard uses sampled process-tree RSS plus /usr/bin/time -l; it is not a kernel-enforced memory limit.",
        ],
    }
    atomic_json(RUN_MANIFEST, manifest)
    return manifest


def checkpoint(manifest: dict[str, Any], status: str | None = None) -> None:
    if status is not None:
        manifest["status"] = status
    manifest["last_updated_at"] = utc_now()
    atomic_json(RUN_MANIFEST, manifest)


def _run_logged(
    command: list[str], stdout_path: Path, stderr_path: Path, *, cwd: Path = ROOT
) -> tuple[int, float, str, str]:
    started = time.monotonic()
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    with stdout_path.open("x", encoding="utf-8") as stdout, stderr_path.open(
        "x", encoding="utf-8"
    ) as stderr:
        result = subprocess.run(
            command, cwd=cwd, env=env, stdout=stdout, stderr=stderr, check=False
        )
    elapsed = time.monotonic() - started
    return result.returncode, elapsed, stdout_path.read_text(errors="replace"), stderr_path.read_text(errors="replace")


def run_test_commands(phase: str, commands: list[tuple[str, list[str]]]) -> list[dict[str, Any]]:
    rows = read_tsv(TEST_MATRIX) if TEST_MATRIX.exists() else []
    new_results: list[dict[str, Any]] = []
    for test_id, command in commands:
        prefix = f"{phase}-{test_id}"
        stdout_path = RUN_ROOT / "logs/tests" / f"{prefix}.stdout.log"
        if stdout_path.exists():
            attempt = 2
            while (
                RUN_ROOT / "logs/tests"
                / f"{prefix}-attempt-{attempt:03d}.stdout.log"
            ).exists():
                attempt += 1
            prefix = f"{prefix}-attempt-{attempt:03d}"
        stdout_path = RUN_ROOT / "logs/tests" / f"{prefix}.stdout.log"
        stderr_path = RUN_ROOT / "logs/tests" / f"{prefix}.stderr.log"
        exit_code, elapsed, stdout, stderr = _run_logged(
            command, stdout_path, stderr_path
        )
        match = re.search(r"Ran\s+(\d+)\s+tests?", stdout + "\n" + stderr)
        count = int(match.group(1)) if match else 0
        row = {
            "phase": phase,
            "test_id": test_id,
            "command": json.dumps(command, ensure_ascii=False),
            "exit_code": exit_code,
            "tests_run": count,
            "elapsed_seconds": f"{elapsed:.6f}",
            "status": "PASS" if exit_code == 0 else "FAIL",
            "stdout_path": stdout_path.relative_to(RUN_ROOT).as_posix(),
            "stderr_path": stderr_path.relative_to(RUN_ROOT).as_posix(),
        }
        rows.append(row)
        new_results.append(row)
        if exit_code != 0:
            raise A4Error(
                f"{phase} test {test_id} failed with exit {exit_code}: "
                f"{stderr[-1000:]}"
            )
    temporary = TEST_MATRIX.with_name(f".{TEST_MATRIX.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=TEST_FIELDS, delimiter="\t", lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, TEST_MATRIX)
    finally:
        if temporary.exists():
            temporary.unlink()
    return new_results


def verify_approved_preflight(manifest: dict[str, Any]) -> dict[str, Any]:
    state = git_state()
    if (
        state["branch"] != EXPECTED_BRANCH
        or state["head"] != EXPECTED_HEAD
        or not state["index_clean"]
        or not state["tracked_worktree_clean"]
        or state["unexpected_status_entries"]
    ):
        raise A4Error(f"updated A4 preflight failed: {state}")
    evidence = verify_a3_evidence()
    manifest["repository"].update(state)
    manifest["a3_evidence"] = evidence
    resource = subprocess.run(
        ["sysctl", "-n", "hw.memsize"], check=True, capture_output=True, text=True
    )
    physical_bytes = int(resource.stdout.strip())
    pressure = subprocess.run(
        ["memory_pressure"], check=True, capture_output=True, text=True
    ).stdout
    vm_stat = subprocess.run(["vm_stat"], check=True, capture_output=True, text=True).stdout
    ceiling = min(8 * 1024**3, physical_bytes // 2)
    resource_path = RUN_ROOT / "logs/preflight/resource-state.txt"
    if resource_path.exists():
        attempt = 2
        while (resource_path.parent / f"resource-state-attempt-{attempt:03d}.txt").exists():
            attempt += 1
        resource_path = resource_path.parent / f"resource-state-attempt-{attempt:03d}.txt"
    write_exclusive(
        resource_path,
        f"sysctl hw.memsize bytes: {physical_bytes}\n"
        f"per-child ceiling bytes: {ceiling}\n"
        f"memory_pressure:\n{pressure}\nvm_stat:\n{vm_stat}",
    )
    manifest["resource_policy"] = {
        "physical_memory_bytes": physical_bytes,
        "available_memory_observation": pressure.strip(),
        "vm_stat_path": resource_path.relative_to(RUN_ROOT).as_posix(),
        "per_child_ceiling_bytes": ceiling,
        "calculation": "min(8 GiB, 50% of physical memory)",
        "monitor": "sampled process-tree RSS every 0.25s plus /usr/bin/time -l exact child maximum RSS when emitted",
        "hard_os_memory_cap": False,
    }
    return manifest


def _phase03_identity() -> tuple[dict[str, tuple[int, str]], dict[str, dict[str, Any]]]:
    census_path = PHASE03 / "census.json"
    table_path = PHASE03 / "instances.tsv"
    report_path = PHASE03 / "REPORT.md"
    if sha256_file(census_path) != "a6b644b7c039525b856babff2362115ede7f4085fd33ac3a93d1a51ae5d16711":
        raise A4Error("historical Phase-03 census.json hash differs from its report")
    if sha256_file(table_path) != "f832634f2650a2768c243b5feb2ac0fa15972897743cf4e130c254b9468bbab4":
        raise A4Error("historical Phase-03 instances.tsv hash differs from its report")
    if not report_path.is_file():
        raise A4Error("historical Phase-03 report is missing")
    document = json.loads(census_path.read_text(encoding="utf-8"))
    inventory = {}
    for entry in document["dataset_inventory"]:
        if entry.get("classification") == "official-contest":
            name = PurePosixPath(entry["path"]).name
            if name in inventory:
                raise A4Error(f"duplicate official Phase-03 inventory basename: {name}")
            inventory[name] = (
                entry["size_bytes"],
                entry["sha256"],
            )
    geometries = {}
    for row in document["instances"]:
        name = row["file"]
        if name in geometries:
            raise A4Error(f"duplicate historical geometry row: {name}")
        geometries[name] = {
            "M": int(row["m"]),
            "P": int(row["crel"]),
            "N": int(row["N"]),
            "A": int(row["A_formula"]),
        }
    recorded_unresolved = set(document["remaining_instances"])
    if (
        len(inventory) != 250
        or len(geometries) != 232
        or recorded_unresolved != HISTORICALLY_UNRESOLVED
        or set(geometries) & recorded_unresolved
        or set(geometries) | recorded_unresolved != set(inventory)
    ):
        raise A4Error("historical 232+18 partition disagrees with official inventory")
    return inventory, geometries


def validate_official_names(names: list[str]) -> None:
    if len(names) != 250 or len(set(names)) != 250:
        raise A4Error("official roster must contain exactly 250 unique basenames")
    if not HISTORICALLY_UNRESOLVED.issubset(names):
        raise A4Error("one or more historically unresolved names are missing")
    if not set(A3_PILOT).issubset(names):
        raise A4Error("one or more A3 pilot names are missing from official roster")
    if any(not INSTANCE_NAME.fullmatch(name) for name in names):
        raise A4Error("roster contains a non-official instance basename")


def build_roster() -> tuple[list[dict[str, Any]], str]:
    if ROSTER_TSV.exists() or NAMES_FILE.exists() or (RUN_ROOT / "A4-ROSTER-SHA256.txt").exists():
        raise A4Error("roster artifacts already exist; refusing to overwrite")
    data_root = DATA_DIR.resolve(strict=True)
    entries = list(os.scandir(data_root))
    names: list[str] = []
    for entry in entries:
        if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
            raise A4Error(f"non-regular or symlink entry in official root: {entry.name}")
        if not INSTANCE_NAME.fullmatch(entry.name):
            raise A4Error(f"non-official direct entry in official root: {entry.name}")
        names.append(entry.name)
    names.sort()
    validate_official_names(names)
    historic_inventory, historical_geometry = _phase03_identity()
    if set(historic_inventory) != set(names):
        raise A4Error("Phase-03 official inventory names differ from direct roster")

    rows: list[dict[str, Any]] = []
    for index, name in enumerate(names, start=1):
        path = data_root / name
        resolved = path.resolve(strict=True)
        resolved.relative_to(data_root)
        size = resolved.stat().st_size
        digest = sha256_file(resolved)
        if historic_inventory[name] != (size, digest):
            raise A4Error(f"official source differs from Phase-03 hash inventory: {name}")
        if name in historical_geometry:
            geometry = historical_geometry[name]
            historical_status = "HASH_MATCHED_HISTORICAL_GEOMETRY"
        else:
            geometry = {"M": "", "P": "", "N": "", "A": ""}
            historical_status = "PREVIOUSLY_UNRESOLVED"
        rows.append(
            {
                "roster_index": index,
                "basename": name,
                "relative_path": name,
                "size_bytes": size,
                "sha256": digest,
                "historical_status": historical_status,
                "historical_M": geometry["M"],
                "historical_P": geometry["P"],
                "historical_N": geometry["N"],
                "historical_A": geometry["A"],
            }
        )
    write_tsv_exclusive(ROSTER_TSV, ROSTER_FIELDS, rows)
    write_exclusive(NAMES_FILE, "".join(name + "\n" for name in names))
    names_hash = sha256_file(NAMES_FILE)
    write_exclusive(
        RUN_ROOT / "A4-ROSTER-SHA256.txt",
        f"{names_hash}  selected_names.txt\n",
    )
    return rows, names_hash


def plan_batches(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if BATCH_PLAN.exists():
        raise A4Error("batch plan already exists; refusing to overwrite")
    (RUN_ROOT / "selections").mkdir(exist_ok=True)
    batches: list[tuple[str, list[dict[str, Any]], str]] = []
    ordinary: list[dict[str, Any]] = []

    def flush_ordinary() -> None:
        nonlocal ordinary
        if ordinary:
            batches.append(("STANDARD", ordinary, "historical metrics within all escalation indicators"))
            ordinary = []

    for row in rows:
        name = row["basename"]
        if name in HISTORICALLY_UNRESOLVED:
            flush_ordinary()
            batches.append(
                (
                    "HISTORICALLY_UNRESOLVED_SINGLETON",
                    [row],
                    "officially unresolved input isolated as required",
                )
            )
            continue
        metrics = {
            "M": int(row["historical_M"]),
            "P": int(row["historical_P"]),
            "N": int(row["historical_N"]),
            "A": int(row["historical_A"]),
        }
        exceeded = [
            f"{key}={value}>{limit}"
            for key, value, limit in (
                ("M", metrics["M"], 250000),
                ("P", metrics["P"], 250000),
                ("N", metrics["N"], 500000),
                ("A", metrics["A"], 2000000),
            )
            if value > limit
        ]
        if exceeded:
            flush_ordinary()
            batches.append(
                (
                    "LARGE_SINGLETON",
                    [row],
                    "hash-matched historical geometry exceeds " + ", ".join(exceeded),
                )
            )
            continue
        ordinary.append(row)
        if len(ordinary) == 10:
            flush_ordinary()
    flush_ordinary()

    plan: list[dict[str, Any]] = []
    for batch_index, (batch_type, members, rationale) in enumerate(batches, start=1):
        batch_id = f"batch-{batch_index:03d}"
        names_path = RUN_ROOT / "selections" / f"{batch_id}.txt"
        write_exclusive(names_path, "".join(row["basename"] + "\n" for row in members))
        output_path = f"batches/{batch_id}/attempt-001/census"
        for ordinal, row in enumerate(members, start=1):
            plan.append(
                {
                    "batch_id": batch_id,
                    "batch_type": batch_type,
                    "batch_index": batch_index,
                    "ordinal_within_batch": ordinal,
                    "basename": row["basename"],
                    "roster_index": row["roster_index"],
                    "raw_size_bytes": row["size_bytes"],
                    "raw_sha256": row["sha256"],
                    "historical_M": row["historical_M"],
                    "historical_P": row["historical_P"],
                    "historical_N": row["historical_N"],
                    "historical_A": row["historical_A"],
                    "resource_risk_rationale": rationale,
                    "names_file_path": names_path.relative_to(RUN_ROOT).as_posix(),
                    "planned_output_path": output_path,
                    "expected_record_count": len(members),
                }
            )
    union = [row["basename"] for row in plan]
    names = [row["basename"] for row in rows]
    if len(union) != 250 or len(set(union)) != 250 or set(union) != set(names):
        raise A4Error("batch plan union is not exactly the official roster")
    for batch_id in {row["batch_id"] for row in plan}:
        selected = [row for row in plan if row["batch_id"] == batch_id]
        batch_type = selected[0]["batch_type"]
        if len(selected) > 10 or (
            batch_type != "STANDARD" and len(selected) != 1
        ):
            raise A4Error(f"batch-size policy violation: {batch_id}")
    write_tsv_exclusive(BATCH_PLAN, PLAN_FIELDS, plan)
    return plan


def _process_tree_rss(root_pid: int) -> int:
    result = subprocess.run(
        ["ps", "-axo", "pid=,ppid=,rss="],
        capture_output=True,
        text=True,
        check=True,
    )
    process_rows: dict[int, tuple[int, int]] = {}
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) != 3:
            continue
        pid, parent, rss_kib = map(int, parts)
        process_rows[pid] = (parent, rss_kib)
    descendants = {root_pid}
    changed = True
    while changed:
        changed = False
        for pid, (parent, _) in process_rows.items():
            if parent in descendants and pid not in descendants:
                descendants.add(pid)
                changed = True
    return sum(process_rows[pid][1] for pid in descendants if pid in process_rows) * 1024


def _signal_child_group(process: subprocess.Popen[Any], signal_number: int) -> None:
    if process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal_number)
    except (ProcessLookupError, PermissionError):
        if process.poll() is not None:
            return
        try:
            process.send_signal(signal_number)
        except ProcessLookupError:
            return


def run_measured(
    command: list[str],
    *,
    cwd: Path,
    stdout_path: Path,
    stderr_path: Path,
    resource_path: Path,
    memory_ceiling: int,
    monitor: bool = True,
) -> dict[str, Any]:
    """Run a local child with separate logs, /usr/bin/time, and sampled RSS."""
    for path in (stdout_path, stderr_path, resource_path):
        if path.exists():
            raise A4Error(f"refusing to overwrite process log: {path}")
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["A4_CHILD_STDOUT"] = str(stdout_path)
    env["A4_CHILD_STDERR"] = str(stderr_path)
    shell_wrapper = 'exec "$@" >"$A4_CHILD_STDOUT" 2>"$A4_CHILD_STDERR"'
    wrapped = [
        "/usr/bin/time",
        "-l",
        "/bin/sh",
        "-c",
        shell_wrapper,
        "a4-child",
        *command,
    ]
    started = time.monotonic()
    max_sampled_rss = 0
    resource_stopped = False
    stop_reason: str | None = None
    monitor_error: str | None = None
    with resource_path.open("x", encoding="utf-8") as resource_stream:
        process = subprocess.Popen(
            wrapped,
            cwd=cwd,
            env=env,
            stdout=resource_stream,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        while process.poll() is None:
            if monitor:
                try:
                    sampled = _process_tree_rss(process.pid)
                    if sampled <= 0:
                        if process.poll() is not None:
                            break
                        time.sleep(0.05)
                        if process.poll() is not None:
                            break
                        sampled = _process_tree_rss(process.pid)
                        if sampled <= 0:
                            raise A4Error(
                                "process-tree RSS monitor returned no measurable process"
                            )
                except (A4Error, OSError, subprocess.SubprocessError, ValueError) as error:
                    monitor_error = f"{type(error).__name__}: {error}"
                    stop_reason = "MONITOR_ERROR"
                    _signal_child_group(process, signal.SIGTERM)
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        _signal_child_group(process, signal.SIGKILL)
                    break
                max_sampled_rss = max(max_sampled_rss, sampled)
                if sampled > memory_ceiling:
                    resource_stopped = True
                    stop_reason = "RSS_LIMIT"
                    _signal_child_group(process, signal.SIGTERM)
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        _signal_child_group(process, signal.SIGKILL)
                    break
            time.sleep(0.25)
        exit_code = process.wait()
        resource_stream.flush()
        os.fsync(resource_stream.fileno())
    elapsed = time.monotonic() - started
    resource_text = resource_path.read_text(encoding="utf-8", errors="replace")
    rss_match = re.search(r"(\d+)\s+maximum resident set size", resource_text)
    peak_rss = int(rss_match.group(1)) if rss_match else None
    return {
        "exit_code": exit_code,
        "elapsed_seconds": elapsed,
        "peak_rss_bytes": peak_rss,
        "max_sampled_process_tree_rss_bytes": max_sampled_rss or None,
        "sample_interval_seconds": 0.25 if monitor else None,
        "resource_stopped": resource_stopped,
        "stop_reason": stop_reason,
        "monitor_error": monitor_error,
        "resource_log": resource_path.relative_to(RUN_ROOT).as_posix(),
    }


def _read_roster() -> list[dict[str, str]]:
    rows = read_tsv(ROSTER_TSV)
    names = [row["basename"] for row in rows]
    validate_official_names(names)
    if names != sorted(names):
        raise A4Error("frozen roster order is not ascending basename order")
    if NAMES_FILE.read_text(encoding="utf-8") != "".join(name + "\n" for name in names):
        raise A4Error("selected_names.txt differs from frozen roster order")
    names_hash_file = (RUN_ROOT / "A4-ROSTER-SHA256.txt").read_text(encoding="utf-8").split()
    if not names_hash_file or names_hash_file[0] != sha256_file(NAMES_FILE):
        raise A4Error("selected names hash does not match frozen file")
    return rows


def _read_plan() -> list[dict[str, str]]:
    rows = read_tsv(BATCH_PLAN)
    roster = _read_roster()
    roster_names = [row["basename"] for row in roster]
    plan_names = [row["basename"] for row in rows]
    if len(plan_names) != 250 or len(set(plan_names)) != 250 or set(plan_names) != set(roster_names):
        raise A4Error("frozen batch plan is not a unique exact roster partition")
    selection_map: dict[str, list[str]] = {}
    for row in rows:
        selection_map.setdefault(row["batch_id"], []).append(row["basename"])
    for batch_id, names in selection_map.items():
        plan_rows = [row for row in rows if row["batch_id"] == batch_id]
        if len(names) != int(plan_rows[0]["expected_record_count"]):
            raise A4Error(f"plan count mismatch for {batch_id}")
        if names != [
            row["basename"]
            for row in sorted(plan_rows, key=lambda item: int(item["ordinal_within_batch"]))
        ]:
            raise A4Error(f"plan order mismatch for {batch_id}")
        if len(names) > 10 or (
            plan_rows[0]["batch_type"] != "STANDARD" and len(names) != 1
        ):
            raise A4Error(f"batch size policy mismatch for {batch_id}")
        selection = RUN_ROOT / plan_rows[0]["names_file_path"]
        if selection.read_text(encoding="utf-8") != "".join(name + "\n" for name in names):
            raise A4Error(f"selection file differs from plan: {batch_id}")
    return rows


def _source_map(roster: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    return {row["basename"]: row for row in roster}


def _verify_source(row: dict[str, str]) -> None:
    path = DATA_DIR / row["relative_path"]
    if path.is_symlink() or not path.is_file():
        raise A4Error(f"source is missing, nonregular, or symlinked: {row['basename']}")
    resolved = path.resolve(strict=True)
    resolved.relative_to(DATA_DIR.resolve(strict=True))
    if (
        resolved.stat().st_size != int(row["size_bytes"])
        or sha256_file(resolved) != row["sha256"]
    ):
        raise A4Error(f"source changed from frozen roster identity: {row['basename']}")


def _attempt_paths(batch_id: str, attempt_number: int) -> tuple[Path, Path, Path]:
    attempt = RUN_ROOT / "batches" / batch_id / f"attempt-{attempt_number:03d}"
    return attempt, attempt / "census", attempt / "logs"


def _validate_completed_attempt(
    batch_id: str,
    attempt_number: int,
    planned_rows: list[dict[str, str]],
    source_by_name: dict[str, dict[str, str]],
    *,
    run_reconciliation: bool,
) -> dict[str, Any]:
    attempt, census_dir, logs = _attempt_paths(batch_id, attempt_number)
    manifest_path = attempt / "attempt-manifest.json"
    if not manifest_path.is_file():
        raise A4Error(f"attempt manifest missing: {manifest_path}")
    attempt_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if attempt_manifest.get("status") != "BATCH_COMPLETE":
        raise A4Error(f"attempt is not marked BATCH_COMPLETE: {batch_id}")
    run_manifest = json.loads((census_dir / "run_manifest.json").read_text(encoding="utf-8"))
    expected_names = [row["basename"] for row in planned_rows]
    records_path = census_dir / "records.jsonl"
    if (
        run_manifest.get("status") != "COMPLETE"
        or run_manifest.get("record_count") != len(expected_names)
        or run_manifest.get("selected_files") != expected_names
        or sha256_file(records_path) != run_manifest.get("artifacts", {}).get("records.jsonl")
    ):
        raise A4Error(f"census run manifest/artifact invalid for {batch_id}")
    if (
        attempt_manifest.get("planned_names") != expected_names
        or attempt_manifest.get("records_sha256") != sha256_file(records_path)
        or attempt_manifest.get("record_count") != len(expected_names)
        or attempt_manifest.get("census_run_id") != run_manifest.get("run_id")
    ):
        raise A4Error(f"accepted attempt manifest does not match batch artifacts: {batch_id}")
    from tools.instance_census.records import loads_jsonl

    records = loads_jsonl(records_path.read_text(encoding="utf-8"))
    if [record["file"] for record in records] != expected_names:
        raise A4Error(f"record order/count mismatch for {batch_id}")
    for record in records:
        source_row = source_by_name[record["file"]]
        _verify_source(source_row)
        if (
            record["source"]["sha256"] != source_row["sha256"]
            or record["source"]["size_bytes"] != int(source_row["size_bytes"])
        ):
            raise A4Error(f"record source identity mismatch: {record['file']}")
    if run_reconciliation:
        reconcile_stdout = logs / "resume-reconcile.stdout.log"
        reconcile_stderr = logs / "resume-reconcile.stderr.log"
        resources = logs / "resume-reconcile.resource.log"
        result = run_measured(
            [
                ".venv/bin/python", "-B", "-m", "tools.instance_census.reconcile",
                str(census_dir), "--data-dir", str(DATA_DIR),
            ],
            cwd=ROOT,
            stdout_path=reconcile_stdout,
            stderr_path=reconcile_stderr,
            resource_path=resources,
            memory_ceiling=8 * 1024**3,
        )
        if result["exit_code"] != 0:
            raise A4Error(f"fresh resume reconciliation failed: {batch_id}")
        if f"validated {len(expected_names)} records" not in reconcile_stdout.read_text():
            raise A4Error(f"fresh resume reconciliation count mismatch: {batch_id}")
    return {
        "run_id": run_manifest["run_id"],
        "record_count": len(records),
        "records_sha256": sha256_file(records_path),
        "records": records,
        "attempt_path": attempt.relative_to(RUN_ROOT).as_posix(),
    }


def _write_attempt_manifest(path: Path, manifest: dict[str, Any]) -> None:
    atomic_json(path, manifest)


def _process_batch(
    batch_id: str,
    planned_rows: list[dict[str, str]],
    attempt_number: int,
    source_by_name: dict[str, dict[str, str]],
    manifest: dict[str, Any],
    *,
    retry_reason: str | None,
) -> dict[str, Any]:
    attempt, census_dir, logs = _attempt_paths(batch_id, attempt_number)
    attempt.mkdir(parents=True, exist_ok=False)
    logs.mkdir()
    names_file = RUN_ROOT / planned_rows[0]["names_file_path"]
    names = [row["basename"] for row in planned_rows]
    if names_file.read_text(encoding="utf-8") != "".join(name + "\n" for name in names):
        raise A4Error(f"selection no longer matches immutable plan: {batch_id}")
    before: dict[str, dict[str, Any]] = {}
    for name in names:
        row = source_by_name[name]
        _verify_source(row)
        before[name] = {
            "size_bytes": int(row["size_bytes"]),
            "sha256": sha256_file(DATA_DIR / name),
        }
    expected_census = attempt / "census"
    if (attempt_number == 1 and
            expected_census != RUN_ROOT / planned_rows[0]["planned_output_path"]):
        raise A4Error(f"attempt-001 census output differs from frozen plan: {batch_id}")
    if expected_census.exists():
        raise A4Error(f"planned census output path is not fresh: {expected_census}")
    command = [
        ".venv/bin/python", "-B", "-m", "tools.instance_census.census",
        "--data-dir", "data/instances",
        "--names-file", str(names_file.relative_to(ROOT)),
        "--output-dir", str(expected_census.relative_to(ROOT)),
    ]
    command_record = {
        "argv": command,
        "cwd": str(ROOT),
        "env": {"PYTHONDONTWRITEBYTECODE": "1"},
        "started_at": utc_now(),
        "source_pre_hashes": before,
        "retry_reason": retry_reason,
    }
    write_exclusive(
        logs / "census-command.json",
        json.dumps(command_record, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )
    attempt_manifest = {
        "schema_version": 1,
        "batch_id": batch_id,
        "attempt": attempt_number,
        "status": "RUNNING",
        "started_at": command_record["started_at"],
        "names_file": names_file.relative_to(RUN_ROOT).as_posix(),
        "names_file_sha256": sha256_file(names_file),
        "planned_names": names,
        "source_pre_hashes": before,
        "command": command,
        "working_directory": str(ROOT),
        "retry_reason": retry_reason,
        "census_run_id": None,
        "record_count": 0,
        "exit_code": None,
        "elapsed_seconds": None,
        "peak_rss_bytes": None,
        "sampled_process_tree_peak_rss_bytes": None,
        "reconciliation": None,
        "failure": None,
    }
    attempt_manifest_path = attempt / "attempt-manifest.json"
    _write_attempt_manifest(attempt_manifest_path, attempt_manifest)
    memory_ceiling = int(manifest["resource_policy"]["per_child_ceiling_bytes"])
    process = run_measured(
        command,
        cwd=ROOT,
        stdout_path=logs / "census.stdout.log",
        stderr_path=logs / "census.stderr.log",
        resource_path=logs / "census.resource.log",
        memory_ceiling=memory_ceiling,
    )
    attempt_manifest.update(
        {
            "finished_at": utc_now(),
            "exit_code": process["exit_code"],
            "elapsed_seconds": process["elapsed_seconds"],
            "peak_rss_bytes": process["peak_rss_bytes"],
            "sampled_process_tree_peak_rss_bytes":
                process["max_sampled_process_tree_rss_bytes"],
            "resource_stopped": process["resource_stopped"],
        }
    )
    write_exclusive(
        logs / "census-process-result.json",
        json.dumps(process, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )
    if process["stop_reason"] is not None:
        attempt_manifest["status"] = (
            "RESOURCE_STOPPED"
            if process["stop_reason"] == "RSS_LIMIT"
            else "RESOURCE_MONITOR_FAILED"
        )
        attempt_manifest["failure"] = (
            "sampled process-tree RSS exceeded configured ceiling"
            if process["stop_reason"] == "RSS_LIMIT"
            else process["monitor_error"]
        )
        _write_attempt_manifest(attempt_manifest_path, attempt_manifest)
        return attempt_manifest
    if process["exit_code"] != 0:
        attempt_manifest["status"] = "BATCH_FAILED"
        attempt_manifest["failure"] = (
            logs / "census.stderr.log"
        ).read_text(encoding="utf-8", errors="replace")[-4000:]
        _write_attempt_manifest(attempt_manifest_path, attempt_manifest)
        return attempt_manifest

    try:
        run_manifest_path = census_dir / "run_manifest.json"
        records_path = census_dir / "records.jsonl"
        run_manifest = json.loads(run_manifest_path.read_text(encoding="utf-8"))
        if (
            run_manifest.get("status") != "COMPLETE"
            or run_manifest.get("record_count") != len(names)
            or run_manifest.get("selected_files") != names
            or not records_path.is_file()
            or sha256_file(records_path)
            != run_manifest.get("artifacts", {}).get("records.jsonl")
        ):
            raise A4Error("census run manifest or records artifact is incomplete")
        from tools.instance_census.records import loads_jsonl

        records = loads_jsonl(records_path.read_text(encoding="utf-8"))
        if [record["file"] for record in records] != names:
            raise A4Error("census records do not match exact planned order")
        for record in records:
            source_row = source_by_name[record["file"]]
            _verify_source(source_row)
            if (
                record["source"]["sha256"] != source_row["sha256"]
                or record["source"]["size_bytes"] != int(source_row["size_bytes"])
            ):
                raise A4Error(f"census record identity mismatch: {record['file']}")
        reconcile_result = run_measured(
            [
                ".venv/bin/python", "-B", "-m", "tools.instance_census.reconcile",
                str(census_dir), "--data-dir", str(DATA_DIR),
            ],
            cwd=ROOT,
            stdout_path=logs / "reconcile.stdout.log",
            stderr_path=logs / "reconcile.stderr.log",
            resource_path=logs / "reconcile.resource.log",
            memory_ceiling=memory_ceiling,
        )
        reconcile_stdout = (logs / "reconcile.stdout.log").read_text(
            encoding="utf-8", errors="replace"
        )
        if (
            reconcile_result["exit_code"] != 0
            or reconcile_result["resource_stopped"]
            or f"validated {len(names)} records" not in reconcile_stdout
        ):
            attempt_manifest["status"] = "BATCH_FAILED"
            attempt_manifest["failure"] = "read-only reconciliation did not validate exact batch count"
            attempt_manifest["reconciliation"] = reconcile_result
            _write_attempt_manifest(attempt_manifest_path, attempt_manifest)
            return attempt_manifest
        after = {}
        for name in names:
            _verify_source(source_by_name[name])
            after[name] = {
                "size_bytes": (DATA_DIR / name).stat().st_size,
                "sha256": sha256_file(DATA_DIR / name),
            }
            if after[name] != before[name]:
                raise A4Error(f"raw source changed during batch: {name}")
        attempt_manifest.update(
            {
                "status": "BATCH_COMPLETE",
                "source_post_hashes": after,
                "census_run_id": run_manifest["run_id"],
                "record_count": len(records),
                "records_sha256": sha256_file(records_path),
                "reconciliation": {
                    "exit_code": reconcile_result["exit_code"],
                    "stdout": reconcile_stdout.strip(),
                    "stderr_path": (logs / "reconcile.stderr.log").relative_to(RUN_ROOT).as_posix(),
                    "elapsed_seconds": reconcile_result["elapsed_seconds"],
                    "peak_rss_bytes": reconcile_result["peak_rss_bytes"],
                },
            }
        )
        _write_attempt_manifest(attempt_manifest_path, attempt_manifest)
        return attempt_manifest
    except Exception as error:
        attempt_manifest["status"] = "BATCH_FAILED"
        attempt_manifest["failure"] = f"{type(error).__name__}: {error}"
        _write_attempt_manifest(attempt_manifest_path, attempt_manifest)
        return attempt_manifest


def _build_geometry_and_model_rows(
    plan: list[dict[str, str]],
    manifest: dict[str, Any],
    source_by_name: dict[str, dict[str, str]],
) -> tuple[int, int, int]:
    """Verify every accepted record's geometry, then emit detailed A1 counts."""
    from tools.instance_census.records import loads_jsonl
    from tools.instance_census.model_counts import count_model_sizes
    from tools.instance_census.a3_pilot_audit import GEOMETRY_FIELDS

    geometry_rows: list[dict[str, Any]] = []
    model_rows: list[dict[str, Any]] = []
    batches: dict[str, list[dict[str, str]]] = {}
    for row in plan:
        batches.setdefault(row["batch_id"], []).append(row)
    accepted_records: list[tuple[dict[str, str], dict[str, Any]]] = []
    for batch_id, batch_rows in batches.items():
        batch_state = manifest["batches"].get(batch_id, {})
        if batch_state.get("status") != "BATCH_COMPLETE":
            continue
        attempt_number = int(batch_state["accepted_attempt"])
        _, census_dir, _ = _attempt_paths(batch_id, attempt_number)
        records = loads_jsonl((census_dir / "records.jsonl").read_text(encoding="utf-8"))
        for row, record in zip(batch_rows, records, strict=True):
            accepted_records.append((row, record))
    if len(accepted_records) != 250:
        raise A4Error("geometry/model audit requires 250 accepted batch records")

    result_root = RUN_ROOT / "geometry-results"
    result_root.mkdir(exist_ok=True)
    for ordinal, (plan_row, record) in enumerate(accepted_records, start=1):
        name = plan_row["basename"]
        batch_state = manifest["batches"][plan_row["batch_id"]]
        attempt_number = int(batch_state["accepted_attempt"])
        _, census_dir, _ = _attempt_paths(plan_row["batch_id"], attempt_number)
        result_dir = result_root / f"{ordinal:03d}-{name.removesuffix('.instance.json')}"
        result_dir.mkdir(exist_ok=True)
        saved = sorted(result_dir.glob("attempt-*.json"))
        result_path = saved[-1] if saved else None
        if result_path is not None:
            result_data = json.loads(result_path.read_text(encoding="utf-8"))
            if (
                result_data.get("instance") != name
                or result_data.get("source_sha256") != source_by_name[name]["sha256"]
                or result_data.get("source_size_bytes") != int(source_by_name[name]["size_bytes"])
            ):
                raise A4Error(f"saved geometry checkpoint identity mismatch: {name}")
        else:
            logs_dir = RUN_ROOT / "logs/geometry-verification"
            logs_dir.mkdir(exist_ok=True)
            previous_logs = list(logs_dir.glob(f"{ordinal:03d}-{name}.attempt-*.stdout.log"))
            attempt_id = len(previous_logs) + 1
            log_stem = f"{ordinal:03d}-{name}.attempt-{attempt_id:03d}"
            stdout = logs_dir / f"{log_stem}.stdout.log"
            stderr = logs_dir / f"{log_stem}.stderr.log"
            resource = logs_dir / f"{log_stem}.resource.log"
            command = [
                ".venv/bin/python", "-B",
                str((TOOL_DIR / "a4_independent_geometry.py").relative_to(ROOT)),
                "--data-dir", "data/instances",
                "--census-run", str(census_dir.relative_to(ROOT)),
                "--basename", name,
            ]
            result = run_measured(
                command,
                cwd=ROOT,
                stdout_path=stdout,
                stderr_path=stderr,
                resource_path=resource,
                memory_ceiling=int(manifest["resource_policy"]["per_child_ceiling_bytes"]),
            )
            result_text = stdout.read_text(encoding="utf-8", errors="replace").strip()
            verification: dict[str, Any] | None = None
            if result_text:
                try:
                    candidate = json.loads(result_text)
                    if candidate.get("basename") == name:
                        verification = candidate
                except json.JSONDecodeError:
                    pass
            if verification is not None:
                if (
                    verification["raw_sha256"] != source_by_name[name]["sha256"]
                    or verification["raw_size_bytes"] != int(source_by_name[name]["size_bytes"])
                ):
                    raise A4Error(f"geometry verifier source identity mismatch: {name}")
                rows_for_instance = [
                    {
                        "instance": name,
                        "roster_index": plan_row["roster_index"],
                        "raw_sha256": verification["raw_sha256"],
                        "raw_size_bytes": verification["raw_size_bytes"],
                        "geometric_field": field["field"],
                        "independent_value": field["independent_value"],
                        "census_record_value": field["record_value"],
                        "comparison_result": field["comparison"],
                        "comparison_method": field["comparison_method"],
                        "verifier_exit_status": result["exit_code"],
                        "peak_rss_bytes": result["peak_rss_bytes"] or "",
                        "explanatory_note": "",
                    }
                    for field in verification["fields"]
                ]
                if verification.get("status") == "PASS" and result["exit_code"] == 0:
                    geometry_status = "PASS"
                elif any(row["comparison_result"] == "MISMATCH" for row in rows_for_instance):
                    geometry_status = "MISMATCH"
                else:
                    geometry_status = "VERIFIER_FAILED"
            else:
                geometry_status = (
                    "NOT_RUN_RESOURCE_LIMIT"
                    if result["stop_reason"] == "RSS_LIMIT"
                    else "VERIFIER_FAILED"
                )
                rows_for_instance = []
                note = (
                    "sampled process-tree RSS exceeded ceiling"
                    if result["stop_reason"] == "RSS_LIMIT"
                    else result.get("monitor_error")
                    or stderr.read_text(encoding="utf-8", errors="replace")[-500:]
                )
                for field in ("instance_uid", "robots", *GEOMETRY_FIELDS):
                    record_value = (
                        record["geometry"].get(field, "")
                        if field not in ("instance_uid", "robots")
                        else record.get(field, "")
                    )
                    rows_for_instance.append(
                        {
                            "instance": name,
                            "roster_index": plan_row["roster_index"],
                            "raw_sha256": source_by_name[name]["sha256"],
                            "raw_size_bytes": source_by_name[name]["size_bytes"],
                            "geometric_field": field,
                            "independent_value": geometry_status,
                            "census_record_value": json.dumps(record_value, sort_keys=True),
                            "comparison_result": geometry_status,
                            "comparison_method": "A3 independent raw parser/rasterizer verifier subprocess",
                            "verifier_exit_status": result["exit_code"],
                            "peak_rss_bytes": (
                                result["peak_rss_bytes"]
                                or result["max_sampled_process_tree_rss_bytes"]
                                or ""
                            ),
                            "explanatory_note": note,
                        }
                    )
            result_path = result_dir / f"attempt-{attempt_id:03d}.json"
            result_data = {
                "instance": name,
                "source_sha256": source_by_name[name]["sha256"],
                "source_size_bytes": int(source_by_name[name]["size_bytes"]),
                "status": geometry_status,
                "rows": rows_for_instance,
                "process": result,
                "logs": {
                    "stdout": stdout.relative_to(RUN_ROOT).as_posix(),
                    "stderr": stderr.relative_to(RUN_ROOT).as_posix(),
                    "resource": resource.relative_to(RUN_ROOT).as_posix(),
                },
            }
            write_exclusive(
                result_path,
                json.dumps(result_data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            )
            manifest.setdefault("geometry_audit_checkpoint", {})[name] = {
                "status": geometry_status,
                "result_path": result_path.relative_to(RUN_ROOT).as_posix(),
            }
            checkpoint(manifest)
        geometry_rows.extend(result_data["rows"])

        geometry = record["geometry"]
        k = record["robots"]
        counts = count_model_sizes(
            k, geometry["M"], geometry["P"], geometry["Nx"], geometry["Ny"]
        )
        dimensions = counts.dimensions
        dimension_values = {
            "k": (k, record["robots"]),
            "M": (dimensions.target_cells, geometry["M"]),
            "P": (dimensions.cutter_cells, geometry["P"]),
            "Nx": (dimensions.grid_width, geometry["Nx"]),
            "Ny": (dimensions.grid_height, geometry["Ny"]),
            "N": (dimensions.vertices, geometry["N"]),
            "A_formula": (dimensions.directed_arcs, geometry["A_formula"]),
            "D": (dimensions.diameter_bound, geometry["D"]),
            "U": (dimensions.makespan_upper_bound, geometry["U"]),
            "B": (dimensions.multiplicity_bits, geometry["B"]),
            "I_per_robot": (
                dimensions.coverage_incidences_per_robot, geometry["I_per_robot"]
            ),
            "I_coverage_total": (
                dimensions.coverage_incidences_total, geometry["I_coverage_total"]
            ),
        }
        for category, (fresh, serialized) in dimension_values.items():
            model_rows.append(
                _model_row(
                    name, source_by_name[name]["sha256"], "dimensions",
                    f"parameter.{category}", "", "", serialized, fresh,
                    "A1_FRESH_RECALCULATION",
                )
            )
        model_rows.append(
            _model_row(
                name, source_by_name[name]["sha256"], "dimensions",
                "binary_upper_bound_required", "", "",
                record["model"]["binary_upper_bound_required"],
                counts.binary_upper_bound_required,
                "A1_FRESH_RECALCULATION",
            )
        )
        for representation_name in ("general_integer", "binary_encoded"):
            result_repr = getattr(counts, representation_name)
            serialized_repr = record["model"][representation_name]
            for category in ("binary", "general_integer", "continuous", "total"):
                model_rows.append(
                    _model_row(
                        name, source_by_name[name]["sha256"], representation_name,
                        f"variables.{category}", category, "",
                        serialized_repr["variables"][category],
                        getattr(result_repr.variables, category),
                        "A1_FRESH_RECALCULATION",
                    )
                )
            for family_name in record["model"][representation_name]["constraints_by_family"]:
                fresh_family = getattr(result_repr.constraints, family_name)
                for category in ("rows", "nonzeros"):
                    model_rows.append(
                        _model_row(
                            name, source_by_name[name]["sha256"], representation_name,
                            f"{family_name}.{category}", "", family_name,
                            serialized_repr["constraints_by_family"][family_name][category],
                            getattr(fresh_family, category),
                            "A1_FRESH_RECALCULATION",
                        )
                    )
            for category, fresh in (
                ("total_rows", result_repr.constraints.total_rows),
                ("total_nonzeros", result_repr.constraints.total_nonzeros),
            ):
                model_rows.append(
                    _model_row(
                        name, source_by_name[name]["sha256"], representation_name,
                        category, "", "", serialized_repr[category], fresh,
                        "A1_FRESH_RECALCULATION",
                    )
                )
    geometry_path = RUN_ROOT / "A4-GEOMETRY-VERIFICATION.tsv"
    write_new_atomic(
        geometry_path,
        _tsv_content(
            (
                "instance", "roster_index", "raw_sha256", "raw_size_bytes",
                "geometric_field", "independent_value", "census_record_value",
                "comparison_result", "comparison_method", "verifier_exit_status",
                "peak_rss_bytes", "explanatory_note",
            ),
            geometry_rows,
        ),
    )
    model_path = RUN_ROOT / "A4-MODEL-COUNTS.tsv"
    write_new_atomic(
        model_path,
        _tsv_content(
            (
                "instance", "source_sha256", "model_representation", "count_category",
                "variable_type", "constraint_family", "serialized_record_count",
                "fresh_a1_count", "comparison_result", "validation_method",
            ),
            model_rows,
        ),
    )
    geometry_comparisons = len(geometry_rows)
    geometry_matches = sum(row["comparison_result"] == "EXACT_MATCH" for row in geometry_rows)
    geometry_mismatches = sum(row["comparison_result"] == "MISMATCH" for row in geometry_rows)
    geometry_not_run = sum(
        row["comparison_result"] in {"NOT_RUN_RESOURCE_LIMIT", "VERIFIER_FAILED"}
        for row in geometry_rows
    )
    model_mismatches = sum(row["comparison_result"] != "EXACT_MATCH" for row in model_rows)
    if geometry_comparisons != 250 * 20 or len(model_rows) != 250 * 77:
        raise A4Error(
            "geometry/model evidence row counts differ from the expected full-roster shape"
        )
    manifest["geometry_audit"] = {
        "instances": len(accepted_records),
        "field_comparisons": geometry_comparisons,
        "exact_matches": geometry_matches,
        "mismatches": geometry_mismatches,
        "fields_not_run_or_failed": geometry_not_run,
        "resource_limited_instances": sorted({
            row["instance"]
            for row in geometry_rows
            if row["comparison_result"] == "NOT_RUN_RESOURCE_LIMIT"
        }),
        "status": (
            "PASS"
            if geometry_mismatches == 0 and geometry_not_run == 0
            else "PASS_WITH_LIMITATIONS"
            if geometry_mismatches == 0
            and not any(
                row["comparison_result"] == "VERIFIER_FAILED"
                for row in geometry_rows
            )
            else "FAIL"
        ),
    }
    manifest["model_validation"] = {
        "records": len(accepted_records),
        "comparison_rows": len(model_rows),
        "mismatches": model_mismatches,
        "fresh_a1_validation": "PASS" if model_mismatches == 0 else "FAIL",
        "a3_independent_structural_oracle_instances": 4,
        "other_instances_method": "fresh canonical A1 recalculation/reconciliation",
    }
    checkpoint(manifest)
    return geometry_comparisons, geometry_matches, model_mismatches


def _tsv_content(fields: tuple[str, ...], rows: list[dict[str, Any]]) -> str:
    from io import StringIO

    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def _model_row(
    name: str,
    sha: str,
    representation: str,
    category: str,
    variable_type: str,
    family: str,
    serialized: Any,
    fresh: Any,
    method: str,
) -> dict[str, Any]:
    result = "EXACT_MATCH" if serialized == fresh else "MISMATCH"
    if name in A3_PILOT:
        method += "; A3_FOUR_INSTANCE_STRUCTURAL_ORACLE_EVIDENCE"
    return {
        "instance": name,
        "source_sha256": sha,
        "model_representation": representation,
        "count_category": category,
        "variable_type": variable_type,
        "constraint_family": family,
        "serialized_record_count": serialized,
        "fresh_a1_count": fresh,
        "comparison_result": result,
        "validation_method": method,
    }


def _pre_census_tests() -> list[tuple[str, list[str]]]:
    return [
        (
            "A1-model-counts",
            [
                ".venv/bin/python", "-B",
                "tests/test_instance_census_model_counts.py",
            ],
        ),
        (
            "A2-geometry-records-pipeline",
            [
                ".venv/bin/python", "-B", "-m", "unittest",
                "tests.test_instance_census_geometry",
                "tests.test_instance_census_records",
                "tests.test_instance_census_pipeline",
            ],
        ),
        (
            "A3-pilot-audit",
            [
                ".venv/bin/python", "-B", "-m", "unittest",
                "tests.test_instance_census_a3_pilot_audit",
            ],
        ),
        (
            "A4-synthetic-utilities",
            [
                ".venv/bin/python", "-B",
                str((RUN_ROOT / "A4-TESTS/test_a4_orchestrator.py").relative_to(ROOT)),
            ],
        ),
    ]


def _freeze_roster_and_plan(manifest: dict[str, Any]) -> None:
    if manifest["roster"]["status"] == "FROZEN":
        _read_roster()
        plan = _read_plan()
        if (
            sha256_file(ROSTER_TSV) != manifest["roster"]["roster_tsv_sha256"]
            or sha256_file(NAMES_FILE) != manifest["roster"]["names_file_sha256"]
            or sha256_file(BATCH_PLAN) != manifest["batch_plan"]["sha256"]
        ):
            raise A4Error("frozen roster or plan changed from its checkpoint")
        if len(plan) != 250:
            raise A4Error("frozen batch plan is not a 250-row partition")
        return
    roster, names_hash = build_roster()
    plan = plan_batches(roster)
    if len({row["batch_id"] for row in plan}) != len(set(row["batch_id"] for row in plan)):
        raise A4Error("batch identifiers are not unique")
    if sum(name in HISTORICALLY_UNRESOLVED for name in (row["basename"] for row in plan)) != 18:
        raise A4Error("batch plan does not include all 18 unresolved instances")
    if any(
        len([row for row in plan if row["batch_id"] == batch_id]) != 1
        for batch_id in {
            row["batch_id"] for row in plan
            if row["batch_type"] == "HISTORICALLY_UNRESOLVED_SINGLETON"
        }
    ):
        raise A4Error("an unresolved instance is not in a singleton batch")
    rows_by_batch: dict[str, list[dict[str, Any]]] = {}
    for row in plan:
        rows_by_batch.setdefault(row["batch_id"], []).append(row)
    manifest["roster"] = {
        "status": "FROZEN",
        "count": len(roster),
        "ordering": "ascending lexicographic exact basename",
        "roster_tsv_sha256": sha256_file(ROSTER_TSV),
        "names_file": NAMES_FILE.relative_to(RUN_ROOT).as_posix(),
        "names_file_sha256": names_hash,
        "official_names_sha256_file": "A4-ROSTER-SHA256.txt",
        "historical_hash_matched_count": sum(
            row["historical_status"] == "HASH_MATCHED_HISTORICAL_GEOMETRY"
            for row in roster
        ),
        "historically_unresolved_count": sum(
            row["historical_status"] == "PREVIOUSLY_UNRESOLVED" for row in roster
        ),
    }
    manifest["batch_plan"] = {
        "status": "FROZEN",
        "count": len(rows_by_batch),
        "instance_count": len(plan),
        "sha256": sha256_file(BATCH_PLAN),
        "ordinary_batch_max": 10,
        "selection_order": "canonical roster order, preserved within each batch",
        "batch_type_counts": {
            kind: sum(
                rows[0]["batch_type"] == kind for rows in rows_by_batch.values()
            )
            for kind in (
                "STANDARD", "LARGE_SINGLETON",
                "HISTORICALLY_UNRESOLVED_SINGLETON",
            )
        },
    }
    manifest["batches"] = {
        batch_id: {
            "status": "PENDING",
            "accepted_attempt": None,
            "attempts": [],
            "record_count_expected": len(rows),
        }
        for batch_id, rows in rows_by_batch.items()
    }
    manifest["census_status"] = "READY"
    checkpoint(manifest, "PLAN_FROZEN")


def prepare() -> dict[str, Any]:
    manifest = initialize_manifest()
    if manifest.get("status") in {"COMPLETE", "PARTIAL", "FAIL"}:
        return manifest
    manifest = verify_approved_preflight(manifest)
    checkpoint(manifest, "PREFLIGHT")
    if manifest.get("pre_census_tests", {}).get("status") != "PASS":
        results = run_test_commands("PRE_CENSUS", _pre_census_tests())
        expected = {
            "A1-model-counts": 10,
            "A2-geometry-records-pipeline": 32,
            "A3-pilot-audit": 8,
            "A4-synthetic-utilities": None,
        }
        for result in results:
            if result["status"] != "PASS":
                raise A4Error(f"pre-census test failed: {result['test_id']}")
            expected_count = expected[result["test_id"]]
            if expected_count is not None and result["tests_run"] != expected_count:
                raise A4Error(
                    f"{result['test_id']} ran {result['tests_run']} tests, "
                    f"expected {expected_count}"
                )
        manifest["pre_census_tests"] = {
            "status": "PASS",
            "test_matrix": TEST_MATRIX.relative_to(RUN_ROOT).as_posix(),
            "test_count": sum(result["tests_run"] for result in results),
        }
        checkpoint(manifest, "PRE_CENSUS_TESTS_PASS")
    if manifest.get("roster", {}).get("status") != "FROZEN":
        _freeze_roster_and_plan(manifest)
    _read_roster()
    _read_plan()
    return manifest


def _attempt_numbers(batch_id: str) -> list[int]:
    parent = RUN_ROOT / "batches" / batch_id
    if not parent.exists():
        return []
    numbers: list[int] = []
    for child in parent.iterdir():
        match = re.fullmatch(r"attempt-(\d{3})", child.name)
        if match and child.is_dir():
            numbers.append(int(match.group(1)))
    return sorted(numbers)


def _batch_rows(plan: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in plan:
        grouped.setdefault(row["batch_id"], []).append(row)
    for rows in grouped.values():
        rows.sort(key=lambda row: int(row["ordinal_within_batch"]))
    return grouped


def _fresh_reconcile_completed_batch(
    batch_id: str,
    batch_rows: list[dict[str, str]],
    attempt_number: int,
    source_by_name: dict[str, dict[str, str]],
    resume_number: int,
) -> dict[str, Any]:
    attempt, census_dir, _ = _attempt_paths(batch_id, attempt_number)
    logs = RUN_ROOT / "logs/reconciliation" / "resume"
    logs.mkdir(parents=True, exist_ok=True)
    prefix = f"{batch_id}-attempt-{attempt_number:03d}-resume-{resume_number:03d}"
    result = _validate_completed_attempt(
        batch_id, attempt_number, batch_rows, source_by_name,
        run_reconciliation=False,
    )
    stdout = logs / f"{prefix}.stdout.log"
    stderr = logs / f"{prefix}.stderr.log"
    resource = logs / f"{prefix}.resource.log"
    measured = run_measured(
        [
            ".venv/bin/python", "-B", "-m", "tools.instance_census.reconcile",
            str(census_dir), "--data-dir", str(DATA_DIR),
        ],
        cwd=ROOT,
        stdout_path=stdout,
        stderr_path=stderr,
        resource_path=resource,
        memory_ceiling=8 * 1024**3,
    )
    stdout_text = stdout.read_text(encoding="utf-8", errors="replace")
    expected_count = len(batch_rows)
    if (
        measured["exit_code"] != 0
        or measured["resource_stopped"]
        or f"validated {expected_count} records" not in stdout_text
    ):
        raise A4Error(f"fresh resume reconciliation failed: {batch_id}")
    result["fresh_reconciliation"] = {
        "exit_code": measured["exit_code"],
        "stdout": stdout_text.strip(),
        "elapsed_seconds": measured["elapsed_seconds"],
        "peak_rss_bytes": measured["peak_rss_bytes"],
    }
    return result


def run_batches(*, retry_incomplete: bool = False, retry_reason: str | None = None) -> dict[str, Any]:
    manifest = prepare()
    if manifest.get("census_status") == "COMPLETE":
        return manifest
    if retry_incomplete and (not retry_reason or not retry_reason.strip()):
        raise A4Error("explicit retry requires a nonempty --retry-reason")
    if not retry_incomplete and retry_reason:
        raise A4Error("--retry-reason is valid only with --retry-incomplete")
    roster = _read_roster()
    plan = _read_plan()
    source_by_name = _source_map(roster)
    grouped = _batch_rows(plan)
    manifest["repository"]["current_head_before_batches"] = _git_output("rev-parse", "HEAD")
    if manifest["repository"]["current_head_before_batches"] != EXPECTED_HEAD:
        raise A4Error("HEAD moved after approved preflight")

    resume_number = int(manifest.get("resume_count", 0)) + 1
    manifest["resume_count"] = resume_number
    for batch_id in grouped:
        state = manifest["batches"][batch_id]
        recorded_attempts = {
            entry["attempt"] for entry in state.get("attempts", [])
        }
        for number in _attempt_numbers(batch_id):
            if number in recorded_attempts:
                continue
            attempt_manifest_path = (
                _attempt_paths(batch_id, number)[0] / "attempt-manifest.json"
            )
            if not attempt_manifest_path.is_file():
                continue
            prior = json.loads(attempt_manifest_path.read_text(encoding="utf-8"))
            state.setdefault("attempts", []).append(
                {
                    "attempt": number,
                    "status": prior.get("status", "UNKNOWN"),
                    "attempt_manifest": attempt_manifest_path.relative_to(RUN_ROOT).as_posix(),
                    "failure": prior.get("failure"),
                }
            )
        state.get("attempts", []).sort(key=lambda entry: entry["attempt"])
    checkpoint(manifest)
    for batch_id, batch_rows in grouped.items():
        state = manifest["batches"][batch_id]
        if state.get("status") == "BATCH_COMPLETE":
            accepted = int(state["accepted_attempt"])
            validated = _fresh_reconcile_completed_batch(
                batch_id, batch_rows, accepted, source_by_name, resume_number
            )
            state["last_revalidated_at"] = utc_now()
            state["records_sha256"] = validated["records_sha256"]
            state["fresh_reconciliation"] = validated["fresh_reconciliation"]
            checkpoint(manifest)
            continue

        attempts = _attempt_numbers(batch_id)
        completed_orphan = None
        for attempt_number in attempts:
            attempt_manifest_path = _attempt_paths(batch_id, attempt_number)[0] / "attempt-manifest.json"
            if not attempt_manifest_path.is_file():
                continue
            try:
                prior = json.loads(attempt_manifest_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as error:
                raise A4Error(f"attempt checkpoint is corrupt: {attempt_manifest_path}") from error
            if prior.get("status") == "BATCH_COMPLETE":
                completed_orphan = attempt_number
        if completed_orphan is not None:
            accepted = _fresh_reconcile_completed_batch(
                batch_id, batch_rows, completed_orphan, source_by_name, resume_number
            )
            state.update(
                {
                    "status": "BATCH_COMPLETE",
                    "accepted_attempt": completed_orphan,
                    "record_count": accepted["record_count"],
                    "records_sha256": accepted["records_sha256"],
                    "census_run_id": accepted["run_id"],
                    "accepted_attempt_path": accepted["attempt_path"],
                    "fresh_reconciliation": accepted["fresh_reconciliation"],
                    "attempts": [
                        {
                            "attempt": number,
                            "status": json.loads(
                                _attempt_paths(batch_id, number)[0]
                                .joinpath("attempt-manifest.json")
                                .read_text(encoding="utf-8")
                            ).get("status"),
                        }
                        for number in attempts
                    ],
                }
            )
            checkpoint(manifest)
            continue
        if attempts and not retry_incomplete:
            state["status"] = "RETRY_REQUIRED"
            state["available_attempts"] = attempts
            manifest["outstanding_failures"].append(
                {
                    "batch_id": batch_id,
                    "status": "RETRY_REQUIRED",
                    "message": "an incomplete/failed attempt exists; no automatic retry performed",
                }
            )
            checkpoint(manifest, "PARTIAL")
            continue
        if attempts and retry_incomplete:
            for number in attempts:
                attempt_manifest_path = _attempt_paths(batch_id, number)[0] / "attempt-manifest.json"
                if attempt_manifest_path.exists():
                    prior = json.loads(attempt_manifest_path.read_text(encoding="utf-8"))
                    if prior.get("status") == "RUNNING":
                        prior["status"] = "INTERRUPTED"
                        prior["interrupted_at"] = utc_now()
                        _write_attempt_manifest(attempt_manifest_path, prior)
            attempt_number = max(attempts) + 1
            state.setdefault("retry_history", []).append(
                {"attempt": attempt_number, "reason": retry_reason, "requested_at": utc_now()}
            )
        else:
            attempt_number = 1

        manifest["current_batch"] = batch_id
        state["status"] = "RUNNING"
        state["current_attempt"] = attempt_number
        checkpoint(manifest, "CENSUS_RUNNING")
        result = _process_batch(
            batch_id,
            batch_rows,
            attempt_number,
            source_by_name,
            manifest,
            retry_reason=retry_reason if retry_incomplete else None,
        )
        attempt_manifest_path = _attempt_paths(batch_id, attempt_number)[0] / "attempt-manifest.json"
        state.setdefault("attempts", []).append(
            {
                "attempt": attempt_number,
                "status": result["status"],
                "attempt_manifest": attempt_manifest_path.relative_to(RUN_ROOT).as_posix(),
                "failure": result.get("failure"),
            }
        )
        if result["status"] == "BATCH_COMPLETE":
            state.update(
                {
                    "status": "BATCH_COMPLETE",
                    "accepted_attempt": attempt_number,
                    "record_count": result["record_count"],
                    "records_sha256": result["records_sha256"],
                    "census_run_id": result["census_run_id"],
                    "accepted_attempt_path": _attempt_paths(batch_id, attempt_number)[0]
                    .relative_to(RUN_ROOT).as_posix(),
                }
            )
        else:
            state["status"] = result["status"]
            state["failure"] = result.get("failure")
            manifest["outstanding_failures"].append(
                {
                    "batch_id": batch_id,
                    "attempt": attempt_number,
                    "status": result["status"],
                    "failure": result.get("failure"),
                }
            )
        manifest["current_batch"] = None
        checkpoint(manifest)

    complete = all(
        state.get("status") == "BATCH_COMPLETE"
        for state in manifest["batches"].values()
    )
    if not complete:
        manifest["census_status"] = "PARTIAL"
        checkpoint(manifest, "PARTIAL")
        return manifest

    manifest["census_status"] = "COMPLETE"
    checkpoint(manifest, "BATCHES_COMPLETE")
    return manifest


def _accepted_batch_records(
    grouped: dict[str, list[dict[str, str]]], manifest: dict[str, Any]
) -> list[list[dict[str, Any]]]:
    from tools.instance_census.records import loads_jsonl

    records: list[list[dict[str, Any]]] = []
    for batch_id, rows in grouped.items():
        state = manifest["batches"][batch_id]
        if state.get("status") != "BATCH_COMPLETE":
            raise A4Error(f"aggregate blocked by incomplete batch: {batch_id}")
        attempt_number = int(state["accepted_attempt"])
        _, census_dir, _ = _attempt_paths(batch_id, attempt_number)
        attempt_result = _validate_completed_attempt(
            batch_id, attempt_number, rows, _source_map(_read_roster()),
            run_reconciliation=False,
        )
        records.append(attempt_result["records"])
    return records


def _run_cli(command: list[str], prefix: str, *, memory_ceiling: int) -> dict[str, Any]:
    logs = RUN_ROOT / "logs" / prefix
    if logs.exists():
        attempt = 2
        while (RUN_ROOT / "logs" / f"{prefix}-attempt-{attempt:03d}").exists():
            attempt += 1
        logs = RUN_ROOT / "logs" / f"{prefix}-attempt-{attempt:03d}"
    logs.mkdir(parents=True, exist_ok=True)
    result = run_measured(
        command,
        cwd=ROOT,
        stdout_path=logs / "stdout.log",
        stderr_path=logs / "stderr.log",
        resource_path=logs / "resource.log",
        memory_ceiling=memory_ceiling,
    )
    result["log_directory"] = logs.relative_to(RUN_ROOT).as_posix()
    return result


def _generate_aggregate_and_report(manifest: dict[str, Any]) -> None:
    roster = _read_roster()
    plan = _read_plan()
    grouped = _batch_rows(plan)
    source_by_name = _source_map(roster)
    names = [row["basename"] for row in roster]
    for row in roster:
        _verify_source(row)
    source_manifest = [
        {
            "file": row["basename"],
            "relative_path": row["relative_path"],
            "sha256": row["sha256"],
            "size_bytes": int(row["size_bytes"]),
        }
        for row in roster
    ]
    aggregate_dir = RUN_ROOT / "aggregate"
    if not aggregate_dir.exists():
        aggregate_manifest = write_aggregate(
            aggregate_dir=aggregate_dir,
            roster_names=names,
            sources=source_manifest,
            batch_records=_accepted_batch_records(grouped, manifest),
            repository_head=EXPECTED_HEAD,
        )
    else:
        aggregate_manifest = json.loads(
            (aggregate_dir / "run_manifest.json").read_text(encoding="utf-8")
        )
        if (
            aggregate_manifest.get("status") != "COMPLETE"
            or aggregate_manifest.get("selected_files") != names
            or aggregate_manifest.get("record_count") != 250
            or aggregate_manifest.get("sources") != source_manifest
            or sha256_file(aggregate_dir / "records.jsonl")
            != aggregate_manifest.get("artifacts", {}).get("records.jsonl")
        ):
            raise A4Error("existing aggregate is incomplete or differs from accepted inputs")
    manifest["aggregate"].update(
        {
            "status": "CREATED",
            "run_id": aggregate_manifest["run_id"],
            "record_count": aggregate_manifest["record_count"],
            "records_sha256": aggregate_manifest["artifacts"]["records.jsonl"],
            "manifest_sha256": sha256_file(aggregate_dir / "run_manifest.json"),
            "source_hashes_swept": len(source_by_name),
        }
    )
    checkpoint(manifest, "AGGREGATE_CREATED")
    reconcile = _run_cli(
        [
            ".venv/bin/python", "-B", "-m", "tools.instance_census.reconcile",
            str(aggregate_dir), "--data-dir", str(DATA_DIR),
        ],
        "reconciliation/final-aggregate",
        memory_ceiling=int(manifest["resource_policy"]["per_child_ceiling_bytes"]),
    )
    reconcile_stdout = (
        RUN_ROOT / reconcile["log_directory"] / "stdout.log"
    ).read_text(encoding="utf-8", errors="replace")
    if (
        reconcile["exit_code"] != 0
        or reconcile["resource_stopped"]
        or "validated 250 records" not in reconcile_stdout
    ):
        manifest["aggregate"]["status"] = "RECONCILIATION_FAILED"
        manifest["outstanding_failures"].append(
            {"stage": "aggregate-reconciliation", "result": reconcile}
        )
        checkpoint(manifest, "FAIL")
        raise A4Error("final aggregate failed canonical reconciliation")
    manifest["aggregate"]["status"] = "RECONCILED"
    manifest["aggregate"]["reconciliation"] = {
        "exit_code": reconcile["exit_code"],
        "stdout": reconcile_stdout.strip(),
        "elapsed_seconds": reconcile["elapsed_seconds"],
        "peak_rss_bytes": reconcile["peak_rss_bytes"],
    }
    checkpoint(manifest, "AGGREGATE_RECONCILED")

    report_path = aggregate_dir / "validated-report.md"
    if not report_path.exists():
        report_result = _run_cli(
            [
                ".venv/bin/python", "-B", "-m", "tools.instance_census.build_report",
                str(aggregate_dir), "--data-dir", str(DATA_DIR),
                "--output", str(report_path),
            ],
            "report-generation/canonical",
            memory_ceiling=int(manifest["resource_policy"]["per_child_ceiling_bytes"]),
        )
        if report_result["exit_code"] != 0 or report_result["resource_stopped"]:
            raise A4Error("maintained deterministic report builder failed")
    report_text = report_path.read_text(encoding="utf-8")
    if "**250**" not in report_text or "General-integer ranking" not in report_text:
        raise A4Error("canonical report does not represent the complete aggregate")
    from tools.instance_census.build_report import render_report
    from tools.instance_census.reconcile import reconcile_run

    canonical_run = reconcile_run(aggregate_dir, DATA_DIR)
    if report_text != render_report(canonical_run):
        raise A4Error("canonical report differs from deterministic rendering of reconciled aggregate")
    manifest["final_report"] = {
        "status": "GENERATED",
        "path": report_path.relative_to(RUN_ROOT).as_posix(),
        "sha256": sha256_file(report_path),
    }

    unresolved = len(HISTORICALLY_UNRESOLVED)
    geometry = manifest.get("geometry_audit", {})
    model = manifest.get("model_validation", {})
    report_content = "\n".join(
        [
            "# A4 controlled full-census report",
            "",
            f"- Run ID: `{manifest['run_id']}`",
            f"- Repository baseline: `{EXPECTED_HEAD}` on `main`",
            "- Official sources: **250 / 250**, exact canonical basename order.",
            f"- Historical partition: **232** hash-matched records and **{unresolved}** previously unresolved inputs.",
            f"- Accepted census batches: **{len(grouped)} / {len(grouped)}**; all batch reconciliations passed.",
            f"- Independent geometry status: **{geometry.get('status', 'UNKNOWN')}**.",
            f"- Independent geometry comparisons: **{geometry.get('exact_matches', 0)} / {geometry.get('field_comparisons', 0)} exact**, "
            f"{geometry.get('mismatches', 0)} mismatches, {geometry.get('fields_not_run_or_failed', 0)} not run/failed.",
            f"- Fresh A1 model-count comparisons: **{model.get('comparison_rows', 0)}**, "
            f"{model.get('mismatches', 0)} mismatches.",
            "- Geometry package discrepancy preserved: distribution metadata `cgshop2027-pyutils==0.2.0`; "
            "imported module `__version__ == 0.1.0`.",
            "- No solver execution or optimization benchmark was performed.",
            "",
            "The maintained schema-v2 deterministic rankings follow. They are derived only from the "
            "complete aggregate after canonical reconciliation.",
            "",
            report_text.rstrip(),
            "",
        ]
    )
    a4_report_path = RUN_ROOT / "A4-VALIDATED-REPORT.md"
    if not a4_report_path.exists():
        write_new_atomic(a4_report_path, report_content)
    elif a4_report_path.read_text(encoding="utf-8") != report_content:
        raise A4Error("existing A4 report differs from deterministic expected content")
    manifest["final_report"]["a4_report_path"] = "A4-VALIDATED-REPORT.md"
    manifest["final_report"]["a4_report_sha256"] = sha256_file(
        a4_report_path
    )
    checkpoint(manifest, "REPORT_GENERATED")


def _run_post_census_tests(manifest: dict[str, Any]) -> None:
    prior = manifest.get("post_census_tests", {})
    if prior.get("status") == "PASS":
        return
    results = run_test_commands("POST_CENSUS", _pre_census_tests())
    expected = {
        "A1-model-counts": 10,
        "A2-geometry-records-pipeline": 32,
        "A3-pilot-audit": 8,
    }
    for result in results:
        if result["status"] != "PASS":
            raise A4Error(f"post-census test failed: {result['test_id']}")
        expected_count = expected.get(result["test_id"])
        if expected_count is not None and result["tests_run"] != expected_count:
            raise A4Error(f"unexpected test count for {result['test_id']}")
    manifest["post_census_tests"] = {
        "status": "PASS",
        "test_count": sum(result["tests_run"] for result in results),
        "test_matrix": TEST_MATRIX.relative_to(RUN_ROOT).as_posix(),
    }
    checkpoint(manifest)


def _final_integrity(manifest: dict[str, Any]) -> dict[str, Any]:
    baseline_rows = read_tsv(PRE_RUN_PROTECTION)
    baseline_hash = sha256_file(PRE_RUN_PROTECTION)
    if baseline_hash != manifest["pre_run_protection"]["sha256"]:
        raise A4Error("frozen pre-run protection snapshot changed")
    mismatches: list[str] = []
    for row in baseline_rows:
        path = _safe_repo_file(row["relative_path"])
        if (
            path.stat().st_size != int(row["size_bytes"])
            or sha256_file(path) != row["sha256"]
        ):
            mismatches.append(row["relative_path"])
    if mismatches:
        raise A4Error(f"pre-existing protected files changed: {mismatches[:20]}")

    state = git_state()
    if (
        state["branch"] != EXPECTED_BRANCH
        or state["head"] != EXPECTED_HEAD
        or not state["index_clean"]
        or not state["tracked_worktree_clean"]
        or state["unexpected_status_entries"]
    ):
        raise A4Error(f"final Git state failed: {state}")
    run_root_resolved = RUN_ROOT.resolve(strict=True)
    final_path = RUN_ROOT / "A4-FINAL-INTEGRITY-MANIFEST.tsv"
    if final_path.exists():
        existing_rows = read_tsv(final_path)
        if not existing_rows:
            raise A4Error("existing final integrity manifest is empty")
        for row in existing_rows:
            path = _safe_repo_file(row["relative_path"])
            if (
                path.stat().st_size != int(row["size_bytes"])
                or sha256_file(path) != row["sha256"]
            ):
                raise A4Error(f"final integrity artifact changed: {row['relative_path']}")
        manifest["final_integrity"] = {
            "status": "PASS",
            "path": final_path.relative_to(RUN_ROOT).as_posix(),
            "preexisting_files_checked": len(baseline_rows),
            "preexisting_hash_mismatches": 0,
            "new_a4_outputs_hashed": sum(
                row["classification"] == "A4_run_output" for row in existing_rows
            ),
            "manifest_sha256": sha256_file(final_path),
            "self_referential_exclusions": [
                "A4-FINAL-INTEGRITY-MANIFEST.tsv",
                "A4-RUN-MANIFEST.json",
            ],
            "git_state": {
                "branch": state["branch"],
                "head": state["head"],
                "index_clean": state["index_clean"],
                "tracked_worktree_clean": state["tracked_worktree_clean"],
                "unexpected_status_entries": state["unexpected_status_entries"],
            },
        }
        return manifest["final_integrity"]
    integrity_rows: list[dict[str, Any]] = [
        {
            "classification": "preexisting_protected",
            "relative_path": row["relative_path"],
            "size_bytes": row["size_bytes"],
            "sha256": row["sha256"],
            "status": "UNCHANGED",
        }
        for row in baseline_rows
    ]
    excluded = {"A4-FINAL-INTEGRITY-MANIFEST.tsv", "A4-RUN-MANIFEST.json"}
    for path in sorted(run_root_resolved.rglob("*")):
        if path.is_symlink():
            raise A4Error(f"unexpected symlink in A4 run directory: {path}")
        if not path.is_file():
            continue
        relative = path.relative_to(ROOT).as_posix()
        in_run_relative = path.relative_to(run_root_resolved).as_posix()
        if in_run_relative in excluded:
            continue
        if path.name.endswith(".tmp"):
            raise A4Error(f"unfinished temporary artifact remains in A4 run: {path}")
        integrity_rows.append(
            {
                "classification": "A4_run_output",
                "relative_path": relative,
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "status": "CREATED",
            }
        )
    integrity_content = _tsv_content(
        ("classification", "relative_path", "size_bytes", "sha256", "status"),
        integrity_rows,
    )
    write_new_atomic(final_path, integrity_content)
    manifest["final_integrity"] = {
        "status": "PASS",
        "path": final_path.relative_to(RUN_ROOT).as_posix(),
        "preexisting_files_checked": len(baseline_rows),
        "preexisting_hash_mismatches": 0,
        "new_a4_outputs_hashed": sum(
            row["classification"] == "A4_run_output" for row in integrity_rows
        ),
        "manifest_sha256": sha256_file(final_path),
        "self_referential_exclusions": [
            "A4-FINAL-INTEGRITY-MANIFEST.tsv",
            "A4-RUN-MANIFEST.json",
        ],
        "git_state": {
            "branch": state["branch"],
            "head": state["head"],
            "index_clean": state["index_clean"],
            "tracked_worktree_clean": state["tracked_worktree_clean"],
            "unexpected_status_entries": state["unexpected_status_entries"],
        },
    }
    return manifest["final_integrity"]


def _recover_geometry_summary(
    manifest: dict[str, Any], geometry_path: Path, model_path: Path
) -> None:
    geometry_rows = read_tsv(geometry_path)
    model_rows = read_tsv(model_path)
    if len(geometry_rows) != 250 * 20 or len(model_rows) != 250 * 77:
        raise A4Error("existing geometry/model tables have incomplete row counts")
    roster = _read_roster()
    expected_hashes = {row["basename"]: row["sha256"] for row in roster}
    geometry_by_name: dict[str, list[dict[str, str]]] = {}
    model_by_name: dict[str, list[dict[str, str]]] = {}
    for row in geometry_rows:
        geometry_by_name.setdefault(row["instance"], []).append(row)
        if row["raw_sha256"] != expected_hashes.get(row["instance"]):
            raise A4Error(f"geometry table source hash mismatch: {row['instance']}")
    for row in model_rows:
        model_by_name.setdefault(row["instance"], []).append(row)
        if row["source_sha256"] != expected_hashes.get(row["instance"]):
            raise A4Error(f"model table source hash mismatch: {row['instance']}")
    names = [row["basename"] for row in roster]
    if (
        set(geometry_by_name) != set(names)
        or set(model_by_name) != set(names)
        or any(len(geometry_by_name[name]) != 20 for name in names)
        or any(len(model_by_name[name]) != 77 for name in names)
    ):
        raise A4Error("geometry/model tables do not cover every roster item exactly")
    comparisons = [row["comparison_result"] for row in geometry_rows]
    mismatches = comparisons.count("MISMATCH")
    not_run = sum(
        result in {"NOT_RUN_RESOURCE_LIMIT", "VERIFIER_FAILED"}
        for result in comparisons
    )
    model_mismatches = sum(
        row["comparison_result"] != "EXACT_MATCH" for row in model_rows
    )
    manifest["geometry_audit"] = {
        "instances": 250,
        "field_comparisons": len(geometry_rows),
        "exact_matches": comparisons.count("EXACT_MATCH"),
        "mismatches": mismatches,
        "fields_not_run_or_failed": not_run,
        "resource_limited_instances": sorted({
            row["instance"]
            for row in geometry_rows
            if row["comparison_result"] == "NOT_RUN_RESOURCE_LIMIT"
        }),
        "status": (
            "PASS"
            if mismatches == 0 and not_run == 0
            else "PASS_WITH_LIMITATIONS"
            if mismatches == 0 and "VERIFIER_FAILED" not in comparisons
            else "FAIL"
        ),
    }
    manifest["model_validation"] = {
        "records": 250,
        "comparison_rows": len(model_rows),
        "mismatches": model_mismatches,
        "fresh_a1_validation": "PASS" if model_mismatches == 0 else "FAIL",
        "a3_independent_structural_oracle_instances": 4,
        "other_instances_method": "fresh canonical A1 recalculation/reconciliation",
    }
    checkpoint(manifest)


def finalize() -> dict[str, Any]:
    manifest = json.loads(RUN_MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("census_status") != "COMPLETE":
        raise A4Error("cannot finalize: all official batch runs are not complete")
    if not manifest.get("geometry_audit", {}).get("status"):
        raise A4Error("cannot finalize: independent geometry audit has not run")
    if not manifest.get("aggregate", {}).get("status") in {
        "RECONCILED", "RECONCILIATION_FAILED"
    }:
        raise A4Error("cannot finalize: aggregate reconciliation is not complete")
    _run_post_census_tests(manifest)
    geometry_status = manifest["geometry_audit"]["status"]
    model_status = manifest["model_validation"]["fresh_a1_validation"]
    overall = (
        "FAIL"
        if geometry_status == "FAIL" or model_status != "PASS"
        else "PASS_WITH_LIMITATIONS"
        if geometry_status != "PASS"
        else "PASS"
    )
    manifest["validation_status"] = overall
    manifest["census_status"] = "COMPLETE"
    manifest["status"] = overall
    manifest["completed_at"] = utc_now()
    checkpoint(manifest, overall)
    _final_integrity(manifest)
    checkpoint(manifest, overall)
    return manifest


def finalize_existing_run() -> dict[str, Any]:
    manifest = json.loads(RUN_MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("final_integrity", {}).get("status") == "PASS":
        _final_integrity(manifest)
        return manifest
    if (
        manifest.get("census_status") != "COMPLETE"
        or manifest.get("aggregate", {}).get("status") != "RECONCILED"
        or manifest.get("final_report", {}).get("status") != "GENERATED"
    ):
        raise A4Error("cannot finalize an incomplete census/aggregate/report checkpoint")
    manifest = verify_approved_preflight(manifest)
    checkpoint(manifest)
    roster = _read_roster()
    _read_plan()
    for row in roster:
        _verify_source(row)
    geometry_path = RUN_ROOT / "A4-GEOMETRY-VERIFICATION.tsv"
    model_path = RUN_ROOT / "A4-MODEL-COUNTS.tsv"
    _recover_geometry_summary(manifest, geometry_path, model_path)

    aggregate_dir = RUN_ROOT / "aggregate"
    reconcile = _run_cli(
        [
            ".venv/bin/python", "-B", "-m", "tools.instance_census.reconcile",
            str(aggregate_dir), "--data-dir", str(DATA_DIR),
        ],
        "reconciliation/final-resume",
        memory_ceiling=int(manifest["resource_policy"]["per_child_ceiling_bytes"]),
    )
    reconcile_stdout = (
        RUN_ROOT / reconcile["log_directory"] / "stdout.log"
    ).read_text(encoding="utf-8", errors="replace")
    if (
        reconcile["exit_code"] != 0
        or reconcile["resource_stopped"]
        or "validated 250 records" not in reconcile_stdout
    ):
        raise A4Error("final resumed aggregate reconciliation failed")
    from tools.instance_census.build_report import render_report
    from tools.instance_census.reconcile import reconcile_run

    canonical_run = reconcile_run(aggregate_dir, DATA_DIR)
    report_path = aggregate_dir / "validated-report.md"
    if (
        report_path.read_text(encoding="utf-8") != render_report(canonical_run)
        or sha256_file(report_path) != manifest["final_report"]["sha256"]
    ):
        raise A4Error("maintained report is missing, changed, or nondeterministic")
    a4_report_path = RUN_ROOT / "A4-VALIDATED-REPORT.md"
    if sha256_file(a4_report_path) != manifest["final_report"]["a4_report_sha256"]:
        raise A4Error("A4 summary report changed after its checkpoint")
    manifest["aggregate"]["resume_reconciliation"] = {
        "exit_code": reconcile["exit_code"],
        "stdout": reconcile_stdout.strip(),
        "elapsed_seconds": reconcile["elapsed_seconds"],
        "peak_rss_bytes": reconcile["peak_rss_bytes"],
    }
    checkpoint(manifest)
    return finalize()


def execute(*, retry_incomplete: bool = False, retry_reason: str | None = None) -> dict[str, Any]:
    existing = (
        json.loads(RUN_MANIFEST.read_text(encoding="utf-8"))
        if RUN_MANIFEST.exists()
        else {}
    )
    if existing.get("final_integrity", {}).get("status") == "PASS":
        return existing
    if (
        existing.get("census_status") == "COMPLETE"
        and existing.get("aggregate", {}).get("status") == "RECONCILED"
        and existing.get("final_report", {}).get("status") == "GENERATED"
    ):
        return finalize_existing_run()
    manifest = run_batches(
        retry_incomplete=retry_incomplete,
        retry_reason=retry_reason,
    )
    if manifest.get("census_status") != "COMPLETE":
        return manifest
    geometry_path = RUN_ROOT / "A4-GEOMETRY-VERIFICATION.tsv"
    model_path = RUN_ROOT / "A4-MODEL-COUNTS.tsv"
    if not geometry_path.exists() and not model_path.exists():
        plan = _read_plan()
        _build_geometry_and_model_rows(plan, manifest, _source_map(_read_roster()))
        checkpoint(manifest, "GEOMETRY_AND_A1_VALIDATED")
    elif geometry_path.exists() and model_path.exists():
        _recover_geometry_summary(manifest, geometry_path, model_path)
    else:
        raise A4Error("only one of the final geometry/model tables exists")
    if (
        manifest.get("aggregate", {}).get("status") != "RECONCILED"
        or manifest.get("final_report", {}).get("status") != "GENERATED"
    ):
        _generate_aggregate_and_report(manifest)
    return finalize()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)
    subparsers.add_parser("prepare", help="verify preflight, tests, roster, and batch plan")
    run_parser = subparsers.add_parser("run", help="execute/resume the frozen census plan")
    run_parser.add_argument("--retry-incomplete", action="store_true")
    run_parser.add_argument("--retry-reason")
    resume_parser = subparsers.add_parser("resume", help="resume using durable checkpoints")
    resume_parser.add_argument("--retry-incomplete", action="store_true")
    resume_parser.add_argument("--retry-reason")
    subparsers.add_parser("finalize", help="reconcile and finalize completed census outputs")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.action == "prepare":
            manifest = prepare()
        elif args.action in {"run", "resume"}:
            manifest = execute(
                retry_incomplete=args.retry_incomplete,
                retry_reason=args.retry_reason,
            )
        elif args.action == "finalize":
            manifest = finalize_existing_run()
        else:
            raise A4Error(f"unsupported action: {args.action}")
    except (A4Error, OSError, UnicodeError, ValueError, KeyError) as error:
        print(f"A4 orchestration stopped: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    print(
        f"A4 status={manifest.get('status')} "
        f"census={manifest.get('census_status')} "
        f"validation={manifest.get('validation_status')}"
    )
    return 0 if manifest.get("status") in {
        "PLAN_FROZEN", "BATCHES_COMPLETE", "AGGREGATE_CREATED",
        "AGGREGATE_RECONCILED", "REPORT_GENERATED", "PASS",
        "PASS_WITH_LIMITATIONS",
    } else 1


if __name__ == "__main__":
    raise SystemExit(main())
