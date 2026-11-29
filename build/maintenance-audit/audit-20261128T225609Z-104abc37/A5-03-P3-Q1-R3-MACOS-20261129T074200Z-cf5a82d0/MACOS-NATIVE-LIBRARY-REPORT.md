# Native Library Report

`libkont.dylib` is a universal x86_64/arm64 library. It has an ad-hoc signature and no TeamIdentifier.

The previous custom license probe failed before environment creation:

`Library not loaded: @rpath/libkont.dylib`

The macOS policy reported:

`code signature in /Applications/kont72/lib/libkont.dylib not valid for use in process: library load disallowed by system policy`

The official CLI also starts successfully under a safe invocation, so the custom helper's load context is not treated as evidence that the official CLI cannot use the library.
