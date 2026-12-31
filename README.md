# zsh-blood

A Blood-language shell aiming for behavioural parity with **zsh 5.9.3**.

- License: MIT (see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE))
- Toolchain: Blood 0.0.26
- Reference oracle: system `zsh 5.9.3` (`/usr/bin/zsh`; `zsh-source/` is a
  read-only local reference checkout and is not vendored in this repository)
- No clean-room guarantee or audit is claimed. The implementation was developed
  against zsh behaviour, documentation, and its test suite; no GPL-only zsh
  completion code is used.

## Status

Measured on `main` at commit `c41a544` (2026-12-31). Other branches contain
in-flight stage 3, stage 4, and stage 6 work; those results are not included
until they are merged into `main`.

| Gate | Command | Result on `main` `c41a544` |
| --- | --- | --- |
| Type/ownership check | `blood check` | ok |
| Blood unit/integration tests | `blood test` | **384 passed**, 0 failed/refused |
| Differential corpus | `tools/oracle.py` | **137/137** pass (0 fail, 0 skipped, 2 historical exclusion tags still pass, `gate_failures=0`) |
| Mandatory extracted ztst (`A03/A04/A06/A07`) | `tools/ztst_candidate_report.py` | **209/209** pass |
| Next-stage extracted ztst (`B03/C01/C02/C04/D08/D09`) | `tools/ztst_candidate_report.py --cases-dir tests/ztst_cases_next` | **300/300** pass |
| `A01/A02/A05` grammar/alias/execution extracted ztst | `tools/ztst_candidate_report.py --cases-dir tests/ztst_cases_a01_a05` | **163/163** pass |
| Stage 3 extracted ztst (`B01`/`B02`/`B04`-`B13`, `D02`-`D06`, `E01`, `E03`) | `tools/ztst_matrix_stage3.py validate` | **501/667** pass (in progress) |
| Stage 4 extracted ztst (`C03`, `C05`, `D01`, `D07`, `E02`, `W01`) | `tools/ztst_matrix_stage4.py validate` | **111/166** pass (in progress) |
| Stage 5 extracted ztst (`A09`, `Z01`-`Z03`) | `tools/ztst_matrix_stage5.py validate` | **23/23** pass (14 `W02`/`W03` job-control blocks excluded) |
| Stage 6 `V` modules | not extracted on `main` yet | extraction in progress on another branch |

Every extracted case set is also oracle-validated against `/usr/bin/zsh`
5.9.3: 209/209, 300/300, 163/163, 667/667, 166/166, and 23/23 respectively.
Per-case results, feature tags, and exclusions are in
[`docs/ztst/`](docs/ztst/) and the historical record in
[`docs/parity.md`](docs/parity.md).

**This is not yet a full daily-driver zsh replacement.** Non-interactive core
behaviour is strong on the locked corpora, and an interactive REPL backed by the
[`lineedit`](lineedit/README.md) package is available on a TTY. Still
incomplete: remaining stage 3 and stage 4 ztst clusters, stage 6 `V` modules,
the full `W`/`X`/`Y` history, job-control, ZLE, and completion suites, full
sh/ksh/POSIX emulation and startup-file semantics, and broad multibyte/locale
behaviour. See [`Limitations`](#limitations) and [`PLAN.md`](PLAN.md).

## Quick start

Prerequisites on Linux:

- Blood 0.0.26, installed under `~/.blood/toolchains/v0.0.26`
- `clang` and `lld` (Blood 0.0.26 lowers to LLVM IR and links with `ld.lld`)
- Python 3 (stdlib only) for the test harnesses
- `zsh` 5.9.3 at `/usr/bin/zsh` as the differential oracle

Build and run:

```sh
export PATH="$HOME/.blood/toolchains/v0.0.26:$PATH"
blood check
blood test
blood build app.main --release -o out/zsh-blood
out/zsh-blood --version
```

On the shared development host, serialize Blood commands with the build lock
and low priority and keep caches under `/var/cache/zstd5/`:

```sh
export PATH="$HOME/.blood/toolchains/v0.0.26:$PATH"
export BLOOD_CACHE_DIR=/var/cache/zstd5/zsh-blood-cache
flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3 \
  env BLOOD_JOBS=1 blood build app.main --release -o out/zsh-blood
```

A [`Makefile`](Makefile) wraps the common commands (`make check`, `make test`,
`make build`, `make oracle`, `make oracle-full`, `make ztst`, `make selfcheck`,
`make parity`).

## Usage

### Non-interactive

```sh
out/zsh-blood -c 'echo hello'
out/zsh-blood -c 'print $1' name 'arg one' 'arg two'
out/zsh-blood script.zsh arg1 arg2
printf 'echo from stdin\n' | out/zsh-blood
out/zsh-blood -s arg1 arg2 < script.zsh
out/zsh-blood - <<'EOF'
echo stdin script
EOF
out/zsh-blood --version
out/zsh-blood --help
```

Option processing stops at the first script operand. Supported options include
`-c CMD [NAME [ARG ...]]`, `-s`, `-`, `--`, `-f`/`--no-rcs`, `-i`, `-o`/`+o`,
short clusters such as `-fi`, and the usual `-e`/`-u`/`-x`/`-v`/`-n` flags.
If no `-c` or script is given, a pipe is read line-buffered as a script without
prompts.

### Interactive REPL

```sh
out/zsh-blood            # interactive REPL on a TTY
out/zsh-blood -f         # interactive, skip startup files
out/zsh-blood -fi        # interactive from a pipe (-i), skip startup files
```

On a TTY the REPL uses `lineedit` raw-mode line editing:

- Arrow keys, Home/End, Delete, backspace, Ctrl-U/K/W/L, Ctrl-L clear screen.
- Up/Down history, loaded from `$HOME/.zsh_history` at start, autosaved after
  commands, and saved at exit (extended format `: 0:0;<command>`).
- Basic Tab completion of files/directories in the launch directory.
- Ctrl-C cancels the current line or continuation buffer and sets status 130;
  Ctrl-D exits with the last status.
- One `core.Env` persists across commands (variables, status, cwd, functions).
- Prompt from `PS1` (default `zsh-blood% `) supporting `%#`, `%~`, `%?`, `%n`,
  `%m`, `%d`, `%/`, `%%`; continuation prompt is `> ` for unclosed quotes,
  braces, `if`/`while` blocks, and trailing `|`, `|&`, `&&`, `||`, or `\`.
- Sources `$ZDOTDIR/.zshenv` then `$ZDOTDIR/.zshrc` (`ZDOTDIR` defaults to
  `$HOME`) unless `-f`/`--no-rcs` is given. Missing files are ignored;
  startup parse/execution errors warn without aborting the REPL.
- Syntax/runtime errors print to stderr and keep the REPL alive. `exit N` and
  EOF return the last status.

Piped `-i` input uses a cooked line reader with no editing, history reload, or
multiline redraw. Interactive work is tracked in [`PLAN.md`](PLAN.md).

## Test corpus matrix

The ztst cases are standalone scripts extracted from the upstream zsh 5.9.3
`Test/*.ztst` files, each with a `.expected.json` sidecar captured from
`/usr/bin/zsh`. The upstream `Test/` tree is not vendored.

| Directory | Upstream sources | Cases | Oracle self-check | Candidate on `main` `c41a544` | Notes |
| --- | --- | ---: | --- | --- | --- |
| `tests/corpus/basic/` | project differential corpus | 137 | 137/137 | **137/137** | 2 excluded flake guards (`time_sh`, `bg_job`) still pass |
| `tests/fuzz/` | 57 expansion/parsing seed scripts | 57 | run via `fuzz_diff.py` | part of fuzz harness | plus generated cases (`--count`) |
| `tests/ztst_cases/` | `A03` 11, `A04` 78, `A06` 103, `A07` 17 | 209 | 209/209 | **209/209** | mandatory v0.1 slice |
| `tests/ztst_cases_next/` | `B03` 66, `C01` 73, `C02` 55, `C04` 52, `D08` 26, `D09` 28 | 300 | 300/300 | **300/300** | 4 excluded (`zsh/stat`, `zsh/regex`) |
| `tests/ztst_cases_a01_a05/` | `A01` 108, `A02` 16, `A05` 39 | 163 | 163/163 | **163/163** | 3 excluded (TIMEFMT timing, interactive `fc`) |
| `tests/ztst_cases_stage3/` | `B01`, `B02`, `B04`-`B13`, `D02`-`D06`, `E01`, `E03` | 667 | 667/667 | **501/667** | 9 excluded; in progress |
| `tests/ztst_cases_stage4/` | `C03` 74, `C05` 8, `D01` 13, `D07` 50, `E02` 14, `W01` 7 | 166 | 166/166 | **111/166** | 6 excluded; in progress |
| `tests/ztst_cases_stage5/` | `A09` 2, `Z01` 3, `Z02` 6, `Z03` 12 | 23 | 23/23 | **23/23** | 14 `W02`/`W03` job-control blocks excluded |
| stage 6 (`V` modules) | not on `main` yet | - | - | - | extraction in progress off `main` |

See each directory's `README.md` for extraction/regeneration details, and
[`docs/ztst/matrix-stage3.md`](docs/ztst/matrix-stage3.md),
[`docs/ztst/matrix-stage4.md`](docs/ztst/matrix-stage4.md),
[`docs/ztst/matrix-stage5.md`](docs/ztst/matrix-stage5.md) for exact excluded
IDs and reasons.

## Verify

Reproducible commands from the repository root (after building
`out/zsh-blood`):

```sh
# Type check, Blood tests, and release build
blood check
blood test
blood build app.main --release -o out/zsh-blood

# Differential corpus against system zsh 5.9.3
python3 tools/oracle.py --shell out/zsh-blood --oracle /usr/bin/zsh --timeout 2
python3 tools/oracle.py --shell out/zsh-blood --quick

# Extracted ztst sets
python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --timeout 2
python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" \
  --cases-dir tests/ztst_cases_next --timeout 2
python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" \
  --cases-dir tests/ztst_cases_a01_a05 --timeout 10
python3 tools/ztst_matrix_stage3.py validate --shell "$PWD/out/zsh-blood" --timeout 10
python3 tools/ztst_matrix_stage4.py validate --shell "$PWD/out/zsh-blood" --timeout 10
python3 tools/ztst_matrix_stage5.py validate --shell "$PWD/out/zsh-blood" --timeout 10

# REPL / lineedit PTY smoke
python3 app/tests/pty_smoke.py out/zsh-blood

# Reporter self-test
python3 tools/ztst_candidate_report.py --self-test

# Harness oracle self-checks (must be green before trusting candidate numbers)
python3 tools/oracle.py --shell /usr/bin/zsh --oracle /usr/bin/zsh
python3 tools/ztst_matrix.py validate --shell /usr/bin/zsh
python3 tools/ztst_matrix_next.py validate --shell /usr/bin/zsh
python3 tools/ztst_matrix_a01_a05.py validate --shell /usr/bin/zsh
python3 tools/ztst_matrix_stage3.py validate --shell /usr/bin/zsh
python3 tools/ztst_matrix_stage4.py validate --shell /usr/bin/zsh
python3 tools/ztst_matrix_stage5.py validate --shell /usr/bin/zsh
```

The upstream ztst adapter needs a zsh 5.9.3 source tree (not vendored):

```sh
export ZSH_SOURCE_DIR=/path/to/zsh-5.9.3
python3 tools/ztst.py --candidate "$PWD/out/zsh-blood" \
  --files A03,A04,A06,A07 --timeout 120
tools/check.sh out/zsh-blood
```

Deterministic differential fuzzing:

```sh
python3 tools/fuzz_diff.py --candidate out/zsh-blood --oracle /usr/bin/zsh \
  --seeds-dir tests/fuzz --count 200 --seed 1
```

## Limitations

- **Parity is partial and measured per corpus.** Stage 3 (501/667) and stage 4
  (111/166) are still being completed, stage 6 `V` modules are not extracted on
  `main`, and the `W02`/`W03` job-control blocks are excluded. Passing the
  extracted suites is not a claim of full zsh 5.9.3 compatibility; see
  [`docs/parity.md`](docs/parity.md) and the generated matrix exclusions.
- **Interactive editing is not full ZLE.** Missing: word movement beyond the
  current basic bindings, bindkey/keymap support, syntax highlighting, multiline
  editing, quote-aware word boundaries and completion escaping, `fc`/full
  history expansion, history timestamps and duplicate suppression, bracketed
  paste, mouse support, Alt/Meta sequences, and wide-character cursor-width
  handling. Completion currently lists the launch directory, not a logical
  `PWD` tracked after `cd`.
- **Prompt support is a subset** (`%#`, `%~`, `%?`, `%n`, `%m`, `%d`, `%/`,
  `%%`), not all zsh prompt escapes or truncation/conditional forms.
- **Job control and modules are incomplete.** Basic background jobs, traps,
  `kill`, and `wait` have landed, but full interactive job control (process
  groups, `fg`/`bg`/`jobs`, terminal ownership) and `W02`/`W03` job parameters
  are not at parity. `zmodload` and loadable zsh modules (`zpty`, `pcre`,
  `datetime`, `zsh/stat`, `zsh/regex`, ...) are not implemented; `A09` zwc and
  `Z01`-`Z03` helpers are covered by stage 5.
- **Startup files and emulation are partial.** The REPL sources only
  `$ZDOTDIR/.zshenv` and `$ZDOTDIR/.zshrc` (no login/logout profile files or
  global rc files). Full sh/ksh/POSIX emulation, locale/multibyte edge cases,
  and complete signal/job semantics remain roadmap work.
- **Drop-in caveats.** Treat this as an actively developed parity project, not
  a certified drop-in replacement for `/usr/bin/zsh`. Command failures outside
  the tested corpora may differ in wording, status, or unsupported features.

## Layout

- `core/` - AST and shell state
- `syntax/` - lexer and parser
- `expand/` - word/arithmetic/glob/brace expansion
- `exec/` - execution engine and builtins
- `lineedit/` - interactive line editor, history, and Tab completion
- `app/` - CLI entry point and REPL integration
- `tools/` - differential oracle, ztst extractor/reporter/matrix validators, fuzzer
- `tests/` - differential corpus, fuzz seeds, and extracted ztst corpora
- `docs/` - architecture, parity history, CI, process notes, reviews, generated matrices
- `launch/` - launch film, project source, fonts, and soundtrack
- `spikes/` - verified Blood process/redirection experiments

See [`PLAN.md`](PLAN.md) for the staged roadmap and stop conditions,
[`docs/parity.md`](docs/parity.md) for measured results and history,
[`docs/architecture.md`](docs/architecture.md) for package boundaries,
[`docs/ci.md`](docs/ci.md) for CI, and [`lineedit/README.md`](lineedit/README.md)
for the editor API.

## Launch video

[`launch/zsh-blood-launch.mp4`](launch/zsh-blood-launch.mp4) is a 20-second
1920x1080 60 fps H.264 + AAC editorial launch film with data cards, a test-tile
mosaic, terminal code, and a synthesized soundtrack. The Bloodshot project
source (`launch.json`, `make_project.py`, `gen_sound.py`), soundtrack, and
fonts (SIL Open Font License 1.1) are in [`launch/`](launch/README.md).
