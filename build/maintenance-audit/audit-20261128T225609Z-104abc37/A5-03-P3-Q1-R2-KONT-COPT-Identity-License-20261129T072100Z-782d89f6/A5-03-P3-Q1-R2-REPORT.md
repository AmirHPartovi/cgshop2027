# A5-03-P3-Q1-R2 Identity and License Report

## Final classification: BLOCKED

The installed product is **verified as a KONT distribution**, not established as COPT.

## Product identity

- Executable: `/Applications/kont72/bin/kont_cmd`
- SHA-256: `1dfb0fef5047ae358bba2022bdff9012bde8c69dcd91580616735f26927c95d4`
- Mach-O universal x86_64 and arm64
- Startup banner: `KONT v7.2.4. Build date Mar 14 2025`
- Headers and API namespaces are `kontcpp_*` / KONT.
- No COPT-named executable or linked COPT library was established.

Classification: `VERIFIED_NON_COPT_KONT`

## License

The installation contains `license.dat` and `license.key`, but no COPT identity or COPT license-validator utility was established. Therefore the license is not classified as a COPT license:

`NOT_A_COPT_LICENSE`

## Readiness

- P3_COPT_ENGINE_IDENTITY_VERIFIED = NO
- P3_COPT_LICENSE_VALID = NO
- P3_COPT_LP_CAPABILITY = NO
- P3_COPT_MIP_CAPABILITY = NO
- P3_COPT_GENERAL_INTEGER_CAPABILITY = NO
- P3_COPT_BACKEND_CANDIDATE = NO
- P3_RESOURCE_CONTROLS_QUALIFIED = YES
- P3_OFFICIAL_VERIFIER_QUALIFIED = YES
- P3_SOLVER_EXPERIMENT_READY = NO

No solver model or official CG:SHOP instance was executed.
