"""A4-only geometry verifier reusing the verified A3 raw-geometry path."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[5]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.instance_census.a3_pilot_audit import (  # noqa: E402
    GEOMETRY_FIELDS,
    _read_official_instance,
    _validate_record_shape,
    verify_source_identity,
)
from tools.instance_census.records import loads_jsonl, parse_json  # noqa: E402


def _value(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def verify_instance(
    *,
    source_root: Path,
    census_run: Path,
    basename: str,
) -> dict[str, Any]:
    """Reparse exactly one raw source and compare every geometry field."""
    data_root = source_root.resolve(strict=True)
    run_root = census_run.resolve(strict=True)
    raw_path = data_root / basename
    if raw_path.is_symlink():
        raise ValueError(f"raw source is a symlink: {basename}")
    records_path = run_root / "records.jsonl"
    records = loads_jsonl(records_path.read_text(encoding="utf-8"))
    selected = [record for record in records if record["file"] == basename]
    if len(selected) != 1:
        raise ValueError(f"expected exactly one census record for {basename}")
    record = _validate_record_shape(selected[0])
    digest, size = verify_source_identity(raw_path, data_root, record)
    raw = _read_official_instance(raw_path)

    fields = [
        {
            "field": "instance_uid",
            "independent_value": _value(raw.instance_uid),
            "record_value": _value(record["instance_uid"]),
            "comparison": (
                "EXACT_MATCH"
                if raw.instance_uid == record["instance_uid"]
                else "MISMATCH"
            ),
            "comparison_method": "official parser; exact string equality",
        },
        {
            "field": "robots",
            "independent_value": _value(raw.robots),
            "record_value": _value(record["robots"]),
            "comparison": (
                "EXACT_MATCH" if raw.robots == record["robots"] else "MISMATCH"
            ),
            "comparison_method": "official parser; exact integer equality",
        },
    ]
    for field in GEOMETRY_FIELDS:
        expected = raw.fields[field]
        actual = record["geometry"].get(field)
        fields.append(
            {
                "field": field,
                "independent_value": _value(expected),
                "record_value": _value(actual),
                "comparison": (
                    "EXACT_MATCH" if expected == actual else "MISMATCH"
                ),
                "comparison_method": (
                    "official parser/rasterizers; independent set, bounds, and "
                    "integer derivation; exact equality"
                ),
            }
        )
    return {
        "basename": basename,
        "raw_sha256": digest,
        "raw_size_bytes": size,
        "status": (
            "PASS"
            if all(row["comparison"] == "EXACT_MATCH" for row in fields)
            else "FAIL"
        ),
        "fields": fields,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--census-run", type=Path, required=True)
    parser.add_argument("--basename", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result = verify_instance(
            source_root=args.data_dir,
            census_run=args.census_run,
            basename=args.basename,
        )
    except (OSError, UnicodeError, ValueError, TypeError, json.JSONDecodeError) as error:
        print(f"independent geometry verification failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
