# LP2 License Initialization Results

All tests used the same LP1-identified candidate pair, copied byte-preservingly into per-test directories with exact filenames. No license payload hashes were computed. Final tests ran sequentially through the qualified `posix_spawn` supervisor, with a 20-second timeout and 512 MiB RSS cap. Each API process loaded KONT v7.2.4; no watchdog or memory termination occurred.

| Test | API / isolated source | Result |
|---|---|---|
| HOME default | `KONT_CreateEnv`; only pair in isolated `$HOME/kont`, `KONT_LICENSE_DIR` unset | Code 4; `LICENSE_DISCOVERED_BUT_REJECTED` |
| Environment variable | `KONT_CreateEnv`; only pair in child `KONT_LICENSE_DIR`, empty HOME | Code 4; variable confirmed visible; `LICENSE_DISCOVERED_BUT_REJECTED` |
| Installation-local | `KONT_CreateEnvWithPath`; pair beside isolated KONT CLI copy | Code 4; `LICENSE_DISCOVERED_BUT_REJECTED` |
| Explicit path | `KONT_CreateEnvWithPath`; only pair in supplied absolute directory | Code 4; `LICENSE_DISCOVERED_BUT_REJECTED` |
| No-pair control | Explicit directory and all fallback locations empty | Code 0; logs `No license found` and limited non-commercial mode |
| Explicit pair + empty environment directory | Explicit directory contains pair; `KONT_LICENSE_DIR` empty | Code 4; explicit directory remains effective |
| Empty explicit directory + environment pair | Explicit directory empty; `KONT_LICENSE_DIR` contains pair | Code 4; environment location is also considered |

The control's KONT log independently reports no license files in each tested lookup root. In contrast, the candidate pair was the only possible source in each isolated path test, and each resulted in code 4 rather than the control's code 0/no-license behavior. This is affirmative evidence that KONT discovered the pair and rejected it during license validation; it is not merely an inference from file presence.

The documented meaning of code 4 is generic license-validation failure. `KONT_GetLicenseMsg` returned code 0, but its text was recorded only as `other_redacted`; no raw native license-message contents appear in LP2 evidence. The specific reason—version, signature, expiry, entitlement, machine binding, or another validation rule—remains unresolved.

The official CLI was not run in LP2. No model or solver operation was created.
