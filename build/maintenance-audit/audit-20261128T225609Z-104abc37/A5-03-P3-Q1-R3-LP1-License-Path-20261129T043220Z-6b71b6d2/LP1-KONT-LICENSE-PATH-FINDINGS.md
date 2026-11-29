# KONT License Path Findings

- **Required names:** `license.dat` and `license.key`, lowercase, together in the same directory.
- **Documented locations:** recommended `$HOME/kont`, which expands here to `/Users/amirpartovi/kont` (the folder name must be lowercase); alternatively, for the current KONT installation, alongside the KONT dynamic library or CLI; or a customized directory specified by `KONT_LICENSE_DIR`.
- **MacOS environment variable:** `KONT_LICENSE_DIR` is explicitly documented. No undocumented variable was introduced. `COPT_LICENSE_DIR` is not a KONT substitute.
- **LP1 location tested:** `build/maintenance-audit/audit-20261128T225609Z-104abc37/A5-03-P3-Q1-R3-LP1-License-Path-20261129T043220Z-6b71b6d2/license/`, passed explicitly to documented `KONT_CreateEnvWithPath`.
- **Case sensitivity:** the user-home directory component `kont` is expressly case-sensitive and lowercase. The guide uses the exact lowercase filenames above.
- **Pair/version compatibility:** the guide's FAQ says the license major version must match KONT's. Its contents were not inspected, so compatibility with KONT 7.2.4 is unconfirmed.
- **Relative resolution:** no relative-path rule was needed or inferred; LP1 supplied an absolute license-directory path.
- **Finding:** `LICENSE_INITIALIZATION_STILL_INVALID`. The documented API returned `KONT_RETCODE_LICENSE` (code 4). This does not distinguish an undiscovered pair from a found-but-rejected pair, so LP1 does not claim either `LICENSE_PATH_CONFIRMED_BUT_PAIR_INVALID` or a specific version/entitlement cause.

The files were copied from one complete Downloads pair into this isolated test directory without renaming or altering their contents. The R1 staging installation and the original installation were not used as destinations.
