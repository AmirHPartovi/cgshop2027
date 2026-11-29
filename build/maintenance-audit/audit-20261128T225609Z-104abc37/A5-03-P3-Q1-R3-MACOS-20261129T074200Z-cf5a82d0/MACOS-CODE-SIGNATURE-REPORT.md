# Code-Signature Report

Both `kont_cmd` and `libkont.dylib` are ad-hoc/linker-signed universal binaries.

- No TeamIdentifier.
- No developer certificate or notarization evidence.
- `codesign --verify --strict` fails: code object is not signed at all as assessed by strict verification.
- Gatekeeper reports `source=no usable signature`.

This is an unsigned/ad-hoc package signature issue, not evidence of modified executable contents.
