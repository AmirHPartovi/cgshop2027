# Environment and Versions

## Repository identity and safety

- Repository/worktree: `/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling`
- Branch: `work/p2-r2-scaling`
- HEAD: `5385d94e285148b9dd28543946703342f5c55fda`
- Expected starting commit: `5385d94e285148b9dd28543946703342f5c55fda`
- The worktree was intentionally dirty with uncommitted P2-R2/P2-R3 work
  before P2-R4/P3-Q2. Those changes and their evidence were preserved.
- The original `main` worktree remains at the expected commit. The separate
  integration worktree on branch
  `amirhosseinpartovi06-blip-prompt-7-integration` was not modified.
- No stage, commit, push, branch switch, reset, rebase, or remote mutation was
  performed.

The exact worktree listing and final branch/HEAD check are in
`logs/environment-and-safety.log`.

## Toolchain

- OS: macOS 27.2.1 (build 26B131), arm64.
- System Python: 3.9.6.
- Focused bridge-test Python: 3.13.0.
- `cgshop2027-pyutils` distribution: 0.2.0; module version verified by the
  bridge test: 0.1.0.
- CMake: 4.5.1.
- Apple Clang: 17.0.0 (`clang-1700.6.3.2`).

## KONT probe environment

- KONT home: `/Applications/kont72`
- Library: `/Applications/kont72/lib/libkont.dylib`
- Executable directory: `/Applications/kont72/bin`
- License directory argument: `$HOME/kont`
- Header and loaded-library version: 7.2.4.

The exact KONT initialization output and resource observations are in
`logs/kont-native-init.log`.
