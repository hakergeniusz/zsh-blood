# zsh-blood

[![CI](https://github.com/hakergeniusz/zsh-blood/actions/workflows/ci.yml/badge.svg)](https://github.com/hakergeniusz/zsh-blood/actions/workflows/ci.yml)

A Blood-language shell aiming for behavioural parity with **zsh 5.9.3**.

- License: MIT (see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE))
- Toolchain: Blood 0.0.26
- Reference oracle: system `zsh 5.9.3` (`/usr/bin/zsh`; `zsh-source/` is a
  read-only local reference checkout and is not vendored in this repository)
- No clean-room guarantee or audit is claimed. The implementation was developed
  against zsh behaviour, documentation, and its test suite; no GPL-only zsh
  completion code is used.

## Status

Measured on `main` `09c6d42` (2026-12-31; shell code identical to `35db9fa`
plus CI corpus coverage `03ad667`). `main` includes the stage-4
prompt/multibyte/history follow-up (`be5ba17`), the stage-6 `V`-module corpus
(`a6b3fc9`), the standalone [`completion`](completion/README.md) package
(`0423dab`), [`lineedit`](lineedit/README.md) v2 (`dda4410`), the build-cache
move to `/mnt/remote-cache/blood-cache` (`e466c34`), the docs/architecture
refresh (`109096a`), the zsh startup/CLI flow (`9eeb668`), the sh/ksh
emulation startup branch (`5b4edc0`), job control (`58dd7b4`), core zsh
modules (`c635ef8`), the stage-7 interactive and completion corpus
(`b5183fb`), completion integration into the REPL Tab completion with
quadratic candidate dedupe/sorting removed, interactive job-control polish
(`4e5d004`), the launch soundtrack replacement (`1a51237`), stage-3
typeset/parameter/option parity fixes (`9e5fb23`), the stage-3
glob/procsubst/POSIX cluster (`c9489ed`), fuzz-found robustness and parity
fixes with three new seeds (`0dd3f7a`), and the compsys-style completion
builtin layer (`2fc61fe`: `compinit`/`compdef`/`compadd`/`compset`, scripted
Tab completion driver, and `_files`/`_directories`/`_commands`/`_arguments`
fallbacks) wired to Tab and covered by `app/tests/pty_compsys.py`.

| Gate | Command | Result |
| --- | --- | --- |
| Type/ownership check | `blood check` | ok |
| Blood unit/integration tests | `blood test` | **584 passed**, 0 failed/refused (CI Blood job green; local run on the merged tree) |
| Differential corpus | `tools/oracle.py` | **137/137** pass (0 fail, 0 skipped, 2 historical exclusion tags still pass, `gate_failures=0`) |
| Mandatory extracted ztst (`A03/A04/A06/A07`) | `tools/ztst_candidate_report.py` | **209/209** pass |
| Next-stage extracted ztst (`B03/C01/C02/C04/D08/D09`) | `tools/ztst_candidate_report.py --cases-dir tests/ztst_cases_next` | **300/300** pass |
| `A01/A02/A05` grammar/alias/execution extracted ztst | `tools/ztst_candidate_report.py --cases-dir tests/ztst_cases_a01_a05` | **163/163** pass (timeout 5) |
| Stage 3 extracted ztst (`B01`/`B02`/`B04`-`B13`, `D02`-`D06`, `E01`, `E03`) | `tools/ztst_matrix_stage3.py validate --timeout 10` | **667/667** pass, 0 fail/missing |
| Stage 4 extracted ztst (`C03`, `C05`, `D01`, `D07`, `E02`, `W01`) | `tools/ztst_matrix_stage4.py validate` | **166/166** pass (timeout 5) |
| Stage 5 extracted ztst (`A09`, `Z01`-`Z03`) | `tools/ztst_matrix_stage5.py validate` | **23/23** pass (14 `W02`/`W03` job-control blocks excluded) |
| Stage 6 `V` modules / `P01` | `tools/ztst_matrix_stage6.py validate --timeout 5` | **92/278** candidate pass at timeout 5; 278 extracted cases, oracle 278/278 at `a6b3fc9` (14 exclusions); repeat-run determinism 275/278 at `35db9fa` |
| Stage 7 interactive/PTY corpus (`W02`/`W03`, `X02`-`X04`, `Y01`-`Y03`) | `tools/ztst_candidate_report.py --cases-dir tests/ztst_cases_stage7 --timeout 15 --jobs 8` | **0/314** candidate pass on `09c6d42` (blocked by missing `zsh/zpty`; per-file triage in [`docs/ztst/stage7-triage.md`](docs/ztst/stage7-triage.md)); corpus extracted and oracle-validated 314/314 |
| REPL PTY smoke + completion + compsys PTY | `app/tests/pty_smoke.py`, `app/tests/pty_completion.py`, `app/tests/pty_compsys.py` | **pass** (`PTY SMOKE OK`, `PTY COMPLETION OK`, `PTY COMPSYS OK`) |
| Job-control PTY + polish | `app/tests/pty_job_control.py`, `app/tests/pty_job_control_polish.py` | **pass** (`pty_job_control: OK`, `PTY JOB CONTROL POLISH OK`) |
| Interactive `read`/`fc` PTY + differential | `app/tests/pty_read_fc.py` | **pass** (`PTY READ/FC OK`) |
| Interactive REPL/history/startup PTY matrix | `app/tests/pty_interactive.py` | **pass** (`pty_interactive: OK`, 3x) |

Every extracted case set is also oracle-validated against `/usr/bin/zsh`
5.9.3: 209/209, 300/300, 163/163, 667/667, 166/166, 23/23, 278/278 for
stage 6, and 314/314 for stage 7. Per-case results, feature tags, and
exclusions are in [`docs/ztst/`](docs/ztst/) and the historical record in
[`docs/parity.md`](docs/parity.md).

**This is not yet a full daily-driver zsh replacement.** Non-interactive core
behaviour is strong on the locked corpora, stage 3 is complete at 667/667 extracted cases, and an interactive REPL backed by the
[`lineedit`](lineedit/README.md) package is available on a TTY. The
milestone 6 locale/emulation/startup/hardening matrix is green at 178/178
(including zwc startup files, dynamic `LC_ALL`/`LC_CTYPE`/`LANG` handling and
hidden internal shell state). Still
incomplete: stage-6 module candidate
parity (230/278), stage-7 interactive/PTY candidate parity (the current
`zsh/zpty` builtin is an in-process line-buffer stub rather than a real
kernel PTY child, so the ZLE/bindkey/compsys-driven stage-7 corpus is not
green yet), the full
`W`/`X`/`Y` history, job-control, ZLE, and compsys suites, remaining
sh/ksh/POSIX emulation edges, the `zsh/newuser` module, and broader
multibyte/locale behaviour beyond the audited matrix. Compsys builtins are
now on `main`, but they are a practical subset
rather than the full zsh completion system. See [`Limitations`](#limitations)
and [`PLAN.md`](PLAN.md).

Interactive monitor job control is implemented on a TTY: starting a background
job in interactive/monitor mode prints `[n] pid`; completion, stop and continue
notifications are printed at safe prompt boundaries; `jobs` supports
`-l/-p/-r/-s/-d/-n` (`-n` is a zsh-blood extension that zsh 5.9.3 rejects);
`fg`, `bg`, `disown` (`-h/-a/-r` are zsh-blood extensions), `wait` and `kill`
accept job specs (`%+`, `%-`, `%%`, `%n`, `%?str`, `%str`); and `$jobstates`,
`$jobtexts`, `$jobdirs`, `$pipestatus` and `$!` are maintained. Background
pipelines are tracked as one job with one process per stage in a shared
process group. Without both `INTERACTIVE` and `MONITOR`, `fg`/`bg` report
`no job control in this shell.` like zsh. Remaining job-control limits:
foreground commands do not get a terminal process-group handoff (so Ctrl-Z
for a foreground command is not implemented), notifications are checked at
command/prompt boundaries rather than asynchronously while a line is being
edited, and pipeline stage listings share one job status rather than
independent per-stage wait statuses.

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
and low priority, and keep the Blood cache on the remote cache path
(`/mnt/remote-cache/blood-cache`):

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
- Tab completion uses the [`completion`](completion/README.md) package:
  quote/escape-aware file and directory names (including spaces and special
  characters), `~`/`~/` via `HOME`, hidden entries only with a leading dot,
  trailing `/` for directories and a trailing space for unique files, PATH
  command-name completion in command position (including a list of PATH
  commands on an empty line), grouped ambiguous listings that leave the input
  line intact, and repeated-Tab menu cycling through ambiguous candidates.
  Completion tracks the logical `PWD` after `cd` and synced `PATH`/`HOME`.
- Compsys-style completion builtins (`exec/src/compsys.blood`): `compinit`
  (minimal, idempotent; accepts `-C`/`-i`/`-u`/`-d`, `-d` clears `compdef`
  registrations), `compdef` (define/alias/list/delete; bare `compdef` lists
  `command function` pairs, `compdef -d name...` deletes), `compadd` (options
  `-a`, `-d`, `-k`, `-f`, `-Q`, `-q`, `-S`, `-P`, `-p`, `-W`, `-M`, `-X`, `-J`,
  `-V`, `-o`, `-U`, `-O`, `-D`, `-A`, `-E`; adds candidates to the active Tab
  completion, errors with status 1 outside a completion function), and `compset`
  (zsh-style `-P`/`-p`/`-S`/`-s` test-and-strip on `PREFIX`/`SUFFIX` updating
  `IPREFIX`/`ISUFFIX`, plus zsh-blood state setters `-A`/`-g`/`-d`/`-M`).
  When a `compdef` function is registered for the command word (or the `_cmd`
  convention function exists), Tab invokes it in the shell, sets `words`,
  `CURRENT`, `PREFIX`, `SUFFIX`, `IPREFIX`, `ISUFFIX`, `curcontext` and
  `compstate`, collects `compadd` results, and feeds them through the normal
  listing/menu/quoting path. Builtin fallbacks `_files`, `_directories`,
  `_commands`, `_path_files` and a practical `_arguments` subset resolve file,
  directory, PATH and option-spec candidates without loading the GPL zsh
  completion library. Default path/command completion remains in use when no
  compsys layer is armed (`compinit` not run and no `compdef` entries).
- Ctrl-C cancels the current line or continuation buffer and sets status 130;
  Ctrl-D exits with the last status.
- `read` on a TTY uses the same line editor: the zsh `name?prompt` prompt is
  rendered, editing keys work, Ctrl-C returns status 130 and Ctrl-D is EOF.
  `-s` suppresses echo, `-q` and `-k` read raw keys without waiting for Enter,
  and `-r`/`-A`/`-d`/IFS splitting keep the normal `read` semantics. Pipes,
  redirections, `-u` and `-t` stay on the cooked reader.
- `fc` supports `-l` with event ranges (`N`, `-N`, prefix strings), `-n`,
  `-r` and `-m`; `-s` applies `old=new` substitutions and re-executes the
  selected events; `-e editor` writes them to a temp file, runs the editor
  (`FCEDIT`/`EDITOR`/`vi` fallback) and executes the edited buffer. The REPL
  seeds `fc` history from `$HOME/.zsh_history` and marks the current command so
  `fc -s` selects the previous event. `print -z`/`read -z` share the editor
  buffer stack. History timestamps and `fc -p`/`-P` stacks remain partial.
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
| `tests/fuzz/` | 60 expansion/parsing seed scripts | 60 | run via `fuzz_diff.py` | part of fuzz harness | plus generated cases (`--count`); seeds 58-60 cover numeric ranges, parameter diagnostics/`$@`, and readonly redirection |
| `tests/ztst_cases/` | `A03` 11, `A04` 78, `A06` 103, `A07` 17 | 209 | 209/209 | **209/209** | mandatory v0.1 slice |
| `tests/ztst_cases_next/` | `B03` 66, `C01` 73, `C02` 55, `C04` 52, `D08` 26, `D09` 28 | 300 | 300/300 | **300/300** | 4 excluded (`zsh/stat`, `zsh/regex`) |
| `tests/ztst_cases_a01_a05/` | `A01` 108, `A02` 16, `A05` 39 | 163 | 163/163 | **163/163** | 3 excluded (TIMEFMT timing, interactive `fc`) |
| `tests/ztst_cases_stage3/` | `B01`, `B02`, `B04`-`B13`, `D02`-`D06`, `E01`, `E03` | 667 | 667/667 | **667/667** | 9 upstream blocks excluded from extraction; all extracted cases pass at timeout 10 (`8c6032d`) |
| `tests/ztst_cases_stage4/` | `C03` 74, `C05` 8, `D01` 13, `D07` 50, `E02` 14, `W01` 7 | 166 | 166/166 | **166/166** | 6 excluded; timeout 5 (111/166 at `c41a544`) |
| `tests/ztst_cases_stage5/` | `A09` 2, `Z01` 3, `Z02` 6, `Z03` 12 | 23 | 23/23 | **23/23** | 14 `W02`/`W03` job-control blocks excluded |
| `tests/ztst_cases_stage6/` | `V01`-`V14` modules, `P01` exclusions | 278 | 278/278 | **92/278** at timeout 5 | 14 exclusions; oracle validation and determinism 278/278 at `a6b3fc9` (current repeat-run determinism 275/278) |
| `tests/ztst_cases_stage7/` | `W02`/`W03` jobs, `X02`-`X04` ZLE, `Y01`-`Y03` completion | 314 | 314/314 | **0/314** at timeout 15 (baseline `09c6d42`) | interactive/PTY baseline measured; all 314 blocked by missing `zsh/zpty` plus downstream ZLE/compsys gaps; oracle validation and determinism 314/314 |

See each directory's `README.md` for extraction/regeneration details, and
[`docs/ztst/matrix-stage3.md`](docs/ztst/matrix-stage3.md),
[`docs/ztst/matrix-stage4.md`](docs/ztst/matrix-stage4.md),
[`docs/ztst/matrix-stage5.md`](docs/ztst/matrix-stage5.md),
[`docs/ztst/matrix-stage7.md`](docs/ztst/matrix-stage7.md) for exact excluded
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
python3 tools/ztst_matrix_stage6.py validate --shell "$PWD/out/zsh-blood" --timeout 5
python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" \
  --cases-dir tests/ztst_cases_stage7 --timeout 15 --jobs 8
python3 tools/ztst_matrix_stage7.py validate --shell "$PWD/out/zsh-blood"

# REPL / lineedit PTY smoke, interactive read/fc PTY + differential tests,
# completion, and job control PTY tests
python3 app/tests/pty_smoke.py out/zsh-blood
python3 app/tests/pty_completion.py out/zsh-blood
python3 app/tests/pty_compsys.py out/zsh-blood
python3 app/tests/pty_job_control.py out/zsh-blood
python3 app/tests/pty_job_control_polish.py out/zsh-blood
python3 app/tests/pty_read_fc.py out/zsh-blood
python3 app/tests/pty_interactive.py out/zsh-blood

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
python3 tools/ztst_matrix_stage7.py validate --shell /usr/bin/zsh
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

- **Parity is partial and measured per corpus.** Stage 3 is complete at 667/667 extracted cases (timeout 10 on `8c6032d`); the milestone 6
  locale/emulation/startup/hardening matrix is **178/178** on
  `feat/milestone6-hardening` (2027-01-02, oracle self-check 178/178 with the
  same locale fixture); stage 6 extracted 278 oracle-validated `V`-module
  cases (**230/278** candidate pass at timeout 5 on that branch, determinism
  278/278) with candidate parity still active, stage 7 extracted 314
  interactive/PTY cases (oracle-validated 314/314, candidate baseline
  **0/314** at timeout 15 on `09c6d42`, all blocked by missing real
  `zsh/zpty` PTY spawning plus downstream ZLE/bindkey/compsys gaps), and
  the `W02`/`W03` job-control blocks remain excluded from stage 5. Passing the
  extracted suites is not a claim of full zsh 5.9.3 compatibility; see
  [`docs/parity.md`](docs/parity.md) and the
  generated matrix exclusions. Host note: the milestone 6 matrix was measured
  on a machine with installed zsh 5.9.2 and no system `pl_PL.UTF-8`; its
  UTF-8 locales were generated with `localedef` into a private `LOCPATH`, and
  the stage-4 `D01prompt-01` sidecar hostname mismatch (`acer-archlinux` vs
  `bad-computer`) fails identically on pristine baseline `4d940ba`.
- **Interactive editing is not full ZLE/compsys.** `lineedit` covers Alt/Meta
  word movement, kill ring, transpose, quoted insert, overwrite mode, reverse
  history search, bracketed paste, Unicode display width, horizontal scrolling,
  and completion-backend Tab completion (path/command/quoting/menu). Missing:
  bindkey/keymap support, syntax highlighting, multiline editing, quote-aware
  word boundaries for editing keys, mouse support, full history expansion,
  history timestamps and `fc -d/-f/-E/-i` stamps, duplicate suppression,
  `fc -p`/`-P` history stacks, and full Unicode width/grapheme handling.
  Interactive `read` deliberately uses the raw-mode line editor rather than
  zsh 5.9.3's canonical terminal read, so terminal echo/redraw bytes differ
  even though the resulting values, prompts and statuses match. Non-interactive
  `fc` numbers events 1..N and resolves negative offsets from the newest
  event; zsh's non-interactive `curhist` quirks for explicit negative events
  are not reproduced. `fc` re-execution writes command output directly, so a
  redirection on the `fc` command itself is not applied to the re-run command.
  Completion is a practical subset: minimal
  `compinit`/`compdef`/`compadd`/`compset` builtins and builtin `_files`/
  `_directories`/`_commands`/`_path_files`/`_arguments` helpers exist, but
  there is no `zstyle` configuration, no fpath/autoload completion-function
  loading of zsh's completion library, no full `_arguments` state machine, no
  `~user`/`$VAR`/glob completion, no executable-bit check for PATH commands,
  and menu cycling is a simple repeated-Tab cycle rather than a full zle menu
  widget. `compadd` options `-W`, `-Q`, `-U`, `-o` are accepted as no-ops and
  `-f` is the file-kind form, not zsh's `-f` description flag.
- **Prompt support is broad but not complete.** Prompt expansion in
  `exec/src/prompt.blood` covers `print -P`, `PS4`, `${(%)...}`, prompt paths
  and named directories; not every zsh prompt escape, truncation or conditional
  form is guaranteed.
- **Job control and modules are incomplete.** Interactive monitor job control
  is implemented on a TTY: background jobs print `[n] pid`, completion/stop/
  continue notifications fire at prompt boundaries, `jobs`/`fg`/`bg`/`disown`/
  `wait`/`kill` accept job specs, `$jobstates`/`$jobtexts`/`$jobdirs`/
  `$pipestatus` are maintained, and background pipelines run as one job with
  one process per stage in a shared process group. Still missing for full
  parity: the terminal foreground process-group handoff (so Ctrl-Z for a
  foreground command is not implemented), asynchronous notifications while a
  line is being edited, and independent per-stage pipeline wait statuses.
  `zmodload` and core zsh modules (`zsh/main`, `zsh/parameter`,
  `zsh/mathfunc`, `zsh/datetime`, `zsh/stat`, `zsh/system`, `zsh/zutil`) are
  implemented in-process; `zregexparse`, a PCRE-subset `pcre`, in-process
  `db/gdbm` tied arrays, and an in-process `zpty` (line-buffer stub, not a
  kernel PTY child) exist as partial loadable-module support, so stage-6
  `V`-module candidate parity is still active at **230/278** and real
  `zpty` PTY spawning remains a stage-7 blocker. `A09` zwc plus `Z01`-`Z03`
  helpers are covered by stage 5.
- **Startup files and emulation are partial.** Native zsh global/user
  `zshenv`/`zprofile`/`zshrc`/`zlogin`/`zlogout` ordering, `ZDOTDIR`, `-f`,
  `-d`, `-l`, `-n`, interactive login logout, zwc precompiled startup files
  (used when newer than source), and the sh/ksh `/etc/profile` +
  `.profile` + `$ENV` startup/logout branch with Bourne option letters and
  `$-` are implemented. The milestone 6 matrix (178/178) covers five locales
  (`C`, `POSIX`, `C.UTF-8`, `en_US.UTF-8`, `pl_PL.UTF-8`), `emulate`
  `zsh`/`sh`/`ksh`/`csh` defaults and `-R`/`-o`/`+o`/`-c` forms, startup
  ordering, and hardening edge cases; `LC_ALL`/`LC_CTYPE`/`LANG` assignments
  after startup update multibyte mode dynamically. Still missing: the
  `zsh/newuser` module, plus full sh/ksh/POSIX emulation edge cases, locale/
  multibyte edge cases beyond the matrix, and complete signal/job semantics.
  Global config uses `/etc/zsh` when present, else `/etc`; sh/ksh uses
  `/etc/profile` and `/etc/suid_profile`. Tests inject temporary etc
  directories for the global profile paths and do not modify host `/etc`;
  PTY login cases also exercise the host `/etc/profile` alongside temporary
  `HOME` fixtures. On hosts without system UTF-8 locales, run the matrix with
  a `localedef`-generated tree via `LOCPATH` (as `docs/parity.md` does).
- **Drop-in caveats.** Treat this as an actively developed parity project, not
  a certified drop-in replacement for `/usr/bin/zsh`. Command failures outside
  the tested corpora may differ in wording, status, or unsupported features.

## Layout

- `core/` - AST and shell state
- `syntax/` - lexer and parser
- `expand/` - word/arithmetic/glob/brace expansion
- `exec/` - execution engine, builtins, traps, xtrace, prompt expansion, and compsys builtins (`compinit`/`compdef`/`compadd`/`compset`)
- `completion/` - standalone zsh compsys-style completion core (matchers, quoting, engine, sources, shell-position helpers, menu/CompState, `_arguments` subset, shared command-position/word-splitting helpers)
- `lineedit/` - interactive line editor, history, and completion-backed Tab completion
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
mosaic, terminal code, and a synthesized 20-second 140 BPM dark cinematic
tech-trailer soundtrack (`launch/gen_sound.py`, numpy-based). The Bloodshot
project source (`launch.json`, `make_project.py`, `gen_sound.py`), soundtrack,
and fonts (SIL Open Font License 1.1) are in [`launch/`](launch/README.md).
