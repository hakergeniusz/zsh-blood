# Extracted ztst cases - stage 4 (traps, debug, prompt, multibyte, xtrace, history)

One standalone reproduction script per extracted upstream `Test/*.ztst`
block from the zsh 5.9.3 reference suite, plus a `<case>.expected.json`
sidecar captured from the system oracle `/usr/bin/zsh` 5.9.3.

**These files are generated. Do not edit them by hand.** Regenerate from
the read-only upstream checkout with:

```sh
python3 tools/ztst_matrix_stage4.py all
```

The upstream `Test/` directory is never copied into this repository and
never modified. Its default location is
`/home/hakergeniusz/Projects/zsh-blood/zsh-source/Test`; override with
`--ztst-dir` or `ZSH_SOURCE_DIR`.

## Counts

| File | Upstream blocks | Extracted + sidecars | Excluded candidates |
| --- | ---: | ---: | ---: |
| C03 | 75 | 74 | 1 |
| C05 | 8 | 8 | 0 |
| D01 | 15 | 13 | 2 |
| D07 | 53 | 50 | 3 |
| E02 | 14 | 14 | 0 |
| W01 | 7 | 7 | 0 |
| **Total** | **172** | **166** | **6** |

Excluded blocks are interactive, module-dependent or upstream-unsupported
tests; exact IDs and reasons are in `docs/ztst/matrix-stage4.md`.

## How a script stays self-contained

- Starts with `emulate -R zsh` to match the harness option baseline.
- Creates a private `mktemp -d` scratch directory and `cd`s into it, with
  an `EXIT` trap (inline, no helper function) that removes it and the
  temporary stdin file.
- Replays the file's `%prep` section with output suppressed, and per-file
  harness setup (`D07multibyte`'s C-locale baseline, exported `LANG` and
  `ZTST_find_UTF8` helper).
- Replays cross-block carried-state setup from `SETUP_OVERRIDES` in
  `tools/ztst_matrix_stage4.py`.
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
python3 tools/ztst_matrix_stage4.py validate --shell /usr/bin/zsh
```

Oracle self-check: **166/166 pass**
(0 fail). Validation normalizes only random
sandbox/mktemp paths to `<SANDBOX>`, zsh mktemp file suffixes
(`tmpXXXXXX`/`exitXXXXXX`) to `<MKTEMP>`, and
`nosuchcommand<pid>` to `nosuchcommand<PID>`.
