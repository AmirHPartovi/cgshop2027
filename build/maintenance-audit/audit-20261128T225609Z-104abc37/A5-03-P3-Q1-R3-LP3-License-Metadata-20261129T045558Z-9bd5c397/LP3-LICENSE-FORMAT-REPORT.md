# KONT License Format Report

The installed KONT 7.2 guide (`docs/kont-userguide_en/install.html`, “Others”, `#others`) documents `license.dat` as key-value license metadata and `license.key` as the public RSA key used by KONT to verify the signature in `license.dat`. The guide's sample shows fields such as `USER`, `EXPIRY`, `VERSION`, `TYPE`, `MAC`, and `CPUID`. KONT's FAQ additionally says the license major version must match the installed software major version.

The documented format therefore permits a local read-only metadata inspection. `lp3_metadata_audit.py` parses only the documented key-value structure in `license.dat`. It emits no raw field values, does not open `license.key`, does not hash either license payload, and does not implement signature validation.

The sanitized result identifies `VERSION` and `EXPIRY` fields. A username field is present and was compared locally with the current OS account, emitting only the match boolean. MAC and CPUID fields are present; actual values were not emitted. The parser recognized no product identifier or entitlement/category field. `TYPE` was not identified in the parsed fields.

The report treats the documentation's signature-validation and legal-license checks as KONT's responsibility. Metadata inspection cannot prove signature validity or entitlement.
