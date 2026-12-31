# Extracted ztst cases - A01 grammar / A02 alias / A05 execution

One standalone reproduction script per extracted upstream `Test/*.ztst`
block from the zsh 5.9.3 reference suite, plus a `<case>.expected.json`
sidecar captured from the system oracle `/usr/bin/zsh` 5.9.3.

**These files are generated. Do not edit them by hand.** Regenerate from
the read-only upstream checkout with:

```sh
python3 tools/ztst_matrix_a01_a05.py all
```

The upstream `Test/` directory is never copied into this repository and
never modified. Its default location is
`/home/hakergeniusz/Projects/zsh-blood/zsh-source/Test`; override with
`--ztst-dir` or `ZSH_SOURCE_DIR`.

## Counts

| File | Upstream blocks | Extracted + sidecars | Excluded candidates |
| --- | ---: | ---: | ---: |
| A01 | 109 | 108 | 1 |
| A02 | 18 | 16 | 2 |
| A05 | 39 | 39 | 0 |
| **Total** | **166** | **163** | **3** |

Excluded blocks: `A01#53` (nondeterministic TIMEFMT timing) and
`A02#8`, `A02#9` (interactive `zsh -fis`/`fc -l` history); exact IDs and
reasons are in `docs/ztst/matrix-a01-a05.md`.

## How a script stays self-contained

- Starts with `emulate -R zsh` to match the harness option baseline.
- Creates a private `mktemp -d` scratch directory and `cd`s into it, with
  an `EXIT` trap that removes it.
- Replays the file's `%prep` section with output suppressed, and
  per-file harness setup (`ZTST_testdir` pointing at the scratch root;
  A05's no-op `ZTST_hashmark`).
- Replays cross-block carried-state setup from `SETUP_OVERRIDES` in
  `tools/ztst_matrix_a01_a05.py` (`A05execution#8` alias carry-over).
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
python3 tools/ztst_matrix_a01_a05.py validate --shell /usr/bin/zsh
```

Oracle self-check: **163/163 pass**
(0 fail). Validation normalizes only random
sandbox/mktemp paths to `<SANDBOX>`.
