# Extracted ztst cases - stage 5 (zwc, is-at-least, zmathfunc, run-help, jobs, jobparameters)

One standalone reproduction script per extracted upstream `Test/*.ztst`
block from the zsh 5.9.3 reference suite, plus a `<case>.expected.json`
sidecar captured from the system oracle `/usr/bin/zsh` 5.9.3.

**These files are generated. Do not edit them by hand.** Regenerate from
the read-only upstream checkout with:

```sh
python3 tools/ztst_matrix_stage5.py all
```

The upstream `Test/` directory is never copied into this repository and
never modified. Its default location is
`/home/hakergeniusz/Projects/zsh-blood/zsh-source/Test`; override with
`--ztst-dir` or `ZSH_SOURCE_DIR`.

## Counts

| File | Upstream blocks | Extracted + sidecars | Excluded candidates |
| --- | ---: | ---: | ---: |
| A09 | 2 | 2 | 0 |
| Z01 | 3 | 3 | 0 |
| Z02 | 6 | 6 | 0 |
| Z03 | 12 | 12 | 0 |
| W02 | 11 | 0 | 11 |
| W03 | 3 | 0 | 3 |
| **Total** | **37** | **23** | **14** |

All 14 excluded blocks are `W02jobs`/`W03jobparameters` interactive
job-control tests that require `zsh/zpty`, a pseudo-terminal and
(for `W03`) `zsh/parameter`; exact IDs and reasons are in
`docs/ztst/matrix-stage5.md`.

## How a script stays self-contained

- Starts with `emulate -R zsh` to match the harness option baseline.
- Creates a private `mktemp -d` scratch directory and `cd`s into it, with
  an `EXIT` trap (inline, no helper function) that removes it and the
  temporary stdin file.
- Replays the file's `%prep` section with output suppressed (including
  `Z03run-help`'s `builtin`/`man` mocks and `run-help*` autoloads).
- Replays cross-block carried-state setup from `SETUP_OVERRIDES` in
  `tools/ztst_matrix_stage5.py` (`Z03` blocks #3/#5/#7/#9 reuse
  `BUFFER_STACK` from an earlier block in the same upstream file).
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
python3 tools/ztst_matrix_stage5.py validate --shell /usr/bin/zsh
```

Oracle self-check: **23/23 pass**
(0 fail). Validation normalizes only random
sandbox/mktemp paths to `<SANDBOX>`, zsh mktemp file suffixes
(`tmpXXXXXX`/`exitXXXXXX`) to `<MKTEMP>`, and
`nosuchcommand<pid>` to `nosuchcommand<PID>`.
