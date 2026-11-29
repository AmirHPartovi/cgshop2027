# A5-03-P3-Q1-R1 Report

## Final classification: BLOCKED

The local KONT executable has a valid KONT command-line installation, license files, and a usable process environment, but its COPT identity is not established. The help-only license probe did not complete. No COPT backend adapter or synthetic COPT solver probe is therefore authorized.

## Readiness flags

- P3_COPT_IDENTITY_VERIFIED = NO
- P3_COPT_LICENSE_QUALIFIED = NO
- P3_BACKEND_QUALIFIED = NO
- P3_RESOURCE_CONTROLS_QUALIFIED = YES
- P3_OFFICIAL_VERIFIER_QUALIFIED = YES
- P3_SOLVER_EXPERIMENT_READY = NO

## Process-control recovery

The new `posix_spawn_supervisor.py` avoids `fork()` and uses `os.posix_spawnp` plus `os.setpgid`. A three-test synthetic suite passed:

- Normal process completion.
- External timeout.
- Small RSS-cap child termination.

This qualifies process spawning and process-group/RSS control for harmless child processes. It does not qualify a solver or CG:SHOP workload.
