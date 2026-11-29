# LP3 Version Compatibility

The three version identities are distinct:

| Component | Version metadata |
|---|---|
| Solver executable / native library | KONT v7.2.4 |
| Hardware-information utility | KONT v7.1.2; build date 2024-05-23 |
| License metadata | major 7, minor 2 |

The installed KONT 7.2 guide says the license `VERSION` major must match the installed KONT software major. The sanitized license major is 7, matching the solver's major version. The documented major-version compatibility check therefore passes.

The utility's v7.1.2 identity is the hardware-information tool version, not the solver version or license version. No KONT documentation found here requires those tool versions to be identical. No incompatibility is inferred from this difference.

No undocumented requirement for a matching minor or patch version was found. The sanitized output records major/minor only. The license's signature and entitlement validity remain unverified; the version result does not resolve KONT's code-4 validation failure.
