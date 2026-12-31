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

## Current state (last full measurement `c41a544`, updates recorded on `dda4410`)

`main` at `dda4410` includes the stage-4 follow-up (`be5ba17`), the stage-6
`V`-module corpus extraction (`a6b3fc9`), the standalone `completion` package
(`0423dab`), `lineedit` v2 (`dda4410`), and the cache move to
`/mnt/remote-cache/blood-cache` (`e466c34`). Recorded on `main` `dda4410` merge
results: stage 4 is 166/166 and stage 3 is 508/667 (same exclusions); those
were not re-run during the docs-only refresh. Other rows are the last full
measurement at `c41a544`.

| Gate | Result | Status |
| --- | --- | --- |
| `blood check` | ok at `c41a544` | green there |
| `blood test` | 384 passed, 0 failed/refused at `c41a544` | not re-measured on `dda4410` |
| Differential corpus (`tests/corpus/`) | 137/137 at `c41a544` | green there |
| Mandatory extracted ztst `A03/A04/A06/A07` | 209/209 at `c41a544` | green there |
| Next-stage extracted ztst `B03/C01/C02/C04/D08/D09` | 300/300 at `c41a544` | green there |
| `A01/A02/A05` extracted ztst | 163/163 at `c41a544` | green there |
| Stage 3 extracted ztst (19 files) | 508/667 recorded on `dda4410` merge results | active, remaining failures |
| Stage 4 extracted ztst (6 files) | 166/166 recorded on `dda4410` merge results (111/166 at `c41a544`) | follow-up landed; confirm by re-running |
| Stage 5 extracted ztst (`A09`, `Z01`-`Z03`) | 23/23 at `c41a544` | green; 14 `W02`/`W03` blocks excluded |
| Stage 6 `V` modules / `P01` | 278 extracted cases; oracle 278/278 at `a6b3fc9`; 14 exclusions | candidate parity not recorded yet |
| Interactive REPL / `lineedit` | `lineedit` v2 in REPL; raw editing, history, Tab completion; `completion` package standalone | active |

Every extracted case set above is also oracle-validated against `/usr/bin/zsh`
(209/209, 300/300, 163/163, 667/667, 166/166, 23/23, and 278/278 for stage 6).
See [`docs/parity.md`](docs/parity.md) for the full historical record and
reproducible commands.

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
- **Stage 5 helper subset.** `A09` zwc support, `Z01` is-at-least, `Z02`
  zmathfunc, and `Z03` run-help extracted cases: 23/23.
- **Stage 4 core and follow-up semantics landed.** Trap/debug/xtrace and the
  prompt (`D01`), multibyte (`D07`), and history (`W01`) follow-up landed on
  `main` (`be5ba17`); recorded on `dda4410` merge results at 166/166.
- **Stage 3 clusters landed.** Builtins/options, parameter/subscript/typeset,
  and expansion/glob clusters are on `main`; recorded 508/667 on `dda4410`
  merge results (501/667 at `c41a544`).
- **Stage 6 corpus extracted.** `tools/ztst_matrix_stage6.py` extracted 278
  standalone cases with zsh-captured sidecars (14 documented exclusions);
  oracle and repeat-run determinism validation are 278/278 (`a6b3fc9`).
- **Interactive editor v2 and completion core.** `lineedit` gained Alt/Meta
  word keys, kill ring, reverse search, bracketed paste, overwrite mode,
  Unicode display width and horizontal scrolling (`dda4410`); the standalone
  `completion/` package provides a compsys-style matching/quoting/engine/
  `_arguments` core (`0423dab`) but is not wired into the REPL yet.
- **Background jobs foundation.** Background shell constructs run as child
  shells with serialized state; `$!`, `kill`, `wait`, and signal traps work in
  the non-interactive model.
- **Startup and sh/ksh emulation startup.** Native zsh global/user startup,
  logout, CLI flags, `argv0` login, and `$-` landed on `main` `9eeb668`;
  `feat/emulate-startup` adds the zsh 5.9.3 Bourne branch (`sh`/`ksh` via
  argv0/`-sh`/`--emulate`, `/etc/profile`, `.profile`, expanded `$ENV`,
  Bourne option letters, `ZSH_NAME`, `$ENV` logout behavior) with Blood and
  PTY differential coverage.

## Active milestones and stop conditions

Each milestone is done only when its gate is green on `main`, the oracle
self-check for the new corpus is green, earlier gates have not regressed, and
the measured numbers are recorded in `docs/parity.md`.

### Milestone 1: Finish stage 3 (`B01`/`B02`/`B04`-`B13`, `D02`-`D06`, `E01`, `E03`)

- **Gap:** 508/667 recorded on `dda4410` merge results (501/667 at `c41a544`);
  remaining failures are across stage 3 clusters. Re-run the validator on
  current `main` to get the exact remaining count.
- **Stop condition:** `python3 tools/ztst_matrix_stage3.py validate --shell
  "$PWD/out/zsh-blood" --timeout 10` reports 667/667 on `main`, with the 9
  documented exclusions unchanged and zero regressions in the 137/209/300/163
  gates and `blood test`.

### Milestone 2: Finish stage 4 (`C03`, `C05`, `D01`, `D07`, `E02`, `W01`)

- **Status:** follow-up work for prompt (`D01`), multibyte (`D07`), and history
  (`W01`) landed on `main` (`be5ba17`); 166/166 was recorded on `dda4410`
  merge results (111/166 at `c41a544`).
- **Stop condition:** `python3 tools/ztst_matrix_stage4.py validate --shell
  "$PWD/out/zsh-blood" --timeout 10` reports 166/166 on current `main`, with
  the 6 documented exclusions unchanged and no regressions in earlier gates.

### Milestone 3: Stage 5 job control and `W` jobs/job parameters

- **Gap:** stage 5 extracted helpers pass 23/23, but all 14 `W02jobs` and
  `W03jobparameters` blocks are excluded because they require interactive job
  control, `zsh/zpty`, pseudo-terminals, and `zsh/parameter`.
- **Scope:** complete interactive job control semantics (process groups,
  terminal foreground/background ownership, `jobs`/`fg`/`bg`, signals, stop/
  continue states, job parameters) and add PTY-backed tests that do not hang.
- **Stop condition:** `W02`/`W03` are either extracted and passing with PTY
  validation or remain documented exclusions with concrete missing-feature
  reasons; the extracted stage 5 set stays 23/23 or grows; PTY job tests are
  deterministic and timeout-safe.

### Milestone 4: Stage 6 `V` modules

- **Gap:** the stage-6 corpus is extracted and oracle-validated (278 cases, 14
  documented exclusions), but candidate parity against zsh-blood is not
  recorded yet. The shell still has no general `zmodload` module namespace or
  loadable module implementations.
- **Scope:** `V01`-`V14` (`zmodload`, `zregexparse`, mathfunc, pcre, zpty,
  datetime, db/gdbm, zparseopts, zformat, system, and related modules), plus
  module-backed blocks currently excluded from earlier stages (`zsh/stat`,
  `zsh/regex` in `C02`, and `zsh/parameter` introspection).
- **Stop condition:** `python3 tools/ztst_matrix_stage6.py validate --shell
  "$PWD/out/zsh-blood" --timeout 10` reports all unattended stage-6 blocks
  passing on `main` (or exact module/GPL/platform exclusions are recorded in a
  generated matrix), and earlier gates do not regress.

### Milestone 5: Interactive ZLE and completion (`X`, `Y`)

- **Gap:** `lineedit` v2 provides raw-mode editing, history, Unicode width,
  bracketed paste, kill ring, reverse search and simple path completion, but
  not a full ZLE. The standalone `completion/` package has a compsys-style
  matching/quoting/engine/`_arguments` core but is not in the workspace or
  wired into the editor; there is no `compinit`/`compdef`/`compadd` shell
  integration yet.
- **Scope:** `X` editing (keymaps/bindkeys, quote-aware boundaries, escaping,
  multiline editing, incremental parsing, highlighting, menu completion),
  `Y` completion (wire `completion/` into `lineedit`/shell, `compinit`,
  `compadd`, `_arguments`, quote-aware escaping, completion in tracked `PWD`
  after `cd`), and `fc`/full history expansion integration.
- **Stop condition:** extracted `X`/`Y` suites and PTY smoke tests pass on
  `main`, or each remaining interactive limitation has a versioned exclusion
  with rationale. Manual TTY smoke must not regress terminal restoration.

### Milestone 6: Startup, emulation, locales, and drop-in hardening

- **Status:** native zsh startup/logout ordering, CLI option flow, and the
  sh/ksh (`/etc/profile`, `$HOME/.profile`, expanded `$ENV`, Bourne option
  letters and `$-`) startup branch are implemented on `feat/emulate-startup`
  based on `main` `9eeb668`; `blood test` is 424 passed and the PTY startup
  gate compares sh/ksh invocation paths against `/usr/bin/zsh`.
- **Gap:** zwc precompiled startup files and the `zsh/newuser` module are not
  implemented; full sh/ksh/POSIX emulation edge cases, multibyte/UTF-8 locale
  edge cases, and broader signal/control behaviour remain incomplete.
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
