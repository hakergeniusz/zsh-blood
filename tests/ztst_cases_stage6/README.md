# Extracted ztst cases - stage 6 (module / V-suite)

One standalone reproduction script per extracted upstream `Test/*.ztst`
block from the zsh 5.9.3 reference module/V-suite, plus a
`<case>.expected.json` sidecar captured from the system oracle
`/usr/bin/zsh` 5.9.3.

**These files are generated. Do not edit them by hand.** Regenerate from
the read-only upstream checkout with:

```sh
python3 tools/ztst_matrix_stage6.py all
```

The upstream `Test/` directory is never copied into this repository and
never modified. Its default location is
`/home/hakergeniusz/Projects/zsh-blood/zsh-source/Test`; override with
`--ztst-dir` or `ZSH_SOURCE_DIR`.

## Counts

| File | Upstream blocks | Extracted + sidecars | Validated pass | Determinism pass | Excluded candidates |
| --- | ---: | ---: | ---: | ---: | ---: |
| V01 | 40 | 40 | 40/40 | 40/40 | 0 |
| V02 | 61 | 61 | 61/61 | 61/61 | 0 |
| V03 | 11 | 11 | 11/11 | 11/11 | 0 |
| V04 | 24 | 24 | 24/24 | 24/24 | 0 |
| V05 | 23 | 23 | 23/23 | 23/23 | 0 |
| V06 | 5 | 5 | 5/5 | 5/5 | 0 |
| V07 | 12 | 12 | 12/12 | 12/12 | 0 |
| V08 | 2 | 2 | 2/2 | 2/2 | 0 |
| V09 | 16 | 15 | 15/15 | 15/15 | 1 |
| V10 | 25 | 24 | 24/24 | 24/24 | 1 |
| V11 | 29 | 29 | 29/29 | 29/29 | 0 |
| V12 | 14 | 14 | 14/14 | 14/14 | 0 |
| V13 | 6 | 6 | 6/6 | 6/6 | 0 |
| V14 | 16 | 12 | 12/12 | 12/12 | 4 |
| P01 | 8 | 0 | 0/0 | 0/0 | 8 |
| **Total** | **292** | **278** | **278/278** | **278/278** | **14** |

14 excluded blocks are documented with exact IDs and
reasons in `docs/ztst/matrix-stage6.md` (section 3):

- `missing-locale` (1): V09#3
- `needs-root` (8): P01#1, P01#2, P01#3, P01#4, P01#5, P01#6, P01#7, P01#8
- `nondeterministic-timing` (4): V14#3, V14#4, V14#5, V14#6
- `requires-shared-repo-state` (1): V10#24

## How a script stays self-contained

- Starts with `emulate -R zsh` to match the harness option baseline.
- Creates a private `mktemp -d` scratch directory and `cd`s into it, with
  an `EXIT` trap (inline, no helper function) that removes it and the
  temporary stdin file.
- Replays the file's `%prep` section with output suppressed (module
  loads, `V07` locale selection, `V13`/`V12` helpers, etc.).
- Replays cross-block carried-state setup from `SETUP_OVERRIDES` in
  `tools/ztst_matrix_stage6.py` (V01 module/autoload/alias state, V04
  datetime feature state, V05 zstyle definitions, V11 gdbm database
  contents, V03 `pi` from block 1).
- Replays per-file preludes from `FILE_PRELUDE`: V01 loads
  `zsh/parameter` and builds `zb_v01_mods` from the installed module
  tree; V06 symlinks `Modules` to the installed module tree for its
  child script's `module_path=(./Modules)`; V07 replicates
  `ztst.zsh`'s `LC_*` reset and `ZTST_find_UTF8`.
- Embeds the upstream chunk verbatim (indentation/tabs and raw bytes
  preserved) and evaluates it in the ztst-like function stack
  (`zb_test` -> `zb_exec` -> anonymous function with `localloops`
  unset), like `Test/ztst.zsh`.
- Feeds `<` stdin directives from a file and rewrites child-shell calls
  (`$ZTST_testdir/../Src/zsh`, `$ZTST_exe` and the `${ZTST_exe##...}`
  fallback) to `"${ZB_ZSH:-/usr/bin/zsh}"`.
- Points `ZTST_fd` at `/dev/null`, matching the upstream harness fd that
  is outside the compared chunk stdout/stderr.

## Validation

```sh
python3 tools/ztst_matrix_stage6.py validate --shell /usr/bin/zsh
```

Oracle self-check: **278/278 pass**
(0 fail); repeat-run determinism: **278/278 pass** (0 fail, repeat=2). Validation
normalizes only random sandbox/mktemp paths to `<SANDBOX>`, zsh
mktemp file suffixes (`tmpXXXXXX`/`exitXXXXXX`) to `<MKTEMP>`, and
`nosuchcommand<pid>` to `nosuchcommand<PID>`.
