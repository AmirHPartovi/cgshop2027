# LP2 Final Report

## Finding: `LICENSE_DISCOVERED_BUT_REJECTED`

LP2 revalidated that LP1 used `KONT_CreateEnvWithPath` correctly: KONT documents `licDir` as a directory containing license files, and LP1 passed an absolute directory (not a file or installation root), without a trailing slash. The API documentation makes code 4 a generic license-validation failure only; it does not define code 4 as missing files, bad signature, expiry, version mismatch, or hardware binding.

The isolated matrix tested all documented locations with one pair: `$HOME/kont` through `KONT_CreateEnv`, `KONT_LICENSE_DIR` through `KONT_CreateEnv`, installation-local placement beside a copied CLI using `KONT_CreateEnvWithPath`, and an explicit directory using `KONT_CreateEnvWithPath`. Every candidate test returned code 4. A no-pair control returned code 0, explicitly logged no license files in all lookup locations, and entered the non-commercial size-limited mode. The pair was the only possible source in each candidate test. This differential confirms discovery followed by validation rejection.

KONT also checks the explicit `licDir` and may continue to standard lookup roots, including HOME and `KONT_LICENSE_DIR`. LP2 tested explicit-pair/empty-environment and empty-explicit/environment-pair cases; each source independently led to code 4, so the variable supplements rather than overrides the explicit path. The installed guide separately documents HOME precedence over `KONT_LICENSE_DIR` when both hold a pair.

The cause of rejection remains `LICENSE_INITIALIZATION_FAILURE_CAUSE_UNRESOLVED`. KONT's documented `KONT_GetLicenseMsg` route did not yield a safely classifiable message; the raw text was not recorded. KONT documentation identifies major-version compatibility and public-key signature as possible issues, and its sample license format includes expiry and machine-related fields, but none can be attributed here. The pair contents and license version were not inspected. The documented `kont_licgen -v` validator is absent from the installation and no package receipt was found.

Current source pair metadata: `/Users/amirpartovi/Downloads/amirp120/license.dat` (537 bytes) and `license.key` (870 bytes), both modified `2026-09-21T18:11:00+0330`, regular files, mode `0664`, uid 501/gid 20; parent directory mode `0700`. Both files were in the same directory and were the only current matching pair. These sizes and timestamps also match the R1 pair; without comparing contents, whether the Downloads pair is byte-identical to R1 remains unknown. The source pair was unchanged.

Integrity totals: LP1 14/14, R1 12/12, macOS R3 14/14, R2 13/13, and LP2 16/16 eligible artifacts. LP2 excludes its eight copied license payloads and self-excludes its integrity manifest. Original KONT and R1 staging installations remain unchanged. Global macOS security was not changed. No solver model, benchmark, official instance, surrogate, or P2 adapter was run.

```text
P3_KONT_API_PATH_CONTRACT_VERIFIED=YES
P3_KONT_LICENSE_ERROR_SEMANTICS_VERIFIED=YES
P3_KONT_HOME_PATH_TEST=YES
P3_KONT_ENV_PATH_TEST=YES
P3_KONT_INSTALLATION_LOCAL_PATH_TEST=YES
P3_KONT_EXPLICIT_API_PATH_TEST=YES
P3_KONT_LICENSE_DISCOVERY_CONFIRMED=YES
P3_KONT_NATIVE_VALIDATOR_STATUS=KONT_NATIVE_VALIDATOR_DOCUMENTATION_ONLY
P3_KONT_LICENSE_INITIALIZATION=NO
P3_KONT_LICENSE_VALID=NO
P3_KONT_RESEARCH_USE_SCOPE=NO
P3_KONT_NATIVE_BACKEND_CANDIDATE=NO
P3_KONT_P2_ADAPTER_QUALIFIED=NO
P3_SOLVER_EXPERIMENT_READY=NO
```
