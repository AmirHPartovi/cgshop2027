# KONT License Error Semantics

## Documented meaning

`include/kont.h` defines `KONT_RETCODE_LICENSE` as numeric code `4`. The installed API reference (`capiref.html`, return-code list) and `constant.html` define it as **license validation failure**. They do not define code 4 as file-not-found, invalid signature, expiry, version mismatch, or hardware binding. They direct callers to `KONT_GetLicenseMsg` for further information.

The C probe called `KONT_GetLicenseMsg` when KONT returned an environment object. Its return code and a conservative allowlisted message classification were recorded; raw license-message text was not persisted. The message did not match the specific documented-style categories in the probe, so it remains `other_redacted`. No exact cause can be extracted from the persisted output.

## Differential no-license control

The explicit-path control directory contained no license files. KONT returned code `0`, emitted “No license found. Starting KONT with size limitations for non-commercial use”, and logged that it found no license files in the supplied directory, current working directory, helper binary directory, isolated HOME, or `KONT_LICENSE_DIR`.

In each isolated path test, the candidate pair was the only license pair in the relevant search location(s); the same no-pair fallback roots were empty. Each candidate test returned code `4` rather than the control's code `0`/no-license result. This differential, plus the test-specific search isolation, supports `LICENSE_DISCOVERED_BUT_REJECTED`: KONT found a license candidate and failed validation. It does **not** establish why validation failed or prove a specific cryptographic, expiry, product, entitlement, or machine-binding defect.

## Documented possible incompatibilities

The installed guide's FAQ says the `VERSION` major version in `license.dat` must match the installed software and mentions an invalid public-key signature as a possible configuration error. Its sample format also includes `EXPIRY`, `MAC`, and `CPUID` fields; documentation alone does not establish that those fields caused this failure or that they are mandatory for this pair.

LP2 did not inspect the pair contents, version, expiry, identifiers, or signature. Therefore product/version compatibility, entitlement, expiration, and any machine binding remain unknown. No COPT documentation was used.
