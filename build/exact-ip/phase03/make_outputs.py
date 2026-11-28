#!/usr/bin/env python3
import csv
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, BadZipFile

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "build/exact-ip/phase03"


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_record(path, classification):
    return {
        "path": str(path.relative_to(ROOT)),
        "classification": classification,
        "sha256": sha256(path),
        "size_bytes": path.stat().st_size,
    }


tsv = OUT / "instances.tsv"
with tsv.open(newline="", encoding="utf-8") as f:
    rows = list(csv.DictReader(f, delimiter="\t"))

for row in rows:
    for key, value in list(row.items()):
        if key not in {"file", "uid"}:
            row[key] = int(value) if value not in {None, ""} else None

general_ranked = sorted(rows, key=lambda r: (
    r["general_total"], r["general_rows"], r["general_nz"],
    r["I"], r["N"], r["uid"],
))
binary_ranked = sorted(rows, key=lambda r: (
    r["binary_binary"], r["binary_total"], r["binary_rows"],
    r["binary_nz"], r["I"], r["N"], r["uid"],
))

official_files = sorted((ROOT / "data/instances").glob("*.instance.json"))
test_files = sorted((ROOT / "data/test").glob("*.instance.json"))
fixture_files = sorted((ROOT / "tests/fixtures").rglob("*.instance.json"))
completed_names = {row["file"] for row in rows}
missing = sorted(p.name for p in official_files if p.name not in completed_names)

inventory = []
for p in official_files:
    inventory.append(file_record(p, "official-contest"))
for p in test_files:
    inventory.append(file_record(p, "test-example"))
for p in fixture_files:
    inventory.append(file_record(p, "synthetic-fixture"))

archive_members = []
zip_path = ROOT / "cgshop2027_instances.zip"
archive_status = "readable"
try:
    with ZipFile(zip_path) as z:
        for info in z.infolist():
            member = {
                "name": info.filename,
                "size_bytes": info.file_size,
                "is_directory": info.is_dir(),
            }
            if not info.is_dir() and info.filename.endswith(".instance.json"):
                data = z.read(info)
                member["sha256"] = hashlib.sha256(data).hexdigest()
            archive_members.append(member)
except (BadZipFile, OSError) as exc:
    archive_status = f"error: {exc}"

phase1 = OUT.parent / "phase01/REPORT.md"
phase2 = OUT.parent / "phase02/REPORT.md"
addendum = OUT.parent / "phase02/MATHEMATICAL-STATUS-ADDENDUM.md"

census = {
    "phase": "03",
    "status": "BLOCKED",
    "prerequisite": "PHASE02_MATHEMATICAL_AUDIT_ACCEPTED",
    "scope": "Locally available official data/instances, plus test and fixture inventory",
    "official_instance_count_available": len(official_files),
    "official_instances_completed": len(rows),
    "official_instances_remaining": len(missing),
    "remaining_instances": missing,
    "dataset_inventory": inventory,
    "archive": {
        "path": str(zip_path.relative_to(ROOT)),
        "sha256": sha256(zip_path),
        "size_bytes": zip_path.stat().st_size,
        "status": archive_status,
        "member_count": len(archive_members),
        "instance_member_count": sum(
            1 for m in archive_members
            if not m["is_directory"] and m["name"].endswith(".instance.json")
        ),
        "members": archive_members,
    },
    "phase_reports": {
        "phase01": {
            "path": str(phase1.relative_to(ROOT)),
            "sha256": sha256(phase1),
        },
        "phase02": {
            "path": str(phase2.relative_to(ROOT)),
            "sha256": sha256(phase2),
        },
        "phase02_addendum": {
            "path": str(addendum.relative_to(ROOT)),
            "sha256": sha256(addendum),
        },
    },
    "ranking_criterion": {
        "general_integer": "total_variables, constraint_rows, nonzero_coefficients, coverage_incidence, N, uid",
        "binary_encoded": "binary_variable_count, total_variables, constraint_rows, nonzero_coefficients, coverage_incidence, N, uid",
    },
    "general_ranking": [
        {
            "rank": rank,
            "uid": r["uid"],
            "file": r["file"],
            "total_variables": r["general_total"],
            "constraint_rows": r["general_rows"],
            "nonzero_coefficients": r["general_nz"],
        }
        for rank, r in enumerate(general_ranked, 1)
    ],
    "binary_ranking": [
        {
            "rank": rank,
            "uid": r["uid"],
            "file": r["file"],
            "binary_variables": r["binary_binary"],
            "total_variables": r["binary_total"],
            "constraint_rows": r["binary_rows"],
            "nonzero_coefficients": r["binary_nz"],
        }
        for rank, r in enumerate(binary_ranked, 1)
    ],
    "instances": rows,
}

(OUT / "census.json").write_text(
    json.dumps(census, indent=2, sort_keys=False) + "\n",
    encoding="utf-8",
)
print(json.dumps({
    "official_available": len(official_files),
    "completed": len(rows),
    "remaining": len(missing),
}, indent=2))
