# Prior Integrity Reconciliation

All prerequisite manifests passed before the LP1 license test and were rechecked afterward:

| Evidence | Verified |
|---|---:|
| P3-Q1-R2 identity/license audit | 13/13 |
| Previous macOS R3 diagnostic | 14/14 |
| R1 controlled recovery | 12/12 |

R2 TSV entries marked `SHA256_VERIFIED` were checked for both recorded size and SHA-256; the manifest's self-excluded row was not counted. R3 and R1 SHA-256 manifests were verified with `shasum -a 256 -c`. No earlier audit file was changed.

R1 recorded `backup_verified=true`. Its original and staging binary hashes were rechecked:

| Binary | Original SHA-256 | R1 staging SHA-256 | LP1 recheck |
|---|---|---|---|
| `bin/kont_cmd` | `1dfb0fef5047ae358bba2022bdff9012bde8c69dcd91580616735f26927c95d4` | same | same |
| `lib/libkont.dylib` | `56d73e0ec86beff48b947ffa7d8f3d858be2dc99b21f9b144b9f061fa438455a` | same | same |

No license-file hash was computed or included. The original, R1 staging, and Downloads license files were compared only by permitted metadata.
