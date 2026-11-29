# KONT Documentation Search

## Local sources inspected

The installed KONT 7.2 user guide was read from the R1 staging copy:

- `docs/kont-userguide_en/install.html`, especially “Setting Up License” (`#setting-up-license`), “Via HOME directory method” (`#via-home-directory-method-recommended`), and “Via environment variable method” (`#via-environment-variable-method`).
- `docs/kont-userguide_en/faq.html`, license validation FAQ.
- `docs/kont-userguide_en/capiref.html`, `KONT_CreateEnvWithPath`, `KONT_GetLicenseMsg`, and return-code descriptions.
- `docs/kont-userguide_en/constant.html`, `KONT_RETCODE_LICENSE`.
- `docs/kont-userguide_en/cmdline.html`, CLI prerequisites.
- `docs/kont-userguide_en.pdf`, whose searchable text was also checked.

The guide specifies the pair names `license.dat` and `license.key`, together in one directory. For one KONT installation, the pair may be placed beside the KONT dynamic library or command-line executable. It also recommends `$HOME/kont`; for this account, `$HOME` was `/Users/amirpartovi`, so the expanded path is `/Users/amirpartovi/kont`. The directory name `kont` is explicitly case-sensitive and lowercase. A customized directory is supported via the documented `KONT_LICENSE_DIR` variable, including on macOS.

The C API reference documents `KONT_CreateEnvWithPath(licDir, &env)` as validating the license in the supplied directory. It documents `KONT_GetLicenseMsg` as the source of additional failure detail. The LP1 probe called this documented API using the isolated test directory. `KONT_RETCODE_LICENSE` is described as license validation failure (numeric value 4).

The FAQ documents `kont_licgen -v` as a license validation diagnostic and says a license major version must match KONT's major version. No `kont_licgen` executable was present in the R1 installation or on `PATH`, so it was not run. No license contents were inspected to check the version.

`COPT_LICENSE_DIR` is not used as a KONT path. It was unset in the initial environment. KONT documentation, rather than product-name similarity, was used to select the path and API.

Binary printable strings were considered supporting evidence only; the test path and API were selected from the installed documentation.
