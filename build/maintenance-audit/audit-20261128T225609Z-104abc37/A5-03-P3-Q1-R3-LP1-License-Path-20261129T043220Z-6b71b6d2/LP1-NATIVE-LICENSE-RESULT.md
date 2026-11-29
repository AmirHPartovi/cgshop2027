# Native License Initialization Result

The test used KONT's documented `KONT_CreateEnvWithPath` API against the isolated LP1 license directory. The probe was built against the R1 staging headers and `libkont.dylib` and executed through `tools.solver_qualification.posix_spawn_supervisor.run_isolated` with a 30-second timeout and 512 MiB RSS cap.

Captured combined stdout/stderr:

```text
banner=KONT v7.2.4. Build date Mar 14 2025
create_env_code=4
retcode_message=API call failed: invalid license
license_message_class=other_redacted
```

- Exit status: `1`
- Wall time: approximately `1.35 s`
- Watchdog or memory termination: no
- `KONT_RETCODE_LICENSE`: code `4`
- Finding: `LICENSE_INITIALIZATION_STILL_INVALID`

`KONT_GetLicenseMsg` was called when an environment object was returned. Its raw text was not persisted; only a non-sensitive category was recorded. The result does not tell whether the files were undiscovered or discovered and rejected. It does not establish a version, entitlement, expiration, or hardware-binding cause.

The documented `kont_licgen -v` utility was unavailable locally. An auxiliary attempt to start the official interactive `kont_cmd` with the isolated directory did not finish under the supervisor's 30-second watchdog. The supervisor did not return a captured transcript; the command was explicitly stopped, and a process check found no remaining KONT process. No further startup retry was made.

No problem, model, optimization, or solver operation was created or run.
