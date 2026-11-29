# LP1 Final Report

## Finding: `LICENSE_INITIALIZATION_STILL_INVALID`

KONT v7.2 documentation confirms the exact filenames `license.dat` and `license.key`, colocated in one directory. It recommends `$HOME/kont`, which expands here to `/Users/amirpartovi/kont` (lowercase, case-sensitive), also documents placing the files beside the KONT CLI/library, and explicitly supports a custom `KONT_LICENSE_DIR` on macOS. LP1 tested the sole complete pair currently found in Downloads by copying it, without renaming, into the isolated run's `license/` directory and passing that absolute directory to documented `KONT_CreateEnvWithPath`.

The native initialization returned `KONT_RETCODE_LICENSE` (code 4), with `API call failed: invalid license`. Thus the documented name and directory convention is confirmed, but the result does not distinguish file discovery from pair rejection. The exact underlying license cause remains undetermined. KONT documentation says the license major version must match; license contents were not read, so version compatibility is unknown. The documented `kont_licgen -v` utility was not installed. The official interactive CLI startup attempt did not complete under the watchdog and was stopped without a captured transcript.

The Downloads pair metadata was `license.dat` 537 bytes and `license.key` 870 bytes, both modified `2026-09-21T18:11:00+0330`, mode `0664`, uid 501/gid 20. The same respective size and modification time appear on the R1 original/staging pair. Because license contents were neither compared nor hashed, byte identity with the R1 pair is **not established**; the metadata match does not prove that the package is new or different.

The original installation and R1 staging installation were not modified. The newly downloaded pair remained unchanged in Downloads; test copies are retained under the LP1 run directory. Prior integrity totals all pass: R2 13/13, previous macOS R3 14/14, and R1 12/12. LP1's own integrity manifest excludes copied license payloads and self-excludes.

No solver model, CG:SHOP instance, Tier benchmark, rooted-flow model, surrogate, or P2 adapter was executed. No global macOS security setting was changed. Readiness remains:

```text
KONT_LICENSE_INITIALIZATION=NO
P3_KONT_NATIVE_BACKEND_CANDIDATE=NO
P3_KONT_P2_ADAPTER_QUALIFIED=NO
P3_SOLVER_EXPERIMENT_READY=NO
```
