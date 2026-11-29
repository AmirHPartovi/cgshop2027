# LP3 Final Report

## Primary result: `LICENSE_REJECTION_CAUSE_UNRESOLVED`

KONT's installed guide documents `license.dat` as plaintext key-value metadata. A local read-only parser safely extracted only approved fields. It did not open `license.key`, modify either file, expose raw values, or compute license hashes.

The license metadata reports major version 7 / minor 2, which meets KONT's documented same-major rule for the KONT v7.2.4 solver. The hardware tool's v7.1.2 version is separate and is not evidence of a solver-version mismatch. The expiry date is 2027-01-30; the license was not expired at LP1, LP2, or LP3 dates. The username field matches the current OS account. A license type/category and product identifier were not identified, and no recognized entitlement/category field was present.

The license contains one MAC candidate and one CPUID candidate. The historical hardware report was not present in the local evidence or scoped user folders; only its non-secret summary (KONT v7.1.2, 2024-05-23 build, 2026-09-20 run, Apple M1 Pro, 14 reported MAC addresses) was available from the user's message. Therefore neither identifier could be compared, hardware-binding consistency remains unknown, and no new hardware utility run was justified. No actual identifiers or username were recorded.

LP2 established discovery followed by native code-4 validation rejection. The visible metadata does not show a version or expiration mismatch, but it does not establish signature validity or entitlement. Because `kont_licgen -v` is absent, cryptographic and entitlement validity remain unknown; the specific cause is unresolved.

Integrity totals: LP1 14/14, LP2 16/16 eligible artifacts, R1 12/12, macOS R3 14/14, and R2 13/13. LP3's own eligible artifacts are verified by its manifest. Original/staging installations and source files remain unchanged. No raw license or hardware identifiers were exposed; no solver model or benchmark was run.

```text
P3_KONT_LICENSE_FORMAT_IDENTIFIED=YES
P3_KONT_LICENSE_VERSION_IDENTIFIED=YES
P3_KONT_LICENSE_VERSION_COMPATIBLE=YES
P3_KONT_LICENSE_EXPIRED=NO
P3_KONT_LICENSE_USERNAME_MATCH=YES
P3_KONT_LICENSE_MAC_MATCH=UNKNOWN
P3_KONT_LICENSE_CPUID_MATCH=UNKNOWN
P3_KONT_LICENSE_HARDWARE_BINDING_MATCH=UNKNOWN
P3_KONT_LICENSE_METADATA_CONSISTENT=UNKNOWN
P3_KONT_LICENSE_CRYPTOGRAPHIC_VALIDITY=UNKNOWN
P3_KONT_LICENSE_ENTITLEMENT_VALIDITY=UNKNOWN
P3_KONT_LICENSE_NATIVE_VALIDATION=NO
P3_KONT_LICENSE_ROOT_CAUSE=UNKNOWN
P3_KONT_NATIVE_BACKEND_CANDIDATE=NO
P3_KONT_P2_ADAPTER_QUALIFIED=NO
P3_SOLVER_EXPERIMENT_READY=NO
```
