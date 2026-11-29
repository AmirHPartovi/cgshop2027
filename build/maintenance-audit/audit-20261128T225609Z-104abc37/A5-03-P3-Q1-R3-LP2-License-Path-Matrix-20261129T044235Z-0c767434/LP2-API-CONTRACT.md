# KONT 7.2 API Contract

## Documentation and signature

Installed source: R1 staging `docs/kont-userguide_en/capiref.html`, section `KONT_CreateEnvWithPath` (`#kont-createenvwithpath`), and `include/kont.h`.

The documented declaration is:

```c
int KONT_CreateEnvWithPath(const char *licDir, kont_env **p_env);
```

The reference defines `licDir` as the **directory of license files**. It is not a license filename or KONT installation root. The function creates a KONT environment and validates its license. A trailing path separator is not required by the documented contract; LP1 and LP2 passed absolute directory paths without one.

The header also declares:

```c
int KONT_CreateEnv(kont_env **p_env);
int KONT_GetLicenseMsg(kont_env *env, char *buff, int buffSize);
```

The API reference says `KONT_CreateEnv` creates an environment and validates a license, but does not state its default search order. That default behavior was tested separately from the explicit-directory API.

## Search locations

Installed source: `install.html`, “Setting Up License”, “Via HOME directory method”, and “Via environment variable method”.

- KONT names the two files `license.dat` and `license.key`; they belong together in one directory.
- The recommended user location is `$HOME/kont`; the folder name `kont` is case-sensitive and lowercase.
- KONT also documents an installation-local location beside the CLI or dynamic library.
- A customized directory is supported with `KONT_LICENSE_DIR` on macOS.
- The guide explicitly says that if both `$HOME/kont` and `KONT_LICENSE_DIR` contain license files, the HOME-folder pair is checked and used first.

For `KONT_CreateEnvWithPath`, the installed API page describes the supplied directory but does not promise that it suppresses other lookup locations. LP2's no-license control logged checks of the supplied directory, current working directory, helper binary directory, HOME location, and `KONT_LICENSE_DIR`. Two conflict tests further confirmed that an explicit path and `KONT_LICENSE_DIR` can each supply the candidate pair when the other is empty. This is supplementary search behavior, not evidence that the directories override one another.

## LP1 assessment

LP1's C harness passes `argv[1]` directly to `KONT_CreateEnvWithPath`; its recorded argument was the absolute LP1 `license/` directory, with no trailing separator. That matches the documented `licDir` contract. LP1 did not misuse a full file path or installation-root path. Its environment also set `KONT_LICENSE_DIR` to that same directory, so LP1 alone did not isolate the effect of the explicit argument from the environment variable. LP2 did isolate both inputs.

No documented symbolic-link behavior or current-working-directory requirement was found. LP2 used regular-file copies, absolute paths, and an isolated HOME. The same candidate path was never inferred from filename presence alone.
