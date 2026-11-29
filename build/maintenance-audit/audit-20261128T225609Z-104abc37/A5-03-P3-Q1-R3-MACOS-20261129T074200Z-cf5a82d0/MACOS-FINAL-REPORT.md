# macOS Final Report

## Setup status: SETUP_DIAGNOSIS_INCOMPLETE

Root cause: Gatekeeper rejects the ad-hoc-signed, quarantined KONT executable and native library. The exact library-load failure from a custom helper is not a license failure.

KONT official CLI starts and prints the v7.2.4 banner under the qualified process supervisor, but license initialization remains unvalidated.

Required next step: user approval of the exact executable. No global security weakening or re-signing was performed.
