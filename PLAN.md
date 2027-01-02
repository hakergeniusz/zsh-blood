# zsh-blood plan: staged parity with zsh 5.9.3

## What this is

zsh-blood is a shell written in Blood aiming for observable behavioural parity
with **zsh 5.9.3**. The system `/usr/bin/zsh` 5.9.3 binary is the behavioural
oracle. A local `zsh-source/` checkout (zsh 5.9.3, permissive MIT-style
licence) is a read-only reference for tests and behaviour and is not vendored
in this repository.

The project applies the bounded-wedge lesson from Oxmpeg: each stage is a
named, measurable slice with an explicit stop condition, an oracle-captured
case set, and a report. "Rewrite zsh" is not a task. Full zsh parity is the
long-term direction, delivered in stages that each finish or document their
gaps.

## Principles

1. **Oracle before code.** Capture expected stdout, stderr, exit status, and
   filesystem effects from `/usr/bin/zsh` 5.9.3 before implementing. Add
   failing differential cases first.
2. **Ground truth over theory.** When output differs, inspect both shells and
   find the first divergent token/value. Stop theorizing after two attempts.
3. **Measured reports only.** Every milestone report states the exact command,
   date, commit, pass/fail/excluded counts, and known exclusions. Never claim
   parity from an unrelated passing test.
4. **Versioned exclusions.** Interactive, pty, module-dependent, or genuinely
   nondeterministic upstream blocks may be excluded only with an exact block ID
   and reason in the generated matrix documentation.
5. **Bounded stages.** If a cluster stalls, cut scope or document the
   exclusion; do not extend a deadline indefinitely. Work in isolated
   worktrees, small branches, and PRs; no direct pushes to `main`.
6. **Licence and reference boundary.** zsh core is MIT-style; derived material
   keeps zsh notices. Do not copy GPL-only optional completion code. Do not
   claim a clean-room implementation or audit was not performed.

## Current state (measured on `main` `8c6032d`, 2027-01-02)

`8c6032d` merges PR #1 and completes the 667-case stage-3 corpus. The
paragraph below retains the preceding `09c6d42` feature summary.

`main` at `09c6d42` (shell code identical to `35db9fa`, plus CI corpus
coverage `03ad667`) includes the stage-4 follow-up (`be5ba17`), the stage-6
`V`-module corpus extraction (`a6b3fc9`), the standalone `completion` package
(`0423dab`), `lineedit` v2 (`dda4410`), the cache move to
`/mnt/remote-cache/blood-cache` (`e466c34`), the docs/architecture refresh
(`109096a`), the zsh startup/CLI flow (`9eeb668`), the sh/ksh emulation startup
branch (`5b4edc0`), job control (`58dd7b4`), core zsh modules (`c635ef8`), the
stage-7 interactive/completion corpus (`b5183fb`), completion integration into
`lineedit` and the app REPL with quadratic candidate dedupe/sorting removed in
`completion/src/matcher.blood`, interactive job-control polish (`4e5d004`),
the launch soundtrack replacement (`1a51237`), stage-3 typeset/parameter/option
parity fixes (`9e5fb23`), the stage-3 glob/procsubst/POSIX cluster
(`c9489ed`), fuzz-found robustness and parity fixes with seeds 58-60
(`0dd3f7a`), and the compsys builtins (`2fc61fe`: `compinit`, `compdef`,
`compadd`, `compset`, scripted Tab completion driver, and the
`_files`/`_directories`/`_commands`/`_arguments` builtin fallbacks).

| Gate | Result | Status |
| --- | --- | --- |
| `blood check` | ok | green |
| `blood test` | 540 passed, 0 failed/refused | green |
| Differential corpus (`tests/corpus/`) | 137/137 | green |
| Mandatory extracted ztst `A03/A04/A06/A07` | 209/209 | green |
| Next-stage extracted ztst `B03/C01/C02/C04/D08/D09` | 300/300 | green |
| `A01/A02/A05` extracted ztst | 163/163 | green |
| Stage 3 extracted ztst (19 files) | **667/667** | complete at timeout 10 (`8c6032d`, PR #1) |
| Stage 4 extracted ztst (6 files) | 166/166 | green (timeout 5) |
| Stage 5 extracted ztst (`A09`, `Z01`-`Z03`) | 23/23 | green; 14 `W02`/`W03` blocks excluded (extracted in stage 7) |
| Stage 6 `V` modules / `P01` | **230/278** at timeout 5 on `feat/milestone6-hardening` (2027-01-02; 48 remaining, determinism 278/278; was 92/278 at `09c6d42`); 278 extracted cases, oracle 278/278 at `a6b3fc9`; 14 exclusions | parity active |
| Milestone 6 locale/emulation/startup/hardening matrix (`tests/ztst_cases_milestone6/`) | **178/178** pass (`M01locale` 135/135, `M02emulation` 23/23, `M03startup` 12/12, `M04hardening` 8/8), Blood 0.0.26, 2027-01-02; oracle self-check 178/178 with the same `LOCPATH` fixture | complete for the audited matrix; see `docs/ztst/matrix-milestone6.md` |
| Stage 7 interactive/PTY corpus (`W02`/`W03`, `X02`-`X04`, `Y01`-`Y03`) | **0/314** candidate pass at timeout 15; W02 0/11, W03 0/3, X02 0/94, X03 0/9, X04 0/12, Y01 0/30, Y02 0/58, Y03 0/97; all blocked by missing `zsh/zpty` | baseline measured, active |
| Interactive REPL / `lineedit` | `lineedit` v2 in REPL with completion-package Tab completion (quoting/escape, tilde, commands, grouped listings, menu cycling), compsys builtins (`compinit`/`compdef`/`compadd`/`compset`, `_files`/`_directories`/`_commands`/`_arguments` helpers) and compdef function execution; PTY smoke + completion PTY + compsys PTY + job control PTY + job-control polish PTY green | active |
| Interactive `read` + `fc` | TTY `read` through `lineedit` (prompt/editing/`-s`/`-q`/`-k`, cooked fallback off-TTY), `fc -l` ranges/`-n`/`-r`/`-m`, `fc -s` substitution/re-execution, `fc -e` editor, REPL history seeding; Blood unit tests + `app/tests/pty_read_fc.py` | active |

Every extracted case set above is also oracle-validated against `/usr/bin/zsh`
(209/209, 300/300, 163/163, 667/667, 166/166, 23/23, 278/278 for stage 6, and
314/314 for stage 7). See [`docs/parity.md`](docs/parity.md) for the full
historical record and reproducible commands.

## Completed milestones

- **Phase 0: harness and locked corpora.** `tools/oracle.py` (differential
  sandbox runner), `tools/ztst.py` (upstream ztst adapter), 137-case
  differential corpus, reporter/matrix tools, and CI gates.
- **v0.1 mandatory wedge.** Non-interactive core language: grammar, quoting,
  redirections, assignments, pipelines, control flow, functions, expansions,
  globbing, core builtins. Locked gates: corpus 137/137, `A03/A04/A06/A07`
  209/209, next-stage `B03/C01/C02/C04/D08/D09` 300/300.
- **`A01/A02/A05` stage.** Grammar, alias, and execution extraction: 163/163
  with three documented interactive/timing exclusions.
- **Interactive foundation.** Persistent `core.Env` REPL, `lineedit` raw-mode
  editing, history at `$HOME/.zsh_history`, `.zshenv`/`.zshrc` startup with
  `-f`/`--no-rcs`, continuation prompts, status 130 on Ctrl-C, and PTY smoke
  tests.
- **Completion package integration.** `completion` is a workspace member used
  by `lineedit`/`app`: quote/escape-aware path completion, `~` via `HOME`,
  hidden-file gating, PATH command completion in command position, grouped
  ambiguous listings, and repeated-Tab menu cycling, covered by Blood adapter
  tests and `app/tests/pty_completion.py`.
- **Compsys-style completion builtins.** `exec/src/compsys.blood` adds
  `compinit` (minimal, idempotent, `-d` clears definitions), `compdef`
  (define/alias/list/delete), `compadd` (practical option subset: `-a`, `-d`,
  `-k`, `-f`, `-Q`, `-q`, `-S`, `-P`, `-p`, `-W`, `-M`, `-X`, `-J`, `-V`, `-o`,
  `-U`, `-O`, `-D`, `-A`, `-E`) and `compset` (`-P`/`-p`/`-S`/`-s` strip on
  `PREFIX`/`SUFFIX` + state setters `-A`/`-g`/`-d`/`-M`), plus builtin fallbacks
  `_files`, `_directories`, `_commands`, `_path_files`, and `_arguments`.
  Tab invokes the registered `compdef` function (or `_cmd` convention function)
  with compsys variables (`words`, `CURRENT`, `PREFIX`, `SUFFIX`, `IPREFIX`,
  `ISUFFIX`, `curcontext`, `compstate`) and feeds `compadd` results through the
  existing listing/menu/quoting path. Covered by 20 exec unit/driver tests,
  2 lineedit scripted-completion tests and `app/tests/pty_compsys.py` (which
  also compares deterministic `compadd` diagnostics and `compinit` idempotence
  with `/usr/bin/zsh`). `zstyle`, fpath/autoload loading of zsh's completion
  library, and full `_arguments` state-machine semantics remain unimplemented
  and documented.
- **Stage 5 helper subset.** `A09` zwc support, `Z01` is-at-least, `Z02`
  zmathfunc, and `Z03` run-help extracted cases: 23/23.
- **Stage 4 core and follow-up semantics landed.** Trap/debug/xtrace and the
  prompt (`D01`), multibyte (`D07`), and history (`W01`) follow-up landed on
  `main` (`be5ba17`); measured 166/166 at timeout 5.
- **Stage 3 clusters landed.** Builtins/options, parameter/subscript/typeset,
  and expansion/glob clusters plus the glob/procsubst/POSIX cluster are on
  `main`; fuzz-found fixes (`0dd3f7a`) add one more pass, measured 623/667 at
  timeout 5 (510/667 at `1a51237`; 501/667 at `c41a544`).
- **Fuzz robustness fixes.** Main `0dd3f7a` hardens lexing/parsing, expansion,
  diagnostics and builtins from differential fuzzing: numeric-range `case`
  patterns, unbraced multi-digit positional parameters, `$@` quoting and empty
  positionals, readonly redirection, unset/unalias diagnostics, deep-nesting
  recursion limits, heredoc EOF and trailing-pipeline parse errors. Adds 12
  Blood tests and fuzz seeds 58-60; stage 3 moves from 622 to 623.
- **Stage 6 corpus extracted.** `tools/ztst_matrix_stage6.py` extracted 278
  standalone cases with zsh-captured sidecars (14 documented exclusions);
  oracle and repeat-run determinism validation are 278/278 (`a6b3fc9`).
- **Interactive editor v2 and completion core.** `lineedit` gained Alt/Meta
  word keys, kill ring, reverse search, bracketed paste, overwrite mode,
  Unicode display width and horizontal scrolling (`dda4410`); the standalone
  `completion/` package provides a compsys-style matching/quoting/engine/
  `_arguments` core (`0423dab`), now wired into the editor and REPL.
- **Startup and CLI flow.** Native zsh option parsing (`-d`/`-g`/`-n`/`-l`/
  `--login`, `SHLVL`, `$-`), startup file order, `startup_gate`, and `prepare_env`
  changes landed on `main` (`9eeb668`).
- **Background jobs foundation.** Background shell constructs run as child
  shells with serialized state; `$!`, `kill`, `wait`, and signal traps work in
  the non-interactive model. Interactive monitor job control now tracks jobs
  and background pipeline stages, prints zsh-style start/notification lines at
  safe prompt boundaries, supports `jobs`/`fg`/`bg`/`disown`/`wait`/`kill`
  with job specs and `$jobstates`/`$jobtexts`/`$jobdirs`/`$pipestatus`, and
  matches zsh's no-job-control errors when `MONITOR` or `INTERACTIVE` is off.
  The job-control polish pass (`4e5d004`) added zsh-formatted notification
  lines, pipeline listings (`jobs -l/-p/-d/-r/-s`), newest-first `%str`/`%?str`
  matching, monitor `setopt` gating, and the
  `app/tests/pty_job_control_polish.py` differential PTY gate. Remaining
  deferred: full terminal foreground process-group handoff, asynchronous
  notifications during line editing, and independent per-stage pipeline wait
  statuses.
- **Startup and sh/ksh emulation startup.** Native zsh global/user startup,
  logout, CLI flags, `argv0` login, and `$-` landed on `main` `9eeb668`; main
  `5b4edc0` adds the zsh 5.9.3 Bourne branch (`sh`/`ksh` via
  argv0/`-sh`/`--emulate`, `/etc/profile`, `.profile`, expanded `$ENV`,
  Bourne option letters, `ZSH_NAME`, `$ENV` logout behavior) with Blood and
  PTY differential coverage.
- **Core zsh modules.** Main `c635ef8` implements `zmodload` and in-process
  core modules (`zsh/main`, `zsh/parameter`, `zsh/mathfunc`, `zsh/datetime`,
  `zsh/stat`, `zsh/system`, `zsh/zutil`) with Blood unit tests.
- **Stage 7 corpus extracted.** Main `b5183fb` adds `tools/ztst_matrix_stage7.py`
  and 314 oracle-validated interactive/PTY cases (`W02`/`W03` jobs,
  `X02`-`X04` ZLE, `Y01`-`Y03` completion) under `tests/ztst_cases_stage7/`.
  Candidate parity is now measured on `09c6d42` with the standalone reporter:
  **0/314** at timeout 15 (W02 0/11, W03 0/3, X02 0/94, X03 0/9, X04 0/12,
  Y01 0/30, Y02 0/58, Y03 0/97), every case blocked by the missing `zsh/zpty`
  module and downstream ZLE/bindkey/compsys gaps. Reports:
  `docs/ztst/candidate-report-stage7.{json,md}` and
  `docs/ztst/stage7-triage.md`.
- **Completion integration on `main`.** The `completion` package is a
  workspace member and `lineedit`/`app` dependency; the REPL Tab completion
  uses its matcher/quoting/engine/sources (command position, quoting and
  escaping, tilde, hidden files, grouped listings, repeated-Tab menu cycling)
  with candidate dedupe/sorting no longer quadratic. Covered by Blood adapter
  tests, `app/tests/pty_completion.py`, and the PTY smoke suite.
- **Milestone 6 locale/emulation/startup/hardening matrix.** Branch
  `feat/milestone6-hardening` adds `tools/milestone6_matrix.py` and 178
  oracle-validated cases under `tests/ztst_cases_milestone6/` covering five
  locales, emulation modes (`zsh`/`sh`/`ksh`/`csh`), startup files/zwc, and
  drop-in hardening. Candidate parity is **178/178**; the generated report is
  `docs/ztst/matrix-milestone6.{md,json}`. Dynamic locale tracking, hidden
  internal state, `CONTINUE_ON_ERROR` assignment handling, and options-map
  synchronization at bootstrap/mutation are included. `zsh/newuser` remains
  unimplemented (documented limitation).

## Active milestones and stop conditions

Each milestone is done only when its gate is green on `main`, the oracle
self-check for the new corpus is green, earlier gates have not regressed, and
the measured numbers are recorded in `docs/parity.md`.

### Milestone 1: Finish stage 3 (`B01`/`B02`/`B04`-`B13`, `D02`-`D06`, `E01`, `E03`)

- **Status:** complete on `main` `8c6032d` (2027-01-02, PR #1). The final
  matrix run reports **667/667 pass, 0 fail, 0 missing** at timeout 10.
  `blood check` is green; the merged tree passed **584/584** Blood tests in CI
  and locally before merge. The 137 differential, 209 mandatory, 300 next-stage,
  163 A01/A02/A05, 166 stage-4, and 23 stage-5 gates were re-run locally after
  the merge and remained green.
- **Stop condition met:** `python3 tools/ztst_matrix_stage3.py validate --shell
  "$PWD/out/zsh-blood" --timeout 10` reports 667/667 on `main`, with the 9
  documented upstream exclusions unchanged and no regressions in the locked
  gates or `blood test`.

### Milestone 2: Finish stage 4 (`C03`, `C05`, `D01`, `D07`, `E02`, `W01`)

- **Status:** follow-up work for prompt (`D01`), multibyte (`D07`), and history
  (`W01`) landed on `main` (`be5ba17`); 166/166 passes at timeout 5
  (111/166 at `c41a544`). Keep the stop-condition checks green.
- **Stop condition:** `python3 tools/ztst_matrix_stage4.py validate --shell
  "$PWD/out/zsh-blood" --timeout 10` reports 166/166 on current `main`, with
  the 6 documented exclusions unchanged and no regressions in earlier gates.

### Milestone 3: Stage 5/7 job control and `W` jobs/job parameters

- **Status:** interactive monitor job control and the polish pass have landed
  on `main` (`58dd7b4`, `4e5d004`): job table, background pipeline stages in a
  shared process group, `jobs`/`fg`/`bg`/`disown`/`wait`/`kill` with job
  specs, `$jobstates`/`$jobtexts`/`$jobdirs`/`$pipestatus`, zsh-style
  notifications at prompt boundaries, and differential PTY gates
  (`pty_job_control.py`, `pty_job_control_polish.py`). The stage-5 helper set
  stays 23/23; the `W02`/`W03` blocks are now extracted in the stage-7 corpus.
  The measured stage-7 baseline on `09c6d42` is **0/314**: W02 0/11, W03 0/3,
  X02 0/94, X03 0/9, X04 0/12, Y01 0/30, Y02 0/58, Y03 0/97 (timeout 15,
  `--jobs 8`, see `docs/ztst/stage7-triage.md`); every case is blocked at
  `zmodload zsh/zpty` because the candidate has no `zpty` module/builtin.
- **Gap:** missing `zsh/zpty`/PTY harness module (blocks all 314 stage-7
  cases), terminal foreground process-group handoff (foreground Ctrl-Z),
  asynchronous notifications during line editing, and independent per-stage
  pipeline wait statuses.
- **Stop condition:** the extracted stage-7 `W02`/`W03` cases pass with PTY
  validation against the candidate, or each remaining job-control limitation
  has a versioned exclusion with concrete missing-feature reasons; the
  extracted stage 5 set stays 23/23 or grows; PTY job tests are deterministic
  and timeout-safe.

### Milestone 4: Stage 6 `V` modules

- **Gap:** the stage-6 corpus is extracted and oracle-validated (278 cases, 14
  documented exclusions), and core `zmodload` modules (`zsh/main`,
  `zsh/parameter`, `zsh/mathfunc`, `zsh/datetime`, `zsh/stat`, `zsh/system`,
  `zsh/zutil`) are implemented in-process on `main` (`c635ef8`); loadable
  modules such as `zpty`, `pcre`, `db/gdbm`, and `zsh/regex` and full stage-6
  candidate parity are still incomplete.
- **Scope:** `V01`-`V14` (`zmodload`, `zregexparse`, mathfunc, pcre, zpty,
  datetime, db/gdbm, zparseopts, zformat, system, and related modules), plus
  module-backed blocks currently excluded from earlier stages (`zsh/stat`,
  `zsh/regex` in `C02`, and `zsh/parameter` introspection).
- **Stop condition:** `python3 tools/ztst_matrix_stage6.py validate --shell
  "$PWD/out/zsh-blood" --timeout 10` reports all unattended stage-6 blocks
  passing on `main` (or exact module/GPL/platform exclusions are recorded in a
  generated matrix), and earlier gates do not regress.

### Milestone 5: Interactive ZLE and completion (`X`, `Y`)

- **Status:** the `completion` package is integrated: `lineedit` depends on it
  and the REPL Tab completion uses its matcher/quoting/engine/sources
  (command-position PATH completion, quote/escape-aware path completion,
  tilde, hidden-file gating, grouped listings, repeated-Tab menu cycling),
  covered by Blood adapter tests and `app/tests/pty_completion.py`. On top of
  that, the compsys builtins (`compinit`, `compdef`, `compadd`, `compset`, the
  `_files`/`_directories`/`_commands`/`_arguments` fallbacks, and compdef
  function execution from Tab) are implemented and covered by
  `app/tests/pty_compsys.py`.
- **Gap:** not a full ZLE or full compsys implementation: no `bindkey`/keymaps,
  no `zstyle`, no fpath/autoload loading of zsh's completion library, a
  minimal `compinit` and practical `compadd`/`compset`/`_arguments` subsets
  only, and no full `_arguments` state machine. Stage 7 candidate parity
  (`X02`-`X04`, `Y01`-`Y03`) is measured at baseline **0/314** on `09c6d42`
  (X02 0/94, X03 0/9, X04 0/12, Y01 0/30, Y02 0/58, Y03 0/97), blocked first
  by the missing `zsh/zpty` module and then by missing `bindkey`/ZLE widgets,
  `region_highlight`, and full compsys (`zstyle`/`complist`/`_arguments`).
- **Scope:** `X` editing (keymaps/bindkeys, quote-aware boundaries, escaping,
  multiline editing, incremental parsing, highlighting, menu completion),
  `Y` completion (`compinit`/`compadd`/`_arguments` integration, quote-aware
  escaping, completion in tracked `PWD` after `cd`), measured stage-7
  candidate parity, and full `!` history expansion. `fc -l`/`-s`/`-e` and
  interactive `read` now have range/editor/TTY coverage; timestamps,
  `fc -p`/`-P` stacks and `-I`/`-L` filters remain partial.
- **Stop condition:** extracted `X`/`Y` suites and PTY smoke tests pass on
  `main`, or each remaining interactive limitation has a versioned exclusion
  with rationale. Manual TTY smoke must not regress terminal restoration.

### Milestone 6: Startup, emulation, locales, and drop-in hardening

- **Status:** **complete for the audited 178-case matrix** on branch
  `feat/milestone6-hardening` (2027-01-02, Blood 0.0.26): `tools/milestone6_matrix.py
  validate` reports **178/178 pass** (`M01locale` 135/135, `M02emulation`
  23/23, `M03startup` 12/12, `M04hardening` 8/8); oracle self-check 178/178
  with the same locale fixture (`LOCPATH` built with `localedef` for
  `C.UTF-8`, `en_US.UTF-8`, `pl_PL.UTF-8`; see
  `docs/ztst/matrix-milestone6.md`). Native zsh startup/logout ordering, CLI
  option flow, sh/ksh `/etc/profile` + `.profile` + `$ENV` startup, zwc
  precompiled startup files (`.zshenv.zwc` newer than source), and hidden
  internal state are covered. Locale-aware scalar lengths/slices, subscripts,
  `${(s::)}`, printf widths, POSIX classes in `[[ ]]`/`case`, and ANSI-C
  escapes follow `LC_ALL`/`LC_CTYPE`/`LANG` dynamically, including assignments
  after startup; `CONTINUE_ON_ERROR` lets failed assignments continue while
  `:?`/bad substitution stay fatal; readonly `for`/`select` variables fail
  cleanly; `${+__zshb_*}`/user expansions do not see internal shell markers.
  Regression gates on the same binary: corpus 137/137, mandatory 209/209,
  next-stage 300/300, A01/A02/A05 163/163, stage 3 667/667, stage 4 165/166
  (only `D01prompt-01` fails because the sidecar captured host `%M`/`%m`
  as `acer-archlinux`; the pristine baseline `4d940ba` fails identically on
  this host `bad-computer`), stage 5 23/23, PTY smoke/completion/compsys/
  job-control/polish green.
- **Remaining gaps / exclusions:** the `zsh/newuser` module is not
  implemented; full locale collation/width beyond the audited cases and
  untested sh/ksh/POSIX emulation edges remain documented limitations in
  `README.md`. Host note: this machine ships zsh 5.9.2 while sidecars were
  captured with zsh 5.9.3; the matrix oracle self-check passes 178/178 on the
  installed oracle with the generated locales.
- **Scope:** startup file matrix, emulation mode differences, locale-aware
  string/cell-width and pattern handling, diagnostics/drop-in compatibility,
  and hardening security/edge findings from
  [`docs/review-parity-final.md`](docs/review-parity-final.md).
- **Stop condition:** relevant ztst sets and corpus pass under the tested
  locales/emulation modes; `README.md` limitations and `docs/parity.md` reflect
  the measured state; unsupported behaviour fails explicitly rather than
  silently diverging.

## Working rules

- **Oracle first, extract ground truth on divergence.** No hypothesis-only
  patches; use tracing or direct inspection of both implementations.
- **Small PRs, bounded agents.** One test group or feature per branch; cap
  concurrent agents; serialize heavy builds with
  `flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3 env
  BLOOD_JOBS=1`. Do not exceed one heavy Blood build at a time on the shared
  host.
- **Pin tools.** Blood 0.0.26 and CI must stay in sync. Toolchain bumps are
  separate deliberate commits.
- **Budgets.** Keep persistent stores under `/var/cache/zstd5/`, Blood caches
  under `/mnt/remote-cache/blood-cache`, scratch under `/tmp/ai-agent/<task>/`,
  and clean up per task. Never let CI/targets fill disk or exhaust RAM.
- **Git evidence.** Check `git status`, `git log`, and CI yourself; agents push
  only their own topic branch and never merge their own PR.
- **Licence boundary.** Keep zsh notices, avoid GPL-only completion code, and
  never claim clean-room status without an actual audit.

## Definition of done for the parity program

The program is complete only when the staged parity suites and corpus are green
with explicit, documented exclusions, every stage has reproducible measured
reports in `docs/parity.md`, the interactive ZLE/completion and job-control
subsystems have PTY-verified coverage, and the remaining drop-in caveats are
documented honestly. Each stage is a separate decision to extend; finishing a
stage does not commit the project to an unbounded rewrite.
