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
| Blood unit/integration tests | **322/322** pass |
| `blood check` | ok |

**This is not yet a full daily-driver zsh replacement.** A minimal interactive
REPL is now available: when stdin is a TTY (or `-i` is passed) it reads
commands line by line with a `PS1`-style prompt (supported escapes: `%#`,
`%~`, `%?`, `%n`, `%m`, `%d`, `%/`, `%%`), keeps one `core.Env` across
commands (variables, status, cwd, functions), continues unclosed quotes,
braces, `if`/`while` blocks and trailing pipes/`&&`/`||` on a `> ` prompt,
and sources `$ZDOTDIR/.zshenv` then `$ZDOTDIR/.zshrc` unless `-f`/`--no-rcs`
is given. Syntax/runtime errors print to stderr and keep the REPL alive;
`exit N` and EOF return the last status. ZLE line editing (arrow keys,
cursor movement), history, completion, job control, full prompt escape
coverage, and scripted interactive correction are still missing, as are zsh
modules, loadable builtins, and the remaining ztst categories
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
```

The ztst case sets under `tests/ztst_cases/` and `tests/ztst_cases_next/` are
extracted from the upstream zsh test suite and validated against real zsh
5.9.3.

## Layout

- `core/` - AST and shell state
- `syntax/` - lexer and parser
- `expand/` - word/arithmetic/glob/brace expansion
- `exec/` - execution engine and builtins
- `app/` - CLI entry point
- `tools/` - differential oracle, ztst extractor/reporter, fuzzer
- `docs/` - architecture, parity report, reviews, CI notes
- `spikes/` - verified Blood process/redirection experiments

See `PLAN.md` for the full staged parity roadmap.

## Launch video

`launch/zsh-blood-launch.mp4` - a 9-second 1080p60 Bloodshot film with kinetic
type, particles, glow, grain, and a synthesized soundtrack. The Bloodshot
project source, font notices, and render scripts are in `launch/`.
