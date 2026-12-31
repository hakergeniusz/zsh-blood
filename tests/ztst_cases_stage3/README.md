# Extracted ztst cases - stage 3 (B-suite builtins + D-suite basics)

One standalone reproduction script per extracted upstream `Test/*.ztst`
block from the zsh 5.9.3 reference suite, plus a `<case>.expected.json`
sidecar captured from the system oracle `/usr/bin/zsh` 5.9.3.

**These files are generated. Do not edit them by hand.** Regenerate from
the read-only upstream checkout with:

```sh
python3 tools/ztst_matrix_stage3.py all
```

The upstream `Test/` directory is never copied into this repository and
never modified. Its default location is
`/home/hakergeniusz/Projects/zsh-blood/zsh-source/Test`; override with
`--ztst-dir` or `ZSH_SOURCE_DIR`.

## Counts

| File | Upstream blocks | Extracted + sidecars | Excluded candidates |
| --- | ---: | ---: | ---: |
| B01 | 6 | 6 | 0 |
| B02 | 79 | 79 | 0 |
| B04 | 16 | 16 | 0 |
| B05 | 4 | 4 | 0 |
| B06 | 4 | 1 | 3 |
| B07 | 20 | 20 | 0 |
| B08 | 2 | 2 | 0 |
| B09 | 10 | 10 | 0 |
| B10 | 20 | 20 | 0 |
| B11 | 8 | 6 | 2 |
| B12 | 2 | 0 | 2 |
| B13 | 3 | 3 | 0 |
| D02 | 74 | 74 | 0 |
| D03 | 20 | 20 | 0 |
| D04 | 243 | 242 | 1 |
| D05 | 20 | 20 | 0 |
| D06 | 37 | 37 | 0 |
| E01 | 94 | 93 | 1 |
| E03 | 14 | 14 | 0 |
| **Total** | **676** | **667** | **9** |

Excluded blocks are interactive, module-dependent or pty tests; exact
IDs and reasons are in `docs/ztst/matrix-stage3.md`.

## How a script stays self-contained

- Starts with `emulate -R zsh` to match the harness option baseline.
- Creates a private `mktemp -d` scratch directory and `cd`s into it, with
  an `EXIT` trap (inline, no helper function) that removes it and the
  temporary stdin file.
- Replays the file's `%prep` section with output suppressed, and per-file
  harness setup (D03's private `config.h`/`ZTST_testdir`, D02's
  `ZTST_srcdir` for upstream `Misc/` glob fixtures).
- Replays cross-block carried-state setup from `SETUP_OVERRIDES` in
  `tools/ztst_matrix_stage3.py`.
- Embeds the upstream chunk verbatim (indentation/tabs and raw bytes
  preserved) and evaluates it in the ztst-like function stack
  (`zb_test` -> `zb_exec` -> anonymous function with `localloops`
  unset), like `Test/ztst.zsh`.
- Feeds `<` stdin directives from a file and rewrites
  `$ZTST_testdir/../Src/zsh` child-shell calls to
  `"${ZB_ZSH:-/usr/bin/zsh}"`.
- Points `ZTST_fd` at `/dev/null`, matching the upstream harness fd that
  is outside the compared chunk stdout/stderr.

## Validation

```sh
python3 tools/ztst_matrix_stage3.py validate --shell /usr/bin/zsh
```

Oracle self-check: **667/667 pass**
(0 fail). Validation normalizes only random
sandbox/mktemp paths to `<SANDBOX>`, zsh mktemp file suffixes
(`tmpXXXXXX`/`exitXXXXXX`) to `<MKTEMP>`, and
`nosuchcommand<pid>` to `nosuchcommand<PID>`.
