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

The latest full measured snapshot is on branch `feat/emulate-startup` based on
`main` `9eeb668` (2026-12-31). It includes native zsh startup files, sh/ksh
emulation startup and option letters, stage-4 prompt/multibyte/history work,
the stage-6 `V`-module corpus, the standalone
[`completion`](completion/README.md) package, `lineedit` v2, and the build cache
at `/mnt/remote-cache/blood-cache`. See [`docs/parity.md`](docs/parity.md) for
the historical record.

| Gate | Command | Result |
| --- | --- | --- |
| Type/ownership check | `blood check` | ok |
| Blood unit/integration tests | `blood test` | **424 passed**, 0 failed/refused |
| Differential corpus | `tools/oracle.py` | **137/137** pass (0 fail, 0 skipped, 2 historical exclusion tags still pass, `gate_failures=0`) |
| Mandatory extracted ztst (`A03/A04/A06/A07`) | `tools/ztst_candidate_report.py` | **209/209** pass |
| Next-stage extracted ztst (`B03/C01/C02/C04/D08/D09`) | `tools/ztst_candidate_report.py --cases-dir tests/ztst_cases_next` | **300/300** pass |
| `A01/A02/A05` grammar/alias/execution extracted ztst | `tools/ztst_candidate_report.py --cases-dir tests/ztst_cases_a01_a05` | **163/163** pass (timeout 5) |
| Stage 3 extracted ztst (`B01`/`B02`/`B04`-`B13`, `D02`-`D06`, `E01`, `E03`) | `tools/ztst_matrix_stage3.py validate` | **510/667** pass (timeout 5) |
| Stage 4 extracted ztst (`C03`, `C05`, `D01`, `D07`, `E02`, `W01`) | `tools/ztst_matrix_stage4.py validate` | **166/166** pass (timeout 5) |
| Stage 5 extracted ztst (`A09`, `Z01`-`Z03`) | `tools/ztst_matrix_stage5.py validate` | **23/23** pass (14 `W02`/`W03` job-control blocks excluded) |
| Stage 6 `V` modules / `P01` | `tools/ztst_matrix_stage6.py validate` | **2/278** candidate pass at timeout 3, determinism 278/278 (14 exclusions) |

Every extracted case set is also oracle-validated against `/usr/bin/zsh`
5.9.3: 209/209, 300/300, 163/163, 667/667, 166/166, 23/23, and 278/278 for
stage 6. Per-case results, feature tags, and exclusions are in
[`docs/ztst/`](docs/ztst/) and the historical record in
[`docs/parity.md`](docs/parity.md).

**This is not yet a full daily-driver zsh replacement.** Non-interactive core
behaviour is strong on the locked corpora, and an interactive REPL backed by the
[`lineedit`](lineedit/README.md) package is available on a TTY. Still
incomplete: remaining stage 3 ztst clusters, stage-6 module candidate parity,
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
export BLOOD_CACHE_DIR=/mnt/remote-cache/blood-cache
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
`-c CMD [NAME [ARG ...]]`, `-s`, `-`, `--`, `-f`/`--no-rcs`,
`-d`/`--no-globalrcs`, `-l`/`--login`, `-i`, `-n`/`--noexec`, `-o`/`+o`,
short clusters such as `-fi`, `-fl`, and `-lic`, and the usual
`-e`/`-u`/`-x`/`-v`/`-g` flags. Long forms such as `--verbose`, `--xtrace`,
and `--interactive` map to option names; `--emulate MODE` remains a leading
reset. A login shell is also selected when `argv[0]` starts with `-`
(`exec -a -zsh ...`), with `$0` keeping that name. If no `-c` or script is
given, a pipe is read line-buffered as a script without prompts.

Startup files follow zsh 5.9.3 order for native zsh emulation:

1. `/etc/zsh/zshenv` (or `/etc/zshenv` when `/etc/zsh` is absent) is always
   sourced while commands execute, even with `-f` or `-d`.
2. `$ZDOTDIR/.zshenv` (ZDOTDIR defaults to HOME when unset); `-f` skips it.
3. Login shells (`-l`/`--login` or dash-prefixed `argv[0]`): global
   `zprofile`, then `$ZDOTDIR/.zprofile`.
4. Interactive shells: global `zshrc`, then `$ZDOTDIR/.zshrc`.
5. Login shells: global `zlogin`, then `$ZDOTDIR/.zlogin`.
6. Interactive login shells on exit: `$ZDOTDIR/.zlogout`, then global
   `zlogout`.

`-d`/`--no-globalrcs` suppresses only the global profile/rc/login/logout files,
while `-f`/`--no-rcs` clears RCS and skips every rc file except global
`zshenv`. RCS/GLOBAL_RCS are re-checked before each file, so a startup file can
disable later ones. `-n`/`--noexec` parses but does not execute commands or
startup files. Missing files are ignored. Calls to `.zlogout` run before the
`EXIT` trap for login interactive shells.

When the shell is invoked in sh or ksh emulation (`argv[0]` such as `sh`,
`-sh`, `ksh`, `/bin/sh`, or a leading `--emulate sh|ksh`), zsh 5.9.3's Bourne
startup branch applies instead:

1. Login shells source `/etc/profile`, then `$HOME/.profile` (`ZDOTDIR` is
   ignored in this mode). Interactive shells source `$ENV` after parameter,
   arithmetic, and command substitution expansion; `$ENV` is not tilde-expanded
   or globbed. A privileged shell uses `/etc/suid_profile` instead of the user
   profile/`$ENV`.
2. Interactive login shells source `$HOME/.zlogout` on exit (then the global
   zlogout when RCS/GLOBAL_RCS permit).
3. Bourne option letters apply: `-f` means noglob (`GLOB` off), not `-RCS`;
   `-d` and `-g` are rejected as `bad option`; `-l`, `-i`, `-n`, `-u`, `-e`,
   `-x`, `-v`, and the other ksh letters keep their Bourne meanings. `$-`
   reports the Bourne flag letters. The sh/ksh startup branch itself is not
   gated by RCS/GLOBAL_RCS, matching zsh, and native zsh startup is unchanged.

`$0` keeps the invocation name for `sh`/`-sh`/`ksh`/`--emulate`, and `ZSH_NAME`
reports the shell basename (`sh`, `ksh`, `bash`, etc.). `--emulate sh` leaves
the default `$0` as `zsh` just like `/usr/bin/zsh` invoked as `zsh`.

### Interactive REPL

```sh
out/zsh-blood            # interactive REPL on a TTY
out/zsh-blood -f         # interactive, skip startup files
out/zsh-blood -fi        # interactive from a pipe (-i), skip startup files
```

On a TTY the REPL uses `lineedit` raw-mode line editing:

- Arrow keys, Home/End, Delete, backspace, Ctrl-U/K/W/L, Ctrl-L clear screen;
  Alt/Meta word movement and kill, Ctrl-Y/Alt-Y kill ring, Ctrl-T transpose,
  Ctrl-V quoted insert, Insert overwrite mode.
- Ctrl-R reverse incremental history search with Ctrl-G cancel; bracketed
  paste is inserted literally.
- Up/Down history, loaded from `$HOME/.zsh_history` at start, autosaved after
  commands, and saved at exit (extended format `: 0:0;<command>`).
- Basic Tab completion of files/directories in the launch directory. The
  standalone [`completion`](completion/README.md) package is not wired in yet.
- Ctrl-C cancels the current line or continuation buffer and sets status 130;
  Ctrl-D exits with the last status.
- One `core.Env` persists across commands (variables, status, cwd, functions).
- Prompt from `PS1` (default `zsh-blood% `) supporting `%#`, `%~`, `%?`, `%n`,
  `%m`, `%d`, `%/`, `%%`; continuation prompt is `> ` for unclosed quotes,
  braces, `if`/`while` blocks, and trailing `|`, `|&`, `&&`, `||`, or `\`.
- Sources startup files in zsh order (global/user `zshenv`, login `zprofile`,
  interactive `zshrc`, login `zlogin`; user then global `zlogout` on exit),
  respecting `-f`/`--no-rcs`, `-d`/`--no-globalrcs`, and `-l`/`--login`.
  Missing files are ignored; startup parse/execution errors warn without
  aborting the REPL.
- Syntax/runtime errors print to stderr and keep the REPL alive. `exit N` and
  EOF return the last status.

Piped `-i` input uses a cooked line reader with no editing, history reload, or
multiline redraw. Interactive work is tracked in [`PLAN.md`](PLAN.md).

## Test corpus matrix

The ztst cases are standalone scripts extracted from the upstream zsh 5.9.3
`Test/*.ztst` files, each with a `.expected.json` sidecar captured from
`/usr/bin/zsh`. The upstream `Test/` tree is not vendored.

| Directory | Upstream sources | Cases | Oracle self-check | Candidate (measured or noted) | Notes |
| --- | --- | ---: | --- | --- | --- |
| `tests/corpus/basic/` | project differential corpus | 137 | 137/137 | **137/137** | 2 excluded flake guards (`time_sh`, `bg_job`) still pass |
| `tests/fuzz/` | 57 expansion/parsing seed scripts | 57 | run via `fuzz_diff.py` | part of fuzz harness | plus generated cases (`--count`) |
| `tests/ztst_cases/` | `A03` 11, `A04` 78, `A06` 103, `A07` 17 | 209 | 209/209 | **209/209** | mandatory v0.1 slice |
| `tests/ztst_cases_next/` | `B03` 66, `C01` 73, `C02` 55, `C04` 52, `D08` 26, `D09` 28 | 300 | 300/300 | **300/300** | 4 excluded (`zsh/stat`, `zsh/regex`) |
| `tests/ztst_cases_a01_a05/` | `A01` 108, `A02` 16, `A05` 39 | 163 | 163/163 | **163/163** | 3 excluded (TIMEFMT timing, interactive `fc`) |
| `tests/ztst_cases_stage3/` | `B01`, `B02`, `B04`-`B13`, `D02`-`D06`, `E01`, `E03` | 667 | 667/667 | **508/667** (`dda4410` merge results) | 9 excluded; in progress (501/667 at `c41a544`) |
| `tests/ztst_cases_stage4/` | `C03` 74, `C05` 8, `D01` 13, `D07` 50, `E02` 14, `W01` 7 | 166 | 166/166 | **166/166** (`dda4410` merge results) | 6 excluded (111/166 at `c41a544`) |
| `tests/ztst_cases_stage5/` | `A09` 2, `Z01` 3, `Z02` 6, `Z03` 12 | 23 | 23/23 | **23/23** | 14 `W02`/`W03` job-control blocks excluded |
| `tests/ztst_cases_stage6/` | `V01`-`V14` modules, `P01` exclusions | 278 | 278/278 | not recorded yet | 14 exclusions; oracle validation and determinism 278/278 at `a6b3fc9` |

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
python3 tools/ztst_matrix_stage6.py validate --shell "$PWD/out/zsh-blood" --timeout 10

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
python3 tools/ztst_matrix_stage6.py validate --shell /usr/bin/zsh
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

- **Parity is partial and measured per corpus.** Stage 3 (508/667 recorded on
  `dda4410` merge results; 501/667 at `c41a544`) is still being completed.
  Stage 4 follow-up landed with 166/166 recorded on `dda4410` merge results,
  and stage 6 extracted 278 oracle-validated `V`-module cases without recorded
  candidate parity yet; the `W02`/`W03` job-control blocks are excluded.
  Passing the extracted suites is not a claim of full zsh 5.9.3 compatibility;
  see [`docs/parity.md`](docs/parity.md) and the generated matrix exclusions.
- **Interactive editing is not full ZLE.** `lineedit` now covers Alt/Meta word
  movement, kill ring, transpose, quoted insert, overwrite mode, reverse history
  search, bracketed paste, Unicode display width and horizontal scrolling.
  Missing: bindkey/keymap support, syntax highlighting, multiline editing,
  quote-aware word boundaries and completion escaping, menu/multi-column
  completion, mouse support, full `fc`/history expansion, history timestamps and
  duplicate suppression, and full Unicode width/grapheme handling. The
  standalone [`completion`](completion/README.md) package is not wired into the
  REPL yet; Tab completion still lists files/directories in the launch
  directory, not a logical `PWD` tracked after `cd`.
- **Prompt support is broad but not complete.** Prompt expansion in
  `exec/src/prompt.blood` covers `print -P`, `PS4`, `${(%)...}`, prompt paths
  and named directories; not every zsh prompt escape, truncation or conditional
  form is guaranteed.
- **Job control and modules are incomplete.** Basic background child shells,
  traps, `kill`, and `wait` have landed, but full interactive job control
  (process groups, `fg`/`bg`/`jobs`, terminal ownership) and `W02`/`W03` job
  parameters are not at parity. `zmodload` and loadable zsh modules (`zpty`,
  `pcre`, `datetime`, `zsh/stat`, `zsh/regex`, ...) are not implemented; the
  stage-6 `V`-module corpus is extracted and oracle-validated but candidate
  parity against zsh-blood is not recorded yet, and `A09` zwc plus
  `Z01`-`Z03` helpers are covered by stage 5.
- **Startup files and emulation are partial.** Native zsh global/user
  `zshenv`/`zprofile`/`zshrc`/`zlogin`/`zlogout` ordering, `ZDOTDIR`, `-f`,
  `-d`, `-l`, `-n`, interactive login logout, and the sh/ksh `/etc/profile` +
  `.profile` + `$ENV` startup/logout branch with Bourne option letters and
  `$-` are implemented. Still missing: zwc precompiled startup files and the
  `zsh/newuser` module, plus full sh/ksh/POSIX emulation edge cases, locale/
  multibyte edge cases, and complete signal/job semantics. Global config uses
  `/etc/zsh` when present, else `/etc`; sh/ksh uses `/etc/profile` and
  `/etc/suid_profile`. Tests inject temporary etc directories for the global
  profile paths and do not modify host `/etc`; PTY login cases also exercise
  the host `/etc/profile` alongside temporary `HOME` fixtures.
- **Drop-in caveats.** Treat this as an actively developed parity project, not
  a certified drop-in replacement for `/usr/bin/zsh`. Command failures outside
  the tested corpora may differ in wording, status, or unsupported features.

## Layout

- `core/` - AST and shell state
- `syntax/` - lexer and parser
- `expand/` - word/arithmetic/glob/brace expansion
- `exec/` - execution engine, builtins, traps, xtrace, and prompt expansion
- `lineedit/` - interactive line editor, history, and Tab completion
- `completion/` - standalone compsys-style completion package (not yet in the workspace)
- `app/` - CLI entry point, startup files, REPL, and history expansion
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
