# LP2 Prior Integrity Reconciliation

| Prior evidence | Verified |
|---|---:|
| LP1 license-path investigation | 14/14 |
| R1 controlled recovery | 12/12 |
| Previous macOS R3 | 14/14 |
| R2 identity/license audit | 13/13 |

LP1, R1, and macOS R3 SHA-256 manifests were checked with `shasum -a 256 -c`. R2's tabular manifest was verified by checking all 13 `SHA256_VERIFIED` entries for both file size and SHA-256; its self-excluded manifest row was not counted. All four prior manifests were rechecked after the LP2 matrix; totals remained unchanged. No prior evidence was edited.

The R1 manifest records `backup_verified=true`. Rechecked executable/library SHA-256 values:

| File | Original | R1 staging | LP2 recheck |
|---|---|---|---|
| `bin/kont_cmd` | `1dfb0fef5047ae358bba2022bdff9012bde8c69dcd91580616735f26927c95d4` | same | same |
| `lib/libkont.dylib` | `56d73e0ec86beff48b947ffa7d8f3d858be2dc99b21f9b144b9f061fa438455a` | same | same |

No license payload was hashed.
