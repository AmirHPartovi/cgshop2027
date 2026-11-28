#!/usr/bin/env python3
import csv
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "build/exact-ip/phase03/resume"
DATA = ROOT / "data/instances"


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


expected_paths = sorted(DATA.glob("*.instance.json"))
expected = {p.name for p in expected_paths}

tsv = ROOT / "build/exact-ip/phase03/instances.tsv"
rows = []
with tsv.open(newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f, delimiter="\t")
    for row in reader:
        if row.get("binary_nz") and row.get("file"):
            rows.append(row)

completed = {row["file"] for row in rows}
dupes = len(rows) - len(completed)
incomplete = sorted(expected - completed)

with (OUT / "INCOMPLETE.tsv").open("w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f, delimiter="\t")
    writer.writerow(["file", "uid", "source_path", "source_sha256", "source_size"])
    for name in incomplete:
        path = DATA / name
        writer.writerow([name, name.removesuffix(".instance.json"),
                         str(path.relative_to(ROOT)), sha256(path), path.stat().st_size])

result = {
    "status": "INCOMPLETE",
    "expected_count": len(expected),
    "completed_valid_count": len(completed),
    "incomplete_count": len(incomplete),
    "duplicate_row_count": dupes,
    "partition_before_malformed_filter": 234,
    "malformed_removed": [
        "dke3097_19k_1d6.instance.json",
        "pr1002_332k_2d12.instance.json",
    ],
    "set_identity": sorted(expected) == sorted(completed | set(incomplete)),
    "disjoint": not bool(completed & set(incomplete)),
    "incomplete": incomplete,
}
(OUT / "RESUME-RESULTS.json").write_text(
    json.dumps(result, indent=2) + "\n", encoding="utf-8"
)
print(json.dumps(result, indent=2))
