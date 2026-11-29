# dyld Diagnostics

The prior custom probe used `/Applications/kont72/lib/libkont.dylib` and received:

`code signature in <library> not valid for use in process: library load disallowed by system policy`

This is consistent with Library Validation/system policy affecting the custom helper context. It is not a license-initialization result.

The official CLI startup command completed successfully under the qualified supervisor and printed `KONT v7.2.4`.
