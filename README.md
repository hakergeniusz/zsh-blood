# zsh-blood

A Blood-language shell aiming for parity with **zsh 5.9.3**.

- License: MIT (see `LICENSE` and `NOTICE`)
- Toolchain: Blood 0.0.26
- Reference oracle: system `zsh 5.9.3` (`zsh-source/` is a read-only reference checkout, not vendored)
- No clean-room guarantee is claimed: the implementation was developed against zsh behaviour, documentation, and its test suite

## Status

The first two parity milestones are green on main:

| Gate | Result |
| --- | --- |
| Differential corpus (`tools/oracle.py`) | **137/137** pass |
| Extracted mandatory ztst (`A03/A04/A06/A07`, `tools/ztst_candidate_report.py`) | **209/209** pass |
| Extracted next-stage ztst (`B03/C01/C02/C04/D08/D09`) | **300/300** pass |
| Blood unit/integration tests | **342/342** pass |
| `blood check` | ok |

**This is not yet a full daily-driver zsh replacement.** An interactive REPL
backed by the `lineedit` package is now available on a TTY: raw-mode line
editing (arrows, Home/End, Delete, backspace, Ctrl-U/K/W/L), Up/Down history
persisted at `$HOME/.zsh_history` (loaded at start, autosaved after commands
and at exit), and basic Tab completion of files/directories in the launch
directory. Ctrl-C cancels the current line or a continuation buffer and sets
status 130; Ctrl-D exits with the last status. The REPL keeps one `core.Env`
across commands (variables, status, cwd, functions), renders a `PS1`-style
prompt (`%#`, `%~`, `%?`, `%n`, `%m`, `%d`, `%/`, `%%`; default
`zsh-blood% `), continues unclosed quotes, braces, `if`/`while` blocks and
trailing pipes/`&&`/`||` on a `> ` prompt, and sources `$ZDOTDIR/.zshenv` then
`$ZDOTDIR/.zshrc` unless `-f`/`--no-rcs` is given. Syntax/runtime errors print
to stderr and keep the REPL alive; `exit N` and EOF return the last status.
Piped `-i` input uses a cooked line reader with no editing/history/multiline
redraw. Still missing: full ZLE features (word movement, quote-aware
completion, escaping, multiline editing, `fc`/history expansion, timestamps,
duplicate suppression), completion after `cd` (Tab lists the launch directory,
not the logical `PWD`), job control, full prompt escape coverage, zsh modules,
loadable builtins, and the remaining ztst categories
(`A01/A02/A05/A09`, `B01-B13`, `C03/C05`, `D01-D07`, `E*`, `V*`, `W*`, `X*`,
`Y*`, `Z*`); see the staged roadmap in `PLAN.md`.

## Build

```sh
export PATH="$HOME/.blood/toolchains/v0.0.26:$PATH"
blood check
blood build app.main --release -o out/zsh-blood
```

## Usage

```sh
out/zsh-blood -c 'echo hello'
out/zsh-blood script.zsh arg1 arg2
out/zsh-blood            # interactive REPL on a TTY
out/zsh-blood -fi        # force REPL from a pipe, skip startup files
```

## Verify

```sh
python3 tools/oracle.py --shell out/zsh-blood --timeout 2
python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --timeout 2
python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" \
  --cases-dir tests/ztst_cases_next --timeout 2
python3 app/tests/pty_smoke.py out/zsh-blood
```

The ztst case sets under `tests/ztst_cases/` and `tests/ztst_cases_next/` are
extracted from the upstream zsh test suite and validated against real zsh
5.9.3.

## Layout

- `core/` - AST and shell state
- `syntax/` - lexer and parser
- `expand/` - word/arithmetic/glob/brace expansion
- `exec/` - execution engine and builtins
- `lineedit/` - interactive line editor, history, and Tab completion
- `app/` - CLI entry point and REPL integration
- `tools/` - differential oracle, ztst extractor/reporter, fuzzer
- `docs/` - architecture, parity report, reviews, CI notes
- `spikes/` - verified Blood process/redirection experiments

See `PLAN.md` for the full staged parity roadmap.

## Launch video

`launch/zsh-blood-launch.mp4` - a 9-second 1080p60 Bloodshot film with kinetic
type, particles, glow, grain, and a synthesized soundtrack. The Bloodshot
project source, font notices, and render scripts are in `launch/`.
