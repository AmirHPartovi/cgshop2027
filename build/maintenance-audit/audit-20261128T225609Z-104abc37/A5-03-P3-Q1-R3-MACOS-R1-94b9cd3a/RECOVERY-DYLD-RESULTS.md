# Dyld Recovery Results

The staging executable starts and prints `KONT v7.2.4`. The staging native library loads in the official CLI and in the staging C API helper.

Native license probe result:

`create_env_code=4`

`API call failed: invalid license`

No dyld/library-load failure remains in the staging copy.
