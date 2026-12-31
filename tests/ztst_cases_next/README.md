# Extracted ztst cases - next stage (B03/C01/C02/C04/D08/D09)

One standalone reproduction script per extracted upstream `Test/*.ztst`
block from the zsh 5.9.3 reference suite, plus a `<case>.expected.json`
sidecar captured from the system oracle `/usr/bin/zsh` 5.9.3.

**These files are generated. Do not edit them by hand.** Regenerate from
the read-only upstream checkout with:

```sh
python3 tools/ztst_matrix_next.py all
```

The upstream `Test/` directory is never copied into this repository and
never modified. Its default location is
`/home/hakergeniusz/Projects/zsh-blood/zsh-source/Test`; override with
`--ztst-dir` or `ZSH_SOURCE_DIR`.

## Counts

| File | Upstream blocks | Extracted + sidecars | Excluded candidates |
| --- | ---: | ---: | ---: |
| B03 | 66 | 66 | 0 |
| C01 | 73 | 73 | 0 |
| C02 | 59 | 55 | 4 |
| C04 | 52 | 52 | 0 |
| D08 | 26 | 26 | 0 |
| D09 | 28 | 28 | 0 |
| **Total** | **304** | **300** | **4** |

Excluded blocks are module-dependent (`C02cond` #21 `zsh/stat`, #48-#50
`zsh/regex`); exact IDs and reasons are in `docs/ztst/matrix-next.md`.

## How a script stays self-contained

- Starts with `emulate -R zsh` to match the harness option baseline.
- Creates a private `mktemp -d` scratch directory and `cd`s into it, with
  an `EXIT` trap that removes it.
- Replays the file's `%prep` section with output suppressed, and per-file
  harness setup (C02's private `config.h`/`ZTST_testdir`).
- Replays cross-block carried-state setup from `SETUP_OVERRIDES` in
  `tools/ztst_matrix_next.py` (for example C02's `link` symlink and
  C04's autoload function files).
- Embeds the upstream chunk verbatim (indentation/tabs preserved) and
  evaluates it in an anonymous function with `localloops` unset, like
  `Test/ztst.zsh`.
- Feeds `<` stdin directives from a file and rewrites
  `$ZTST_testdir/../Src/zsh` child-shell calls to
  `"${ZB_ZSH:-/usr/bin/zsh}"`.
- Points `ZTST_fd` at `/dev/null`, matching the upstream harness fd that
  is outside the compared chunk stdout/stderr.

## Validation

```sh
python3 tools/ztst_matrix_next.py validate --shell /usr/bin/zsh
```

Oracle self-check: **300/300 pass**
(0 fail). Validation normalizes only random
sandbox/mktemp paths to `<SANDBOX>`.
