# P3-Q2 KONT Native Qualification Report

## Verdict: `BLOCKED` at native environment initialization

The documented KONT 7.2.4 native API was probed using the canonical library
and license directory. The intended library loaded and reported version
7.2.4, but `KONT_CreateEnvWithPath` returned code `4` with diagnostic
`API call failed: invalid license`. The cause of the license rejection is
unknown. A non-null environment handle was returned despite the error and was
cleanly closed and deleted (both return codes `0`); this cleanup does not
change the failed initialization result.

## Probe record

- Product/header/banner version: KONT 7.2.4.
- Library loaded: `/Applications/kont72/lib/libkont.dylib` (confirmed by
  `dladdr` on `KONT_CreateEnvWithPath`).
- Executable/runtime path: `/Applications/kont72`; probe compiled with
  `/Applications/kont72/include` and linked against
  `/Applications/kont72/lib/libkont.dylib`.
- License-directory argument: `/Users/amirpartovi/kont`.
- Documented signatures in `kont.h`:
  - `int KONT_CALL KONT_CreateEnvWithPath(const char *licDir, kont_env **p_env);`
  - `int KONT_CALL KONT_CloseEnv(kont_env **p_env);`
  - `int KONT_CALL KONT_DeleteEnv(kont_env **p_env);`
  - `int KONT_CALL KONT_GetRetcodeMsg(int code, char *buff, int buffSize);`
- Banner call: return code `0`, banner `KONT v7.2.4. Build date Mar 14 2025`.
- Environment creation: return code `4`, diagnostic `API call failed: invalid license`.
- Environment cleanup: close return code `0`; delete return code `0`.
- Process/resource record: supervisor exit `0`; native process exit `0`;
  wall time about `1.71 s`; peak RSS `606,208` bytes; no watchdog timeout and
  no 512 MiB cap event; external timeout was 15 seconds.
- Source and exact output: `native-probe/kont_native_init_probe.c` and
  `logs/kont-native-init.log`.

No license file contents, keys, hardware identifiers, or other license
payloads were read or emitted. License files, ownership, permissions,
installation files, and macOS security settings were not changed.

## Gates not attempted

Native initialization did not pass. Therefore LP qualification, MIP
qualification, and the exact Rooted-Flow adapter were not attempted. The
standalone probe's process limit is not evidence that production solver
resource controls are qualified. No LP/MIP model or official instance was
solved.

P2-R4 numerical normalization has its own independent verdict and test
evidence in `P2-R4-NUMERICAL-NORMALIZATION-REPORT.md`.
