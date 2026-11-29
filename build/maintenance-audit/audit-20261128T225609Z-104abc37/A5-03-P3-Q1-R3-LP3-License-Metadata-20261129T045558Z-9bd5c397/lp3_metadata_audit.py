#!/usr/bin/env python3
"""Read KONT license.dat locally and emit sanitized metadata only."""

from __future__ import annotations

import json
import os
import pwd
import re
from datetime import date
from pathlib import Path


LICENSE_DAT = Path.home() / "Downloads" / "amirp120" / "license.dat"
AUDIT_DATES = {
    "LP1": date(2026, 11, 29),
    "LP2": date(2026, 11, 29),
    "LP3": date(2026, 11, 29),
}
EXPECTED_PRODUCT = "KONT"
SAFE_TYPES = {
    "academic",
    "commercial",
    "evaluation",
    "floating",
    "node-locked",
    "server",
    "trial",
}


def parse_documented_key_value_file(path: Path) -> dict[str, list[str]]:
    fields: dict[str, list[str]] = {}
    text = path.read_text(encoding="utf-8", errors="strict")
    for line in text.splitlines():
        candidate = line.strip()
        if not candidate or candidate.startswith("#"):
            continue
        key, separator, value = candidate.partition("=")
        if not separator:
            continue
        normalized_key = key.strip().upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", normalized_key):
            continue
        fields.setdefault(normalized_key, []).append(value.strip())
    return fields


def one_value(fields: dict[str, list[str]], *keys: str) -> str | None:
    values = [value for key in keys for value in fields.get(key, [])]
    return values[0] if len(values) == 1 else None


def main() -> int:
    try:
        fields = parse_documented_key_value_file(LICENSE_DAT)
    except (OSError, UnicodeError) as error:
        print(
            json.dumps(
                {
                    "format": "documented_plaintext_key_value",
                    "inspection": "BLOCKED",
                    "error_class": type(error).__name__,
                    "raw_license_content_emitted": False,
                },
                indent=2,
            )
        )
        return 2

    version = one_value(fields, "VERSION")
    version_match = re.fullmatch(r"(\d+)\.(\d+)(?:\.(\d+))?", version or "")
    major = int(version_match.group(1)) if version_match else None
    minor = int(version_match.group(2)) if version_match else None
    version_compatible = (
        "UNKNOWN"
        if major is None
        else "YES"
        if major == 7
        else "NO"
    )

    expiry_text = one_value(fields, "EXPIRY")
    try:
        expiry = date.fromisoformat(expiry_text) if expiry_text else None
    except ValueError:
        expiry = None
    expired_at = {}
    for label, audit_date in AUDIT_DATES.items():
        if expiry is None:
            expired_at[label] = "UNKNOWN"
        elif expiry < audit_date:
            expired_at[label] = "YES"
        elif expiry > audit_date:
            expired_at[label] = "NO"
        else:
            expired_at[label] = "UNKNOWN"

    username = one_value(fields, "USER")
    current_account = pwd.getpwuid(os.getuid()).pw_name
    username_matches = (
        "UNKNOWN" if username is None else "YES" if username == current_account else "NO"
    )

    mac_values = fields.get("MAC", [])
    cpuid_values = fields.get("CPUID", [])
    product_values = [
        value
        for key in ("PRODUCT", "PRODUCT_ID", "PRODUCTID", "PRODUCT_NAME", "APPLICATION")
        for value in fields.get(key, [])
    ]
    product_matches = (
        "UNKNOWN"
        if not product_values
        else "YES"
        if all(EXPECTED_PRODUCT.casefold() in value.casefold() for value in product_values)
        else "NO"
    )

    type_value = one_value(fields, "TYPE", "LICENSE_TYPE", "CATEGORY")
    if type_value is None:
        license_type = "UNKNOWN"
    else:
        normalized_type = type_value.strip().lower().replace("_", "-")
        license_type = (
            normalized_type if normalized_type in SAFE_TYPES else "OTHER_REDACTED"
        )

    sanitized = {
        "format": "documented_plaintext_key_value",
        "license_version_field_present": bool(fields.get("VERSION")),
        "license_version_major": major,
        "license_version_minor": minor,
        "license_version_compatibility": version_compatible,
        "license_expiry_field_present": bool(fields.get("EXPIRY")),
        "license_expiry_date": expiry.isoformat() if expiry else None,
        "license_expired_at_lp1_date": expired_at["LP1"],
        "license_expired_at_lp2_date": expired_at["LP2"],
        "license_expired_at_lp3_date": expired_at["LP3"],
        "license_username_field_present": bool(fields.get("USER")),
        "license_username_matches_current_account": username_matches,
        "license_mac_field_present": bool(mac_values),
        "license_mac_matches_hardware_report": "UNKNOWN",
        "license_mac_candidate_count": len(mac_values),
        "license_cpuid_field_present": bool(cpuid_values),
        "license_cpuid_matches_hardware_report": "UNKNOWN",
        "license_cpuid_candidate_count": len(cpuid_values),
        "license_type_identified": license_type,
        "license_product_identifier_field_present": bool(product_values),
        "license_product_identifier_match": product_matches,
        "license_entitlement_metadata_present": any(
            fields.get(key)
            for key in ("TYPE", "LICENSE_TYPE", "CATEGORY", "ENTITLEMENT")
        ),
        "raw_user_mac_cpuid_or_other_values_emitted": False,
        "license_key_opened": False,
        "license_payload_hashes_computed": False,
    }
    print(json.dumps(sanitized, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
