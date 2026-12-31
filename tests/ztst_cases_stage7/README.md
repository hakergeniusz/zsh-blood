# Extracted ztst cases - stage 7 (interactive / PTY / ZLE / completion)

One standalone reproduction script per extracted upstream `Test/*.ztst`
block from the zsh 5.9.3 interactive/PTY suites, plus a
`<case>.expected.json` sidecar captured from the system oracle
`/usr/bin/zsh` 5.9.3.

**These files are generated. Do not edit them by hand.** Regenerate from
the read-only upstream checkout with:

```sh
python3 tools/ztst_matrix_stage7.py all
```

The upstream `Test/` directory is never copied into this repository and
never modified. Its default location is
`/home/hakergeniusz/Projects/zsh-blood/zsh-source/Test`; override with
`--ztst-dir` or `ZSH_SOURCE_DIR`.

## Counts

| File | Upstream blocks | Extracted + sidecars | Validated pass | Determinism pass | Excluded candidates |
| --- | ---: | ---: | ---: | ---: | ---: |
| W02 | 11 | 11 | 11/11 | 11/11 | 0 |
| W03 | 3 | 3 | 3/3 | 3/3 | 0 |
| X02 | 94 | 94 | 94/94 | 94/94 | 0 |
| X03 | 9 | 9 | 9/9 | 9/9 | 0 |
| X04 | 12 | 12 | 12/12 | 12/12 | 0 |
| Y01 | 30 | 30 | 30/30 | 30/30 | 0 |
| Y02 | 58 | 58 | 58/58 | 58/58 | 0 |
| Y03 | 97 | 97 | 97/97 | 97/97 | 0 |
| **Total** | **314** | **314** | **314/314** | **314/314** | **0** |

No blocks were excluded: every upstream block in the stage-7 slice
runs unattended and deterministically under `/usr/bin/zsh` 5.9.3.

## How a script stays self-contained

- Starts with `emulate -R zsh`, clears `LC_*` and exports `LANG=C`,
  matching upstream `Test/ztst.zsh`.
- Creates a private `mktemp -d` scratch tree with `zb-tree/Test` as
  `ZTST_testdir` and `zb-tree/Src/zsh` symlinked to
  `${ZB_ZSH:-/usr/bin/zsh}`; the `EXIT` trap tears down the PTY and
  removes the scratch directory.
- Replays the file's `%prep` section with output suppressed and embeds
  a self-contained `zsh/zpty` / `comptest`-compatible harness (bounded
  20s waits, `sleep 0.01` polling, clean temp files) for ZLE and
  completion suites. Upstream `comptest` is never sourced or vendored.
- Replays cross-block carried state from `tools/ztst_matrix_stage7.py`
  (`SETUP_BUILDERS`): prior persistent PTY bindings/options for `X02`,
  the `testmap` keymap for `X03#5`, prior persistent `comptesteval`
  state for `Y01`/`Y03`, and prior matcher/list variables for `Y02`.
- Embeds the upstream chunk verbatim (indentation/tabs and raw bytes
  preserved) and evaluates it in the ztst-like function stack
  (`zb_test` -> `zb_exec` -> anonymous function with `localloops`
  unset).
- Points `ZTST_fd` at `/dev/null` and `ZTST_srcdir` at the read-only
  upstream `Test/` directory.

## Validation

```sh
python3 tools/ztst_matrix_stage7.py validate --shell /usr/bin/zsh
```

Oracle self-check: **314/314 pass**
(0 fail); repeat-run determinism: **314/314 pass** (0 fail, repeat=2). Validation
normalizes only random sandbox/mktemp paths to `<SANDBOX>`, zsh
mktemp file suffixes to `<MKTEMP>`, `nosuchcommand<pid>` to
`nosuchcommand<PID>`, job/process ids to `<PID>`, and terminal CR bytes.
