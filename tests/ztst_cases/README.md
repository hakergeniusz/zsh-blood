# Extracted ztst cases (A03 / A04 / A06 / A07)

One standalone reproduction script per upstream `Test/*.ztst` block from the
zsh 5.9.3 reference suite, plus a `<case>.expected.json` sidecar captured from
the system oracle `/usr/bin/zsh` 5.9.3.

**These files are generated. Do not edit them by hand.** Regenerate from the
read-only upstream checkout with:

```sh
python3 tools/ztst_matrix.py all
# or, step by step:
python3 tools/ztst_matrix.py extract
python3 tools/ztst_matrix.py capture
python3 tools/ztst_matrix.py validate --shell /usr/bin/zsh
python3 tools/ztst_matrix.py matrix
```

The upstream `Test/` directory is never copied into this repository and never
modified. Its default location is
`/home/hakergeniusz/Projects/zsh-blood/zsh-source/Test`; override with
`--ztst-dir` or `ZSH_SOURCE_DIR`.

## Naming

```text
<FILE>-<NN>-<slug>.sh
<FILE>-<NN>-<slug>.expected.json
```

- `FILE` is the upstream stem: `A03quoting`, `A04redirect`, `A06assign`,
  `A07control`.
- `NN` is the 1-based block order in the `.ztst` file (the same order
  `tools/ztst.py` enumerates).
- `slug` is the block description, slugified and truncated.

Counts: A03 = 11, A04 = 78, A06 = 103, A07 = 17, **209 cases total**.

## How a script stays self-contained

- Starts with `emulate -R zsh` to match the harness option baseline.
- Creates a private `mktemp -d` scratch directory and `cd`s into it, with an
  `EXIT` trap that removes it. Upstream `rm -f *` / `rm -rf ...` therefore only
  ever run inside that scratch dir, even when the script is launched directly.
- Replays the file's `%prep` section with its output suppressed (ztst discards
  prep output too).
- A small `SETUP_OVERRIDES` table in `tools/ztst_matrix.py` re-establishes
  cross-block state that ztst keeps in one long-lived shell (for example
  `foo=bar`, the `redir` file, the `redirfn` function, `rcquotes`). Each
  override is documented in `docs/ztst/matrix.md`.
- The upstream chunk is embedded verbatim (original indentation and tabs
  preserved, because heredoc delimiters depend on them) and evaluated inside an
  anonymous function with `localloops` unset, exactly like `Test/ztst.zsh`.
  This preserves `(eval):N` error locations and function-local `typeset`.
- The two `<` stdin directives are written to a file and redirected into the
  chunk.
- `$ZTST_testdir/../Src/zsh` child-shell invocations are rewritten to
  `"${ZB_ZSH:-/usr/bin/zsh}"`; the validator exports `ZB_ZSH` to the shell
  under test so child-shell blocks target that same shell.

## Sidecar format

```json
{
  "case_id": "...",
  "source": {"file": "A04redirect.ztst", "block": 21, "...": "..."},
  "ztst": {"status": "1", "flags": "", "stdout": ["..."], "stderr": ["..."],
           "stdin": [], "stdout_pattern": false, "stderr_pattern": true},
  "oracle": {"shell": "/usr/bin/zsh", "version": "zsh 5.9.3 ...",
             "exit": 1, "stdout": "...", "stderr": "...",
             "stdout_b64": "...", "stderr_b64": "..."}
}
```

`stdout_b64` / `stderr_b64` are the authoritative byte capture; the plain
strings are UTF-8 previews. `ztst` records the original upstream expectation
for traceability.

## Validating another shell

```sh
python3 tools/ztst_matrix.py validate --shell /abs/path/to/zsh-blood \
  --json docs/ztst/validation-candidate.json
```

The runner uses the same clean environment approach as `tools/oracle.py`
(fixed `PATH`, `HOME`/`ZDOTDIR`/`TMPDIR` in a fresh sandbox, `LC_ALL=C`,
`TZ=UTC`, no startup files) and compares exit code plus raw stdout/stderr
bytes to the committed sidecar. The current zsh self-check is **209/209
pass**; see `docs/ztst/matrix.md` for the per-block matrix and fidelity
results against the upstream `>`/`?` expectations.
