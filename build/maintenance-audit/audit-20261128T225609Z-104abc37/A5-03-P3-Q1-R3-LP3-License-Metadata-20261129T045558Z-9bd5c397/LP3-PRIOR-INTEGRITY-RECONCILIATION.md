# LP3 Prior Integrity Reconciliation

Every required prior integrity manifest passed before LP3 inspection and was rechecked after it:

| Evidence | Verified |
|---|---:|
| LP1 | 14/14 |
| LP2 | 16/16 eligible artifacts |
| R1 recovery | 12/12 |
| macOS R3 | 14/14 |
| R2 | 13/13 |

LP1, LP2, R1, and macOS R3 SHA-256 manifests were verified entry-by-entry. LP2 excludes its eight copied license payloads and self-excludes its manifest. R2's tabular manifest was checked for file size and SHA-256 on all 13 eligible entries. The protected binaries remain:

- `kont_cmd`: `1dfb0fef5047ae358bba2022bdff9012bde8c69dcd91580616735f26927c95d4`
- `libkont.dylib`: `56d73e0ec86beff48b947ffa7d8f3d858be2dc99b21f9b144b9f061fa438455a`

Original and staged binary hashes matched. The Downloads source pair still has LP2's recorded sizes and modification times (537 bytes / 870 bytes; both `2026-09-21T18:11:00+0330`); no content was read from `license.key` and no license payload hashes were computed. Prior evidence files were not edited.
