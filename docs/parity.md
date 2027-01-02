# Parity report

Measured against system zsh 5.9.3 by `tools/oracle.py` and `tools/ztst.py`.
Numbers in this file come from actual runs on the dates shown; never
aspirational. Re-run the commands at the bottom to reproduce every figure.

## Milestone 6 snapshot: `feat/milestone6-hardening` (2027-01-02)

Measured on host `bad-computer` with Blood 0.0.26 (`BLOOD_CPU=generic`,
release binary `out/zsh-blood`, sha256
`ed100730ba59805488c8cf0614f2d64cde151c05089e56799bd29af70872fdcd`) and
`/usr/bin/zsh` (installed `zsh 5.9.2`; sidecars were captured with zsh 5.9.3
as recorded in each `.expected.json`).

| Gate | Command | Result |
| --- | --- | --- |
| Type/ownership check | `blood check` | ok |
| Blood tests | `blood test` | **584 passed**, 0 failed/refused |
| Milestone 6 matrix (locale/emulation/startup/hardening) | `LOCPATH=/tmp/ai-agent/locales python3 tools/milestone6_matrix.py validate --shell "$PWD/out/zsh-blood" --timeout 10` | **178/178** pass, 0 fail (`M01locale` 135/135, `M02emulation` 23/23, `M03startup` 12/12, `M04hardening` 8/8) |
| Milestone 6 oracle self-check | same command with `--shell /usr/bin/zsh` | **178/178** pass, 0 fail |
| Differential corpus | `python3 tools/oracle.py --shell out/zsh-blood --oracle /usr/bin/zsh --timeout 2` | **137/137** pass, `gate_failures=0` |
| Mandatory extracted ztst | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --timeout 3 --jobs 2` | **209/209** pass (`A03` 11/11, `A04` 78/78, `A06` 103/103, `A07` 17/17) |
| Next-stage extracted ztst | `--cases-dir tests/ztst_cases_next --timeout 2` | **300/300** pass |
| `A01/A02/A05` extracted ztst | `--cases-dir tests/ztst_cases_a01_a05 --timeout 10` | **163/163** pass (`A01` 108/108, `A02` 16/16, `A05` 39/39) |
| Stage 3 matrix | `python3 tools/ztst_matrix_stage3.py validate --shell out/zsh-blood --timeout 10` | **667/667** pass, 0 fail, 0 missing |
| Stage 4 matrix | `python3 tools/ztst_matrix_stage4.py validate --shell out/zsh-blood --timeout 10` | **165/166** pass, 1 fail (`D01prompt-01` host-dependent `%M`/`%m` `acer-archlinux` sidecar vs `bad-computer`; pristine baseline `4d940ba` fails identically) |
| Stage 5 matrix | `python3 tools/ztst_matrix_stage5.py validate --shell out/zsh-blood --timeout 10` | **23/23** pass (`A09` 2/2, `Z01` 3/3, `Z02` 6/6, `Z03` 12/12) |
| Stage 6 `V` modules / `P01` | `python3 tools/ztst_matrix_stage6.py validate --shell out/zsh-blood --timeout 5` | **230/278** pass, 48 fail; determinism 278/278 (`V01` 22/40, `V02` 61/61, `V03` 10/11, `V04` 21/24, `V05` 23/23, `V06` 0/5, `V07` 12/12, `V08` 2/2, `V09` 14/15, `V10` 6/24, `V11` 29/29, `V12` 12/14, `V13` 6/6, `V14` 12/12) |
| PTY smoke / completion / compsys | `app/tests/pty_smoke.py`, `pty_completion.py`, `pty_compsys.py` with `out/zsh-blood` | `PTY SMOKE OK`, `PTY COMPLETION OK`, `PTY COMPSYS OK` |
| PTY job control / polish | `app/tests/pty_job_control.py`, `pty_job_control_polish.py` with `out/zsh-blood` | `pty_job_control: OK`, `PTY JOB CONTROL POLISH OK` |

Milestone 6 changes measured above:

- **Locale matrix (M01, 135 cases).** `Env.locale_utf8` is derived from
  `LC_ALL`/`LC_CTYPE`/`LANG` (C/POSIX single-byte vs UTF-8 multibyte) and is
  refreshed when those parameters are assigned/unset after startup. Covers
  `${#s}`, scalar subscripts/ranges/assignment, `${(s::)}`, `printf` widths,
  POSIX classes in `[[ ]]` and `case`, ANSI-C `\u`/`\U`/`\x`/`\M-`, brace
  ranges and `${options[multibyte]}` in `C`, `POSIX`, `C.UTF-8`,
  `en_US.UTF-8`, `pl_PL.UTF-8`.
- **Emulation matrix (M02, 23 cases).** `emulate zsh/sh/ksh/csh`, `-R`, `-o`,
  `+o`, `-c` restore semantics, unknown mode diagnostics, KSH_ARRAYS indexing,
  SH_WORD_SPLIT, options association, and POSIX classes after `emulate`.
- **Startup matrix (M03, 12 cases).** ZDOTDIR startup ordering (non-login,
  login, `-f`, `-d`, `-n`, interactive login), sh/ksh emulation startup
  (`--emulate sh|ksh`, `-d` rejection), mid-chain `unsetopt RCS`, and a
  precompiled `.zshenv.zwc` newer than its source being loaded instead of the
  source file.
- **Hardening matrix (M04, 8 cases).** Readonly target rejection in `for`,
  `select`, direct and prefix assignments and `typeset`; hidden internal
  `__zshb_*` state (`${+__zshb_depth}` etc. expand as unset, never exported);
  `zsh/parameter` options introspection. `CONTINUE_ON_ERROR` now lets failed
  assignments continue (matching zsh) while `${x:?}`/bad substitution remain
  fatal.
- **Performance/regression fix found during M6 validation.** Syncing the
  `options` associative array on every command made simple loops ~40x slower
  and caused Z01/A01/A05 timeouts; `options` is now synced at bootstrap and
  after option-mutating builtins (`setopt`/`unsetopt`/`emulate`, local-option
  restore), and stage 5 is back at 23/23 with stage 3 at 667/667.
- **Environment notes.** The host ships `zsh 5.9.2` (not 5.9.3) and has no
  system `pl_PL.UTF-8`; the matrix run above used a private `localedef` tree
  (`LOCPATH=/tmp/ai-agent/locales`) for `C.UTF-8`, `en_US.UTF-8` and
  `pl_PL.UTF-8`. Without `LOCPATH`, the 18 `M01locale-pl_PL.UTF-8-*` cases
  cannot load that locale on this host and are environment-bound. Stage 4's
  `D01prompt-01` failure is likewise a hostname mismatch present on pristine
  baseline `4d940ba`.

## Stage 3 completion snapshot: `main` `8c6032d` (2027-01-02)

Measured after PR #1 merged (`feat/s3-integration`, head `4f6014e`, merge
commit `8c6032d`). The merged tree is byte-identical to the tested PR head
(`git diff 4f6014e 8c6032d` empty). A fresh release binary was built from
`main` with Blood 0.0.26.

| Gate | Command | Result on `main` `8c6032d` |
| --- | --- | --- |
| Type/ownership check | `blood check` | ok |
| Blood tests | `blood test` on the identical PR head; CI Blood job on `4f6014e` | **584 passed**, 0 failed/refused |
| Differential corpus | `python3 tools/oracle.py --shell out/zsh-blood --oracle /usr/bin/zsh --timeout 2` | **137/137** pass, `gate_failures=0` |
| Mandatory extracted ztst | `ztst_candidate_report.py --timeout 2` | **209/209** pass |
| Next-stage extracted ztst | `ztst_candidate_report.py --cases-dir tests/ztst_cases_next --timeout 2` | **300/300** pass |
| `A01/A02/A05` extracted ztst | `ztst_candidate_report.py --cases-dir tests/ztst_cases_a01_a05 --timeout 5` | **163/163** pass |
| Stage 3 matrix | `ztst_matrix_stage3.py validate --timeout 10` | **667/667** pass, 0 fail, 0 missing |
| Stage 4 matrix | `ztst_matrix_stage4.py validate --timeout 10` | **166/166** pass, 0 fail, 0 missing |
| Stage 5 matrix | `ztst_matrix_stage5.py validate --timeout 10` | **23/23** pass, 0 fail, 0 missing |

Stage 3 by source file: B11 6/6, B13 3/3, D02 74/74, D03 20/20, D04 242/242,
D05 20/20, D06 37/37, E01 93/93, E03 14/14; the earlier B01/B02/B04-B10/B12
cases were already green and are included in the 667 total. The final
candidate report from the identical PR head was also **667/667 pass at
timeout 10** (`/tmp/ai-agent/stage3-final/report-final.json`).

PR #1 received a final CodeRabbit review on `4f6014e` with no Major/blocking
findings; remaining Minor items are tracked for separate follow-up PRs.
The CI `Oracle harness self-check` job remains red on the hosted Ubuntu
runner because that runner supplies zsh 5.9 while the sidecars and local
oracle are zsh 5.9.3; the same `265/301 pass, 2 fail, 34 missing` result
occurs on unmodified `main` `85ca2dc` (CI run `53152995556`). Local
`/usr/bin/zsh` 5.9.3 matrix validation and all candidate gates above are
green.

## Previous current snapshot: `main` `09c6d42` (2026-12-31)

Measured on branch `feat/stage7-baseline` at commit `09c6d42`, whose shell
code is identical to `35db9fa` (the fuzz-found robustness and parity fixes
`0dd3f7a` and compsys-style completion builtins `2fc61fe` on top of
`c9489ed`) plus CI corpus coverage `03ad667`. All gates below were re-run
with a fresh Blood 0.0.26 release binary; the stage-7 candidate baseline is
now measured (previously unrecorded). The compsys branch snapshot below and
the `1a51237` release snapshot are retained as history; this section
supersedes them.

| Gate | Command | Result on `main` `09c6d42` |
| --- | --- | --- |
| Type/ownership check | `blood check` | ok |
| Blood tests | `blood test` | **523 passed**, 0 failed/refused |
| Differential corpus | `python3 tools/oracle.py --shell out/zsh-blood --oracle /usr/bin/zsh --timeout 2` | **137/137** pass |
| Mandatory extracted ztst | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --timeout 2` | **209/209** pass |
| Next-stage extracted ztst | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --cases-dir tests/ztst_cases_next --timeout 2` | **300/300** pass |
| `A01/A02/A05` extracted ztst | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --cases-dir tests/ztst_cases_a01_a05 --timeout 5` | **163/163** pass |
| Stage 3 | `python3 tools/ztst_matrix_stage3.py validate --shell "$PWD/out/zsh-blood" --timeout 5` | **623/667** pass (44 remaining; 9 documented exclusions) |
| Stage 4 | `python3 tools/ztst_matrix_stage4.py validate --shell "$PWD/out/zsh-blood" --timeout 5` | **166/166** pass |
| Stage 5 | `python3 tools/ztst_matrix_stage5.py validate --shell "$PWD/out/zsh-blood" --timeout 5` | **23/23** pass |
| Stage 6 | `python3 tools/ztst_matrix_stage6.py validate --shell "$PWD/out/zsh-blood" --timeout 5` | **92/278** candidate pass (186 remaining; 14 documented exclusions; repeat-run determinism 275/278) |
| Stage 7 interactive/PTY corpus | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --cases-dir tests/ztst_cases_stage7 --timeout 15 --jobs 8` | **0/314** candidate pass (baseline; W02 0/11, W03 0/3, X02 0/94, X03 0/9, X04 0/12, Y01 0/30, Y02 0/58, Y03 0/97; primary categories timeout=283, missing builtin/command=30, stdout mismatch=1); corpus extracted and oracle-validated **314/314** |
| PTY smoke / completion / compsys | `python3 app/tests/pty_smoke.py out/zsh-blood`, `python3 app/tests/pty_completion.py out/zsh-blood`, `python3 app/tests/pty_compsys.py out/zsh-blood` | `PTY SMOKE OK`, `PTY COMPLETION OK`, `PTY COMPSYS OK` |
| PTY job control / polish | `python3 app/tests/pty_job_control.py out/zsh-blood`, `python3 app/tests/pty_job_control_polish.py out/zsh-blood` | `pty_job_control: OK`, `PTY JOB CONTROL POLISH OK` |

Every extracted case set above is also oracle-validated against
`/usr/bin/zsh` 5.9.3: 209/209, 300/300, 163/163, 667/667, 166/166, 23/23,
278/278 (stage 6), and 314/314 (stage 7). Exact excluded block IDs and
reasons are in `docs/ztst/matrix*.md`.

The fuzz merge (`0dd3f7a`) hardens lexing/parsing, expansion, diagnostics and
builtins: numeric-range `case` patterns, unbraced multi-digit positional
parameters, `$@` quoting and empty positionals, readonly redirection,
unset/unalias diagnostics, deep-nesting recursion limits, heredoc EOF and
trailing-pipeline parse errors. It adds 12 Blood tests and three fuzz seeds
(58-60); stage 3 moves from 622/667 to 623/667. The compsys-only branch
snapshot below measured 622/667; merged `main` measures 623/667.

The compsys merge (`2fc61fe`) adds `compinit`/`compdef`/`compadd`/`compset`,
a scripted Tab completion driver, and `_files`/`_directories`/`_commands`/
`_arguments` builtin fallbacks, covered by `app/tests/pty_compsys.py`. It is a
practical subset, not full compsys: minimal `compinit`, no `zstyle`, no
fpath/autoload loading of zsh's completion library, and no full `_arguments`
state machine. `compadd` `-Q`/`-U`/`-o`/`-W` are accepted as no-ops.

Interactive job control remains on `main` with all five PTY gates green
(smoke, completion, compsys, job control, and job-control polish).

Open gaps at this snapshot, kept explicit:

- **Stage 3: 44 of 667 extracted cases still fail** (623/667 at timeout 5),
  measured on the `09c6d42` release binary. The residual clusters remain
  active parity work.
- **Stage 6: 186 of 278 candidate cases still fail** (92/278 at timeout 5,
  repeat-run determinism 275/278); loadable modules such as `zpty`, `pcre`,
  `db/gdbm`, `zsh/regex`, and `zsh/zprof` are not implemented, so `V`-module
  candidate parity is active.
- **Stage 7: candidate baseline is 0/314 at timeout 15** (measured on
  `09c6d42` with the standalone reporter, `--jobs 8`; full JSON/Markdown in
  [`docs/ztst/candidate-report-stage7.json`](ztst/candidate-report-stage7.json)
  / [`docs/ztst/candidate-report-stage7.md`](ztst/candidate-report-stage7.md),
  triage in [`docs/ztst/stage7-triage.md`](ztst/stage7-triage.md)). Every
  interactive/PTY script probes `zmodload zsh/zpty`; the candidate has no
  `zpty` module or builtin, so the harness helpers are never defined: W02/W03
  and X04 fail immediately with `command not found: zpty_start`-style
  diagnostics, while X/Y enter the 20s `zb_zpty_wait` loop and hit the
  reporter's 15s timeout (122 cases have stderr suppressed by generated
  carried-state setup/redirects). Downstream layers required after `zpty`
  include `bindkey`/keymaps and ZLE widgets (`X02`/`X03`),
  `region_highlight` (`X04`), and full compsys (`Y01`-`Y03`). One secondary
  X03 multibyte skip-path mismatch (`X03-06`) is independent of `zpty`.
- **Interactive job control:** monitor job control and the polish pass
  (`4e5d004`) are on `main` with PTY gates green; the terminal foreground
  process-group handoff (foreground Ctrl-Z), asynchronous notifications while
  a line is being edited, and independent per-stage pipeline wait statuses
  remain deferred.

## Compsys merge snapshot (historical): `feat/merge-compsys2` (2026-12-31)

Measured after cherry-picking `a019e57` (`88bda81`: compsys builtins: `compinit`, `compdef`,
`compadd`, `compset`, scripted Tab completion driver in `exec`/`app`/`lineedit`,
`_files`/`_directories`/`_commands`/`_arguments` builtin fallbacks,
`completion/src/shellpos.blood`, and the hash-based matcher dedupe) onto `main`
`c9489ed` (which includes the stage-3 parity fixes from `9e5fb23`/`c9489ed`).
Every gate below is from this worktree with a fresh release binary; all
numbers match or extend the `main` `1a51237` snapshot.

| Gate | Command | Result |
| --- | --- | --- |
| Type/ownership check | `blood check` | ok |
| Blood tests | `blood test` | **511 passed**, 0 failed/refused (489 baseline + 22 compsys/lineedit) |
| Differential corpus | `python3 tools/oracle.py --shell out/zsh-blood --oracle /usr/bin/zsh --timeout 2` | **137/137** pass |
| Mandatory extracted ztst | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --timeout 2` | **209/209** pass |
| Next-stage extracted ztst | `--cases-dir tests/ztst_cases_next --timeout 2` | **300/300** pass |
| `A01/A02/A05` extracted ztst | `--cases-dir tests/ztst_cases_a01_a05 --timeout 5` | **163/163** pass |
| Stage 3 | `python3 tools/ztst_matrix_stage3.py validate --shell "$PWD/out/zsh-blood" --timeout 5` | **622/667** pass |
| Stage 4 | `python3 tools/ztst_matrix_stage4.py validate --shell "$PWD/out/zsh-blood" --timeout 5` | **166/166** pass |
| Stage 5 | `python3 tools/ztst_matrix_stage5.py validate --shell "$PWD/out/zsh-blood" --timeout 5` | **23/23** pass |
| Stage 6 | `python3 tools/ztst_matrix_stage6.py validate --shell "$PWD/out/zsh-blood" --timeout 5` | **92/278** pass (repeat-run determinism 275/278) |
| PTY smoke / completion / compsys | `app/tests/pty_smoke.py`, `pty_completion.py`, `pty_compsys.py` | `PTY SMOKE OK`, `PTY COMPLETION OK`, `PTY COMPSYS OK` |
| PTY job control / polish | `app/tests/pty_job_control.py`, `pty_job_control_polish.py` | `pty_job_control: OK`, `PTY JOB CONTROL POLISH OK` |
| `lineedit` standalone workspace (`lineedit` + `completion`) | `blood check --all-errors`, `blood test --all-errors` | ok; **62/62** passed |

The compsys layer is a practical subset, not full compsys: no `zstyle`, no
fpath/autoload loading of zsh's completion library, and no full `_arguments`
state machine. `compadd` `-Q`/`-U`/`-o`/`-W` are accepted as no-ops.

## Release snapshot: `main` `1a51237` (2026-12-31)

Measured state of `main` at commit `1a51237` (the launch-soundtrack commit on
top of the job-control polish `4e5d004`, the stage-7 corpus `b5183fb`, and the
completion integration). This was the release-snapshot record before the
stage-3, compsys and fuzz merges; historical sections further down retain
their original dates and numbers.

| Gate | Command | Result on `main` `1a51237` |
| --- | --- | --- |
| Type/ownership check | `blood check` | ok |
| Blood tests | `blood test` | **476 passed**, 0 failed/refused |
| Differential corpus | `python3 tools/oracle.py --shell out/zsh-blood --oracle /usr/bin/zsh --timeout 2` | **137/137** pass (0 fail, 0 skipped, 2 historical exclusion tags still pass, `gate_failures=0`) |
| Mandatory extracted ztst (`A03/A04/A06/A07`) | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --timeout 2` | **209/209** pass |
| Next-stage extracted ztst (`B03/C01/C02/C04/D08/D09`) | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --cases-dir tests/ztst_cases_next --timeout 2` | **300/300** pass |
| `A01/A02/A05` extracted ztst | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --cases-dir tests/ztst_cases_a01_a05 --timeout 5` | **163/163** pass |
| Stage 3 extracted ztst | `python3 tools/ztst_matrix_stage3.py validate --shell "$PWD/out/zsh-blood" --timeout 5` | **510/667** pass (157 remaining; 9 documented exclusions) |
| Stage 4 extracted ztst | `python3 tools/ztst_matrix_stage4.py validate --shell "$PWD/out/zsh-blood" --timeout 5` | **166/166** pass (6 documented exclusions) |
| Stage 5 extracted ztst (`A09`, `Z01`-`Z03`) | `python3 tools/ztst_matrix_stage5.py validate --shell "$PWD/out/zsh-blood" --timeout 5` | **23/23** pass (14 `W02`/`W03` job-control blocks excluded; they are extracted in stage 7) |
| Stage 6 `V` modules / `P01` | `python3 tools/ztst_matrix_stage6.py validate --shell "$PWD/out/zsh-blood" --timeout 5` | **92/278** candidate pass (186 remaining; 14 documented exclusions) |
| Stage 7 interactive/PTY corpus | `python3 tools/ztst_matrix_stage7.py` | **314** extracted and oracle-validated **314/314**; candidate parity not measured at this snapshot (baseline later measured **0/314** on `09c6d42`) |
| PTY smoke | `python3 app/tests/pty_smoke.py out/zsh-blood` | `PTY SMOKE OK` |
| PTY completion | `python3 app/tests/pty_completion.py out/zsh-blood` | `PTY COMPLETION OK` |
| PTY job control | `python3 app/tests/pty_job_control.py out/zsh-blood` | `pty_job_control: OK` |
| PTY job-control polish | `python3 app/tests/pty_job_control_polish.py out/zsh-blood` | `PTY JOB CONTROL POLISH OK` |

Every extracted case set above is also oracle-validated against
`/usr/bin/zsh` 5.9.3: 209/209, 300/300, 163/163, 667/667, 166/166, 23/23,
278/278 (stage 6), and 314/314 (stage 7). Exact excluded block IDs and
reasons are in `docs/ztst/matrix*.md`.

Open gaps at this snapshot, kept explicit:

- **Stage 3: 157 of 667 extracted cases still fail** (510/667 at timeout 5);
  cluster work continues to be tracked as active parity, not a finished gate.
- **Stage 6: 186 of 278 candidate cases still fail** (92/278 at timeout 5);
  loadable modules such as `zpty`, `pcre`, `db/gdbm`, `zsh/regex`, and
  `zsh/zprof` are not implemented, so `V`-module candidate parity is active.
- **Stage 7 at this snapshot (historical):** candidate parity was not
  measured yet when this snapshot was recorded; the baseline was later
  measured at **0/314** on `09c6d42` (see the current snapshot above and
  `docs/ztst/stage7-triage.md`).
- **Interactive job control:** monitor job control and the polish pass
  (`4e5d004`) are on `main` with PTY gates green; the terminal foreground
  process-group handoff (foreground Ctrl-Z), asynchronous notifications while
  a line is being edited, and independent per-stage pipeline wait statuses
  remain deferred.

## Main `dda4410` update (2026-12-31)

After the `c41a544` snapshot below, `main` gained:

- `be5ba17` stage-4 follow-up (D01 prompt, D07 multibyte, W01 history), with
  stage 4 recorded at **166/166** on `main` `dda4410` merge results (same 6
  documented exclusions).
- Stage 3 recorded at **508/667** on `main` `dda4410` merge results (same 9
  documented exclusions; was 501/667 at `c41a544`).
- `a6b3fc9` stage-6 `V`-module / `P01` extraction: **278** standalone cases
  with zsh 5.9.3 sidecars, oracle-validated **278/278** and repeat-run
  determinism **278/278**, with 14 documented exclusions. Candidate parity
  against zsh-blood has not been recorded yet.
- `0423dab` standalone `completion/` package (not in `workspace.blood` yet),
  `dda4410` `lineedit` v2 (ZLE keys, Unicode width, paste, search, kill ring),
  and `e466c34` Blood cache path move to `/mnt/remote-cache/blood-cache`.

The stage 3/4/6 figures above are recorded merge results; they were not
re-run during this docs-only refresh. The `c41a544` table below is the last
full recorded measurement (including `blood test`, corpus, and earlier ztst
sets), and historical sections further down retain their original dates and
numbers. Re-run the commands below on current `main` before quoting newer
counts.

## Previous milestone: measured on `main` `c41a544` (2026-12-31)

This is the current measured snapshot for `main` at commit `c41a544`
(2026-12-31) with a fresh Blood 0.0.26 release binary. Historical baseline
sections below are retained as written; where they disagree with this section,
this section is newer.

| Gate | Result on `main` `c41a544` |
| --- | --- |
| `blood check` | ok |
| `blood test` | **384 passed**, 0 failed/refused |
| Differential corpus (`tests/corpus/`) | **137/137** pass, 0 fail, 0 skipped, 2 historical excluded tags still pass, `gate_failures=0` |
| Mandatory extracted ztst (`A03/A04/A06/A07`) | **209/209** pass (`A03` 11/11, `A04` 78/78, `A06` 103/103, `A07` 17/17) |
| Next-stage extracted ztst (`B03/C01/C02/C04/D08/D09`) | **300/300** pass (`C02` 55/55; 4 module-dependent exclusions) |
| `A01/A02/A05` extracted ztst | **163/163** pass (`A01` 108/108, `A02` 16/16, `A05` 39/39; 3 exclusions) |
| Stage 3 extracted ztst (`B01`/`B02`/`B04`-`B13`, `D02`-`D06`, `E01`, `E03`) | **501/667** pass (166 remaining; 9 exclusions) |
| Stage 4 extracted ztst (`C03`, `C05`, `D01`, `D07`, `E02`, `W01`) | **111/166** pass (55 remaining; 6 exclusions) |
| Stage 5 extracted ztst (`A09`, `Z01`-`Z03`) | **23/23** pass (14 `W02`/`W03` job-control blocks excluded) |
| Stage 6 `V` modules | not extracted on `main`; extraction in progress |

All extracted case sets are independently oracle-validated against
`/usr/bin/zsh` 5.9.3: 209/209, 300/300, 163/163, 667/667, 166/166, and 23/23.
Exact excluded block IDs and reasons are in `docs/ztst/matrix*.md`.

**In-flight work is not included above.** Stage 3 remaining cluster work,
stage 4 prompt/multibyte/history follow-up work (for example on
`feat/merge-stage4-rem`), and stage 6 `V`-module extraction (for example on
`feat/next-stage6`) are on other branches and were not merged into `main` at
`c41a544`. Re-measure after those branches land before quoting newer numbers.

### Reproduce the current gates

From the repository root with Blood 0.0.26 on `PATH`:

```sh
export PATH="$HOME/.blood/toolchains/v0.0.26:$PATH"
export BLOOD_CACHE_DIR=/mnt/remote-cache/blood-cache
flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3 \
  env BLOOD_JOBS=1 blood check
flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3 \
  env BLOOD_JOBS=1 blood test
flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3 \
  env BLOOD_JOBS=1 blood build app.main --release -o out/zsh-blood

# Differential corpus
python3 tools/oracle.py --shell out/zsh-blood --oracle /usr/bin/zsh --timeout 2

# Mandatory extracted ztst (A03/A04/A06/A07)
python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --timeout 2

# Next-stage extracted ztst (B03/C01/C02/C04/D08/D09)
python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" \
  --cases-dir tests/ztst_cases_next --timeout 2

# A01/A02/A05 extracted ztst
python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" \
  --cases-dir tests/ztst_cases_a01_a05 --timeout 10

# Stage 3/4/5 extracted ztst (use matrix validators for their normalization)
python3 tools/ztst_matrix_stage3.py validate --shell "$PWD/out/zsh-blood" --timeout 10
python3 tools/ztst_matrix_stage4.py validate --shell "$PWD/out/zsh-blood" --timeout 10
python3 tools/ztst_matrix_stage5.py validate --shell "$PWD/out/zsh-blood" --timeout 10

# REPL/PTY smoke and reporter self-test
python3 app/tests/pty_smoke.py out/zsh-blood
python3 tools/ztst_candidate_report.py --self-test
```

Oracle self-check commands (must be green against `/usr/bin/zsh`):

```sh
python3 tools/oracle.py --shell /usr/bin/zsh --oracle /usr/bin/zsh
python3 tools/ztst_matrix.py validate --shell /usr/bin/zsh
python3 tools/ztst_matrix_next.py validate --shell /usr/bin/zsh
python3 tools/ztst_matrix_a01_a05.py validate --shell /usr/bin/zsh
python3 tools/ztst_matrix_stage3.py validate --shell /usr/bin/zsh
python3 tools/ztst_matrix_stage4.py validate --shell /usr/bin/zsh
python3 tools/ztst_matrix_stage5.py validate --shell /usr/bin/zsh
```

## Measurement environment

| Item | Value |
| --- | --- |
| Measured | 2026-12-30 16:28 UTC (17:28 CET) |
| Host | Linux 7.3.11-zen1-2-zen x86_64 |
| Reference / host zsh | `/usr/bin/zsh` -> `zsh 5.9.3 (x86_64-pc-linux-gnu)` |
| Upstream ztst source | `/home/hakergeniusz/Projects/zsh-blood/zsh-source/Test` (zsh 5.9.3, read-only reference; **not** vendored into this repo) |
| Candidate stub | `/home/hakergeniusz/Projects/zsh-blood/out/zsh-blood`, 149896 bytes, sha256 prefix `49bf195721e7f7d4c98b…` |
| Stub behaviour | prints `zsh-blood: execution not implemented yet` on stderr, exits 2 for `-c`, `-f script`, and ztst invocation |
| Worktree | `/var/tmp/zshblood-tests`, branch `feat/tests`, HEAD `2e4bed2` |

The stub was copied to `out/zsh-blood` inside this worktree for the default
oracle path; `out/` is gitignored. The Blood implementation was **not** built
during this test-agent pass (the existing stub was used as instructed).

## Harness delivered

- `tools/oracle.py` - stdlib-only differential runner.
  - Discovers `tests/corpus/**/*.sh` (fixture trees `*.d/` excluded).
  - Each run gets a fresh sandbox (`work/` cwd, `home/`, `script/` outside the
    cwd so globs cannot see the harness script), clean env
    (`PATH=/usr/local/bin:/usr/bin:/bin`, `LC_ALL=C`, `TZ=UTC`, fixed
    `HOME`/`TMPDIR`/`ZDOTDIR`, no startup files).
  - Compares exit code, stdout bytes, stderr bytes, timeout state and a
    filesystem snapshot (names/types/sizes/content hashes).
  - The only normalisation is the unavoidable per-run sandbox path:
    `work` -> `<WORK>`, `home` -> `<HOME>`, temp root -> `<SANDBOX>`, applied
    to stdout, stderr and hashed file contents. Listed in every JSON report.
  - Fixture dirs: `tests/corpus/<case>.sh.d/` contents are copied into the
    sandbox cwd (demonstrated by `source_simple.sh` + `source_simple.sh.d/`).
  - Sidecar metadata: `<case>.json` with `{"args": [...], "stdin": "...",
    "env": {...}}` (used by `posparams`, `shift_sh`, `options_simple`,
    `read_stdin`).
  - `tests/corpus/exclusions.json` documents known nondeterministic /
    unsupported cases. Excluded cases are still run and measured; only their
    failure is allowed to leave the gate red unless `--strict`.
    `--skip-excluded` skips them and counts them skipped.
  - `--quick` deterministic 24-case spread, `--filter`, `--timeout`,
    `--json`, `--verbose`, `--list-fixtures`. Original CLI flags preserved.
- `tools/ztst.py` - adapter for zsh's own `Test/runtests.zsh` + `ztst.zsh`.
  - Invokes host `/usr/bin/zsh +Z -f <Test>/runtests.zsh` with
    `ZTST_exe=<candidate abs path>`, `ZTST_srcdir`, `ZTST_testlist`,
    `ZTST_continue=1`, `ZTST_verbose=1`.
  - One `.ztst` file per subprocess (per-file timeout/isolation). Per-file
    scratch cwd `<root>/Test` plus `<root>/Src/zsh` symlink to the candidate,
    satisfying tests that spawn `$ZTST_testdir/../Src/zsh`.
  - Parses `Running test:` / `Test successful.` / `Was testing:` events into
    per-block pass/fail/skip/error records, reconciled with static block
    enumeration from the `.ztst` file. Emits text + `--json`.
  - Detects the runtests exit-2-means-skip quirk: when the candidate cannot
    even start `ztst.zsh` (the stub exits 2), the file is classified `error`,
    not silently counted as upstream-style skip.
  - `--files` accepts IDs/prefixes/paths, default slice `A03,A04,A06,A07`;
    `--continue-on-fail` (default on), `--stop-on-first-failure`,
    `--timeout`, `--list`, `--keep-scratch`.
- `tools/check.sh [candidate]` - quick corpus subset + A03 ztst smoke;
  exits non-zero if either gate is red. Self-check with `/usr/bin/zsh`
  measured green; against the stub measured red (rc=1).

## Measured totals (at a glance)

- Own corpus, system zsh vs system zsh: **137/137 pass** (0 fail; 2
  excluded-but-passing; `--quick` 24/24; `--skip-excluded` 135 pass + 2 skip).
- Own corpus, stub `out/zsh-blood`: **0/137 pass**, 137 fail (gate failures
  135), every candidate run exits 2.
- ztst slice A03/A04/A06/A07, system zsh candidate: **209/209 blocks pass**
  across **4/4 files pass** (A03 11/11, A04 78/78, A06 103/103, A07 17/17).
- ztst slice, stub candidate: **0/209 blocks pass**, **209/209 error**,
  **4/4 files error**.

## 1. Own differential corpus (`tests/corpus/`)

**137 `.sh` cases**, all under `tests/corpus/basic/`, plus 4 sidecar JSON
files (3 argument/option sidecars plus one stdin sidecar) and 1 fixture
directory. Coverage: external commands and pipelines;
single/double/ANSI-C/backslash quoting; variables, assignments and parameter
forms (`${x}`, `:-`, `:+`, `#`, `##`, `%`, `${(P)}`, `${(q)}`, `:l`/`:u`);
positional params and `$?`/`$#`/`$@`/`$*`; `if/elif/else`, `for`, `while`,
`until`, `case` (patterns, `|`, `[Bb]`), `break`/`continue`; functions,
local/global scope, recursion, `return`; `exit`; builtins `echo`, `print`,
`printf`, `cd`, `pwd`, `set`/`setopt`, `unset`, `export`, `typeset`/`local`,
`shift`, `eval`, `.`/`source`, `alias`, `test`/`[`/`[[` (including `=~` and
globbing inside `[[`); arithmetic `$(( ))` and `(( ))` with assignment and
ternary operators; command substitution `$( )` and backticks; brace expansion
(`{a,b}`, `{1..10}`, steps, letter ranges); indexed arrays, `+=`, subscripts
and ranges, associative arrays; redirections (`>`, `>>`, `<`, `2>&1`, `>&2`,
`exec 3>`, `/dev/null`); quoted/unquoted heredocs; globbing (`*`, `?`, `[]`,
`[[:alpha:]]`, `null_glob`, `noglob`); IFS/`${=}`/`shwordsplit`; subshells and
brace groups; tilde/`$0`; pipeline status.

Scripts are hermetic: they create their own input files in the sandbox cwd,
use no `date`/`$RANDOM`/`$$`/`mktemp`, no `/etc`, `/tmp` or home paths, and
only LC_ALL=C external tools (`tr`, `wc`, `cat`, `head`, `cut`, `touch`,
`mkdir`, `ls`, `sh`).

### 1a. Harness self-check: system zsh as both oracle and candidate

Command (from `/var/tmp/zshblood-tests`):

```sh
python3 tools/oracle.py --shell /usr/bin/zsh --oracle /usr/bin/zsh \
  --json /tmp/ai-agent/zshblood-tests/final-zsh2.json
```

| Run | Total | Passed | Failed | Skipped | Excluded | Gate failures | Exit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full corpus | 137 | 137 | 0 | 0 | 2 | 0 | 0 |
| `--skip-excluded` | 137 | 135 | 0 | 2 | 2 | 0 | 0 |
| `--quick` | 24 | 24 | 0 | 0 | 1 tagged | 0 | 0 |

Determinism check: the full zsh-vs-zsh run was executed twice on the final
137-case corpus (`final-zsh.json` vs `final-zsh2.json`); the per-case
statuses, exit codes and normalised stdout/stderr/files payloads were
**byte-identical** between runs.

The two excluded cases (`time_sh.sh`, `bg_job.sh`) still passed in these
runs; they are excluded only as documented flake guards (CPU timing and
background scheduling).

### 1b. Stub candidate baseline (expected red)

Command:

```sh
python3 tools/oracle.py --shell out/zsh-blood --oracle /usr/bin/zsh \
  --timeout 5 --json /tmp/ai-agent/zshblood-tests/final-stub.json
```

| Total | Passed | Failed | Skipped | Excluded | Gate failures | Exit |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 137 | 0 | 137 | 0 | 2 | 135 | 1 |

Measured candidate behaviour across all 137 cases:

- candidate exit code distribution: `{2: 137}` (every case);
- stderr `zsh-blood: execution not implemented yet` on all 137;
- diff-field frequency: `exit` 137, `stderr` 137, `stdout` 133, `files` 16
  (the 16 filesystem diffs are exactly the cases where zsh creates output
  files and the stub creates none);
- 0 cases pass. This is the expected pre-implementation baseline and gives
  every future implementation a measured before/after.

## 2. Upstream ztst slice (`Test/*.ztst`)

### 2a. Adapter validation with system zsh as candidate (required first check)

```sh
python3 tools/ztst.py --candidate /usr/bin/zsh --files A03
# ZTST A03quoting.ztst: pass (11 pass / 0 fail / 0 skip / 0 error, 0.107s)
```

Full v0.1 slice with system zsh:

```sh
python3 tools/ztst.py --candidate /usr/bin/zsh \
  --files A03,A04,A06,A07 --timeout 120 \
  --json /tmp/ai-agent/zshblood-tests/ztst-slice-zsh.json
```

| File | Upstream title | Blocks measured | Pass | Fail | Skip/Error | File status |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| A03 | quoting | 11 | 11 | 0 | 0 | pass |
| A04 | redirect | 78 | 78 | 0 | 0 | pass |
| A06 | assign | 103 | 103 | 0 | 0 | pass |
| A07 | control | 17 | 17 | 0 | 0 | pass |
| **Slice total** |  | **209** | **209** | **0** | **0** | **4/4 pass** |

Note: `PLAN.md` estimates A04 at 76 cases; the actual zsh 5.9.3
`A04redirect.ztst` contains **78** column-0 status blocks, and the harness
reports all 78 successful. A03=11, A06=103, A07=17 match the plan exactly.

### 2b. Stub candidate through the ztst adapter

```sh
python3 tools/ztst.py --candidate out/zsh-blood \
  --files A03,A04,A06,A07 --timeout 30 \
  --json /tmp/ai-agent/zshblood-tests/ztst-slice-stub.json
```

| File | Blocks | Pass | Fail | Error | File status |
| --- | ---: | ---: | ---: | ---: | --- |
| A03 | 11 | 0 | 0 | 11 | error |
| A04 | 78 | 0 | 0 | 78 | error |
| A06 | 103 | 0 | 0 | 103 | error |
| A07 | 17 | 0 | 0 | 17 | error |
| **Total** | **209** | **0** | **0** | **209** | **4/4 error** |

The stub cannot parse/execute `ztst.zsh` (a large zsh script using
`zmodload zsh/parameter`, functions and parameter flags), so each file dies
at startup with the stub banner. Upstream `runtests.zsh` would label this
"1 skipped" and exit 0 because the stub exits 2; the adapter instead reports
`error` per file and per block and exits 1. Block-level ztst parity becomes
meaningful only once the candidate can run `ztst.zsh` itself.

## 3. v0.1 sprint gate scoreboard (measured)

| Area | Cases | zsh self-check | Stub candidate | Notes |
| --- | ---: | --- | --- | --- |
| Own differential corpus | 137 | 137/137 pass | 0/137 pass | 2 documented exclusions; gate failures 135 on stub |
| A03 quoting | 11 | 11/11 pass | 0/11 (harness error) | ztst adapter verified |
| A07 control | 17 | 17/17 pass | 0/17 (harness error) |  |
| A04 redirect | 78 | 78/78 pass | 0/78 (harness error) | plan estimated 76; actual file has 78 blocks |
| A06 assign | 103 | 103/103 pass | 0/103 (harness error) |  |

## 4. Exclusions (`tests/corpus/exclusions.json`)

| Case | Reason |
| --- | --- |
| `basic/time_sh.sh` | `time` reports real/user/sys seconds; inherently timing-dependent. Measured passing under zsh in this environment, excluded as a gate-flake guard. |
| `basic/bg_job.sh` | Background job scheduling can vary under load; `sleep 0` + `wait` is deterministic here but excluded as a guard. |

The same file records two corpus fixes where bash-isms were replaced by
native zsh forms (`${!x}` -> `${(P)x}`, `${msg@Q}` -> `${(q)msg}`); these are
not exclusions, just documented portability notes. No ztst blocks are
excluded by the adapter; upstream `%prep` skips would be reported as `skip`.

## 5. Reproduce

```sh
cd /var/tmp/zshblood-tests

# Harness self-check (must be all green):
tools/check.sh /usr/bin/zsh
python3 tools/oracle.py --shell /usr/bin/zsh --oracle /usr/bin/zsh
python3 tools/ztst.py --candidate /usr/bin/zsh --files A03,A04,A06,A07

# Candidate gate (red until the shell implements the slice):
tools/check.sh out/zsh-blood
python3 tools/oracle.py --shell out/zsh-blood --json oracle-report.json
python3 tools/ztst.py --candidate "$PWD/out/zsh-blood" \
  --files A03,A04,A06,A07 --json ztst-report.json

# Inner loop:
python3 tools/oracle.py --shell out/zsh-blood --quick --filter quote
```

## 6. Limitations

- The candidate is the early stub (exit 2, "execution not implemented yet");
  no Blood build was attempted by the test agent. All candidate-side numbers
  are therefore a measured zero baseline, not an implementation verdict.
- ztst block-level candidate results require the candidate to execute
  `ztst.zsh`; until then the adapter reports harness `error`, which is
  accurate but does not localise language gaps. The direct corpus oracle
  localises gaps per script as soon as the CLI can run `.sh` files.
- The ztst parser keys off `ZTST_verbose=1` event lines and column-0 status
  lines in zsh 5.9.3's `ztst.zsh`/`.ztst` format; a future zsh source bump
  should be re-validated with the system-zsh self-check.
- Normalisation covers only sandbox paths. Cases are designed to avoid other
  nondeterminism; any genuinely timing/random-dependent future case must be
  added to `exclusions.json` with a reason rather than loosening comparison.
- The corpus is differential (two real shells compared), not a library of
  hand-written expected outputs; the zsh self-check proves the harness is
  deterministic and the cases are valid zsh, while the stub run proves the
  harness detects a non-implementing candidate.

## Integration update 2026-12-30 (sprint midpoint)

The stub-only baseline is obsolete. Main now contains the integrated core
environment, syntax lexer/parser, expansion/arithmetic, execution engine,
extra builtin helpers, brace/glob helpers, CLI, fuzz seeds, CI, and the
extracted 209-case ztst matrix.

Measured at commit `a1da60f` with a release binary built from the integrated
syntax/exec/expand/glob code:

```text
blood test: 151 picked, 151 passed, 0 failed/refused
python3 tools/oracle.py --shell out/zsh-blood --timeout 2:
  total=137 passed=65 failed=72 excluded=2 gate_failures=70
```

The 72 failures are localized to integration gaps rather than missing
subsystems: exec still uses some local fallback expansion instead of the
real expand/glob/brace modules; command substitution output is not captured;
child cwd/redirection needs the real process cwd; several builtins are not
yet wired (`read`, `getopts`, `trap`, `alias`, `readonly`, `setopt`,
`ulimit`); and a few parser control-flow cases remain. The 209 extracted
ztst cases validate 209/209 against system zsh 5.9.3 and provide the next
fine-grained gate after the corpus is green.

Additional harnesses now on main:

```text
python3 tools/fuzz_diff.py --candidate /usr/bin/zsh --count 250 --seed 1
# 250/250 generated + 57 seeds pass under zsh
python3 tools/ztst_matrix.py validate --shell /usr/bin/zsh
# 209/209 extracted A03/A04/A06/A07 cases pass
```

These are harness/oracle self-checks, not candidate parity claims. Candidate
numbers must be regenerated after the parity-integration branch lands.

## Sprint result 2026-12-31

Main now passes the locked v0.1 mandatory differential corpus completely.
Measured with a fresh release binary built from commit `08c7d9f` plus the
emulate stub:

```text
python3 tools/oracle.py --shell out/zsh-blood --timeout 2:
  total=137 passed=137 failed=0 skipped=0 excluded=2 gate_failures=0
blood test: 312 passed, 0 failed/refused
```

The two tagged "excluded" cases (time/background) also pass in this run;
the exclusion tags remain only as historical flake guards.

Extracted ztst candidate status (honest next-stage baseline, not a v0.1
claim): `python3 tools/ztst_candidate_report.py --candidate out/zsh-blood`
reports **12/209 pass** (A03 0/11, A04 5/78, A06 2/103, A07 5/17). After
adding a minimal `emulate` stub, no case is blocked by a missing wrapper
command; failures are real next-stage semantics (array/slice assignment,
anonymous function invocation, fd variance, quoting/parser edge cases,
diagnostic wording), matching `docs/review-parity-final.md`.

## Current main baseline 2026-12-31 (worktree `feat/fin-harness`, `a15c92f`)

Measured in `/var/tmp/zshblood-fin-harness` at HEAD `a15c92f` with a fresh
release binary built from that commit (other agents are landing fixes on
concurrent branches, so these are a snapshot, not a final gate):

```sh
mkdir -p out
export PATH="$HOME/.blood/toolchains/v0.0.26:$PATH"
export BLOOD_CACHE_DIR=/mnt/remote-cache/blood-cache
flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3 \
  env BLOOD_JOBS=1 blood build app.main --release -o out/zsh-blood
# ok: built app.main -> out/zsh-blood (zsh-blood 0.1.0)
```

| Gate | Command | Result |
| --- | --- | --- |
| Full oracle | `python3 tools/oracle.py --shell out/zsh-blood --oracle /usr/bin/zsh --timeout 2 --json /tmp/ai-agent/zshblood-fin-harness/oracle-before.json` | `total=137 passed=137 failed=0 skipped=0 excluded=2 gate_failures=0` |
| Mandatory extracted ztst | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --timeout 2 --json /tmp/ai-agent/zshblood-fin-harness/ztst209-after.json` | **151/209 pass**, 58 fail |
| Next-stage extracted ztst | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --timeout 2 --cases-dir tests/ztst_cases_next --json /tmp/ai-agent/zshblood-fin-harness/ztst300-after.json` | **293/300 pass**, 7 fail |
| Next-stage matrix self-check | `python3 tools/ztst_matrix_next.py validate --shell "$PWD/out/zsh-blood"` | `TOTAL 293/300 pass, 7 fail, 0 missing` (B03 62/66, C01 73/73, C02 55/55, C04 49/52, D08 26/26, D09 28/28) |

Mandatory 209 by source (primary failure categories):

| Source | Passed | Failed | Failures |
| --- | ---: | ---: | --- |
| A03 quoting | 7/11 | 4 | stdout mismatch=4 |
| A04 redirection | 32/78 | 46 | stdout mismatch=28, stderr mismatch=11, parse error=4, missing builtin/command=3 |
| A06 assignment | 101/103 | 2 | stdout mismatch=2 |
| A07 control | 11/17 | 6 | stderr mismatch=5, stdout mismatch=1 |

Top remaining clusters:

- **A04 redirections (46 fail)**: `<>` and `<&` forms, heredoc parsing/
  line-continuation and expansion edge cases, fd-variable error messages.
- **A03 quoting edge cases (4 fail)**: metafied backslash, `RC_QUOTES`,
  embedded NUL in `$'...'`, extended minimal quoting.
- **A07 diagnostics/control (6 fail)**: `break`/`continue` outside loop and
  error cases, status from before an empty `for` loop.
- **A06 assignments (2 fail)**: `add to float` and save/restore of original
  value in temporary assignment.
- **Next stage B03/C04 (7 fail)**: B03 print 4 (high-numbered character
  `utf8_boundary` trap, sorting with embedded NULs, `print`/`printf -v`
  variable formatting, array-vs-scalar `typeset` prefix) and C04 funcdef 3
  (complex/string arguments to user-defined math functions, `whence -v` of
  zsh-style autoload missing the source path). C01/C02/D08/D09 are fully green.

Reporter normalization fix in `tools/ztst_candidate_report.py`: the runner
sandbox root and the case's own `mktemp` directory are collapsed to one
`<SANDBOX>` marker even when the expected sidecar retains a duplicated/
mis-prefixed chain such as `/tmp/ai-agent/<SANDBOX><SANDBOX>/...`.
`--self-test` checks the duplicate/single prefix cases and verifies a genuine
path difference is still kept. `python3 -m py_compile
tools/ztst_candidate_report.py` passes and `--self-test` reports `ok (4
checks)`.

C04funcdef-29 before/after (reporter on
`tests/ztst_cases_next/C04funcdef-29-whence-v-of-zsh-style-autoload`):

- Before the normalization fix, `/usr/bin/zsh` as candidate **failed**
  stdout (`expected='oops is a shell function from /tmp/ai-agent/<SANDBOX><SANDBOX>/funcdef.tmp/oops'`
  vs `actual='oops is a shell function from <SANDBOX><SANDBOX>/funcdef.tmp/oops'`);
  after the fix it **passes**.
- On the current `a15c92f` `zsh-blood` binary the case still **fails**
  genuinely: expected `'oops is a shell function from <SANDBOX>/funcdef.tmp/oops'`,
  actual `'oops\n'` (exit 0). This is a real candidate gap, not a
  normalization artifact.
- Full-run counts are unchanged by the reporter fix: mandatory **151/209**
  before and after; next-stage **293/300** before and after (the false
  mismatch only affected a correct candidate such as `/usr/bin/zsh`).

## Final sprint gate 2026-12-31

All locked v0.1 and next-stage extracted cases now pass on main with a fresh
release binary (`main` after merging `feat/fin-a04`, `feat/fin-next`,
`feat/fin-small`, and `feat/fin-harness`):

```text
python3 tools/oracle.py --shell out/zsh-blood --timeout 2
  total=137 passed=137 failed=0 skipped=0 excluded=2 gate_failures=0

python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --timeout 2
  TOTAL 209/209 pass, 0 fail
  A03 11/11, A04 78/78, A06 103/103, A07 17/17

python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" \
  --cases-dir tests/ztst_cases_next --timeout 2
  TOTAL 300/300 pass, 0 fail
  B03 66/66, C01 73/73, C02 55/55, C04 52/52, D08 26/26, D09 28/28

blood test: 312 passed, 0 failed/refused
blood check: ok
```

This completes the extracted ztst coverage for A03/A04/A06/A07 and
B03/C01/C02/C04/D08/D09. Remaining work is the later parity roadmap stages
(remaining ztst categories such as A01/A02/A05/A09, B01-B13, C03/C05,
D01-D07, E-series, V modules, W history/jobs, X ZLE, Y completion, Z helpers,
plus full locales/emulation) tracked in PLAN.md.

## A01/A02/A05 grammar, alias and execution stage 2026-12-31

Measured on branch `feat/next-a01-a05` from `main` `a9f06eb` with a fresh
Blood 0.0.26 release binary (`out/zsh-blood`):

- Upstream `Test/A01grammar.ztst` has **109** blocks, `A02alias.ztst` **18**,
  `A05execution.ztst` **39** (166 total; the task brief's 106/37 counts do not
  match this zsh 5.9.3 tree).
- Extracted standalone cases + zsh 5.9.3 sidecars:
  **163** (`A01` 108, `A02` 16, `A05` 39) under
  `tests/ztst_cases_a01_a05/`.
- Excluded, with exact IDs/reasons in `docs/ztst/matrix-a01-a05.md`:
  `A01#53` (nondeterministic custom `TIMEFMT` timing output), `A02#8` and
  `A02#9` (interactive `zsh -fis` + `fc -l` history).
- Oracle self-check: `python3 tools/ztst_matrix_a01_a05.py validate --shell /usr/bin/zsh --timeout 15`
  -> `TOTAL 163/163 pass, 0 fail, 0 missing`.
- Candidate parity: `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --cases-dir tests/ztst_cases_a01_a05 --timeout 10`
  -> `TOTAL 163/163 pass, 0 fail` (`A01 108/108`, `A02 16/16`, `A05 39/39`).
- Regression gates unchanged:
  - corpus `total=137 passed=137 failed=0 skipped=0 excluded=2 gate_failures=0`
  - mandatory extracted ztst `209/209 pass`
  - next-stage extracted ztst `300/300 pass`
  - `blood test`: `312 passed, 0 failed/refused`; `blood check`: `ok`.

Tool/report integration: `tools/ztst_matrix_a01_a05.py`,
`docs/ztst/matrix-a01-a05.{md,json}`,
`docs/ztst/candidate-report-a01-a05.{md,json}`. No upstream ztst blocks remain
unimplemented in these three categories beyond the three documented exclusions.


## Startup files and CLI option flow 2026-12-31

Merged onto `main` `dda4410` on branch `feat/merge-startup` with a fresh
Blood 0.0.26 release binary and `/usr/bin/zsh` 5.9.3 as oracle. The merge keeps
main's stage 4 prompt/multibyte/history behavior (`hist_state`, prompt, xtrace,
traps, line-buffered stdin, `prepare_env`), completion package, lineedit v2
REPL, and deterministic PTY smoke helpers alongside the startup/CLI changes:

- Implemented zsh 5.9.3 native startup/shutdown order: unconditional global
  `zshenv` (when commands execute), user `.zshenv`, login global/user
  `zprofile`, interactive global/user `zshrc`, login global/user `zlogin`,
  and interactive-login user then global `zlogout` before the `EXIT` trap.
  `-f` disables RCS (user files skipped, global `zshenv` still attempted);
  `-d` disables only GLOBAL_RCS; RCS/GLOBAL_RCS are re-checked before each
  file. Global config resolves `/etc/zsh` when present, else `/etc`. Missing
  files are ignored.
- CLI flags added/aligned: `-l`/`--login`, `-d`/`--no-globalrcs`,
  `-n`/`--noexec`, `-g`, long option-name mapping (`--verbose`, `--xtrace`,
  `--interactive`, `--noexec`, `--no-globalrcs`, `--no-rcs`, ...), dash-prefixed
  `argv[0]` login detection with `$0`, `SHLVL` creation/increment, and `$-`
  letters for login/interactive/RCS/GLOBAL_RCS/verbose/xtrace. Clusters
  `-lic` and `-fl` are covered; existing `-o`/`+o`, `--emulate`, and parse
  error diagnostics are unchanged.
- Blood tests: `blood check` ok and `blood test` **417 passed, 0 failed/refused**
  (main baseline 406 = 384 + 12 stage 4 + 10 lineedit; plus 11 new
  startup/CLI tests using temporary directories and an injectable global rc
  directory).
- Gates on the merged release binary: oracle **137/137**, mandatory extracted
  ztst **209/209**, next-stage **300/300**, `A01/A02/A05` **163/163** (timeout
  5; two A05 job/wait cases are near the 3s limit), stage 5 **23/23**, stage 4
  **166/166** at timeout 5, stage 3 **510/667** at timeout 5 (main baseline
  508/667), stage 6 **2/278**
  (baseline, V modules not implemented).
- PTY/app smoke: `python3 app/tests/pty_smoke.py out/zsh-blood` passes all
  3 gates (17 checks): existing lineedit/REPL checks with main's
  `consume_until` helper, non-TTY/-i checks, plus startup order vs
  `/usr/bin/zsh -d` for `-l`, `-d`, `-f`, `-n`/`--noexec`, script/stdin login
  startup, `-zsh` argv0 `$0`/`$-`, missing global files, and interactive login
  PTY sourcing `.zprofile`/`.zlogin` and running `.zlogout` on exit.
- Limitations: sh/ksh startup branch (`/etc/profile`, `.profile`, `$ENV`),
  zwc precompiled startup files, and verbose (`-v`) input echo are not
  implemented; `-v`/`-x`/`-g` set their option bits and `$-` letters while
  xtrace behavior comes from stage 4.

## sh/ksh emulation startup 2026-12-31

Implemented on branch `feat/emulate-startup` from `main` `9eeb668`, with a fresh
Blood 0.0.26 release binary and `/usr/bin/zsh` 5.9.3 as oracle:

- Invocation selects emulation before option parsing: `argv[0]` basenames
  `sh`/`ksh`/`bash`/`rsh` (including `/bin/sh` and leading login dash
  `-sh`/`-ksh`) and `--emulate sh|ksh` both enter sh/ksh emulation. `$0` keeps
  the invocation name, `ZSH_NAME` follows the shell basename, and `--emulate
  sh` keeps the default `zsh` name when invoked as zsh.
- Bourne option letters apply in sh/ksh mode: `-f` sets noglob (`GLOB` off)
  rather than `-RCS`; `-d`/`-g` are rejected as `<argv0>: bad option: -d/-g`;
  `-l`, `-i`, `-n`, `-u`, `-e`, `-x`, `-v`, `-C`, `-a`, `-b`, `-m`, `-p`,
  `-r`, `-s`, `-t`, `-T`, `-X` map to their ksh-letter options. `$-` uses the
  Bourne flag table when `SH_OPTION_LETTERS` is active, leaving native zsh
  output unchanged.
- sh/ksh startup matches zsh's `EMULATE_SH|EMULATE_KSH` branch: login sources
  `/etc/profile` then `$HOME/.profile` (ignoring `ZDOTDIR`); interactive shells
  source `$ENV` after parameter/arithmetic/command substitution expansion
  without tilde expansion, globbing, or field splitting; PRIVILEGED uses
  `/etc/suid_profile`; the branch is not gated by RCS/GLOBAL_RCS; `noexec`
  skips it. Interactive login logout sources `$HOME/.zlogout` (HOME, not
  ZDOTDIR) before the global zlogout when RCS/GLOBAL_RCS permit. Native zsh
  startup is unchanged and dispatched separately.
- Files changed: `app/src/main.blood`, `app/src/main_tests.blood`,
  `app/tests/pty_smoke.py`, `exec/src/exec.blood` (`zshb_expand_env_value`
  helper for `$ENV`), `expand/src/param_engine.blood` (`$-` Bourne letters),
  `README.md`, `PLAN.md`, `docs/parity.md`.
- Blood tests: `blood check` ok; `blood test` **424 passed, 0 failed/refused**
  (417 baseline + 7 new sh/ksh CLI/emulation/startup tests using temporary
  directories and injectable etc/global dirs).
- Gates on the fresh release binary: oracle **137/137**, mandatory extracted
  ztst **209/209**, next-stage **300/300**, `A01/A02/A05` **163/163** (timeout
  5), stage 5 **23/23**, stage 4 **166/166** (timeout 5), stage 3 **510/667**
  (timeout 5), stage 6 **2/278** at timeout 3 (determinism 278/278).
- PTY/app smoke: `python3 app/tests/pty_smoke.py out/zsh-blood` passes all
  3 gates, including the extended startup gate comparing isolated sh/ksh
  invocations against `/usr/bin/zsh`: argv0 `sh`/`ksh`/`-sh`, `--emulate
  sh|ksh`, `.profile` order, `$ENV` expansion (`$HOME`, `${HOME}`,
  `$(...)`, literal `~`/glob), interactive `$ENV`, login interactive
  profile+ENV+logout, Bourne `-f`/`-d` behavior and `$-`.
- Limitations: global `/etc/profile` cannot be replaced without root, so Blood
  unit tests inject a temporary etc dir and PTY login cases run the host
  `/etc/profile` alongside temporary HOME fixtures. On this host
  `/etc/profile.d/flatpak.sh` line 5 hits a pre-existing parser warning
  (`unterminated command substitution`) in candidate stderr; PTY login cases
  compare exit status, stdout and file order rather than that host-dependent
  stderr line. zwc precompiled startup files and the `zsh/newuser` module
  remain unimplemented, as do edge cases of full sh/ksh/POSIX emulation.
## Interactive job control polish 2026-12-31

Built on branch `feat/job-control-polish` from `fead04c` with a fresh Blood
0.0.26 release binary (`out/zsh-blood`):

- Interactive monitor semantics: the REPL sets `INTERACTIVE` and enables
  `MONITOR` on a TTY unless the option is already disabled; `setopt monitor`
  is rejected with `can't change option: monitor` only in non-interactive
  shells, while interactive `setopt`/`unsetopt monitor` toggle normally.
  `fg`/`bg` report `no job control in this shell.` when interactive monitor
  mode is unavailable, matching zsh 5.9.3 interactive prefixes (`fg: ...`)
  and non-interactive prefixes (`zsh:fg:1: ...`).
- Notifications at safe prompt boundaries: background starts print
  `[n] pid...` (all stage pids for pipelines); completion, stop and continue
  print zsh-formatted `[n]  mark status  cmd` lines before the next prompt
  (including `done`, `exit N`, signal labels, `suspended (signal)`,
  `continued`, and `long_list_jobs` pid inclusion). Empty-line prompt polling
  also drains idle jobs, and `TRAPCHLD` still fires on reaping.
- Formatting and specs: zsh status padding, marks, `jobs -l` multi-line
  pipeline layout, zsh-compatible `jobs -p` layout, `jobs -d` tilde pwd,
  `jobs -r/-s`, zsh's newest-first `%str`/`%?str` matching, and the existing
  `jobs -n` extension. `fg`/`bg` echo the job line, `bg` rejects already
  background jobs, and `fg` resumes stopped jobs before waiting.
- Background pipelines run as one job with one process per stage in a shared
  process group; stage pids are tracked in `$jobstates`/`jobs -l`/`jobs -p`,
  `$!` is the last stage pid, and group kill signals all stages.
- Tests: Blood unit tests for formatting, pipeline job params, monitor
  gating, and setopt gating; `app/tests/pty_job_control.py` updated for
  notifications; new `app/tests/pty_job_control_polish.py` compares
  notifications, pipeline listings, job specs/errors, monitor toggles and
  non-interactive error parity against `/usr/bin/zsh` 5.9.3 over a PTY, plus
  the `jobs -n` extension.

Measured gates (fresh release binary):

| Gate | Command | Result |
| --- | --- | --- |
| Blood check | `blood check app.main --all-errors` | ok |
| Blood tests | `blood test` (workspace) | **392 passed**, 0 failed/refused (138 executed, 254 cached) |
| Oracle corpus | `python3 tools/oracle.py --shell out/zsh-blood --timeout 2` | `total=137 passed=137 failed=0 skipped=0 excluded=2 gate_failures=0` |
| Mandatory ztst | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --timeout 2` | **209/209** pass |
| Next-stage ztst | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --cases-dir tests/ztst_cases_next --timeout 2` | **300/300** pass |
| A01/A02/A05 | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --cases-dir tests/ztst_cases_a01_a05 --timeout 5` | **163/163** pass |
| Stage 5 | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --cases-dir tests/ztst_cases_stage5 --timeout 5` | **23/23** pass |
| Stage 4 | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --cases-dir tests/ztst_cases_stage4 --timeout 5` | **111/166** pass (baseline unchanged) |
| Stage 3 | `python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" --cases-dir tests/ztst_cases_stage3 --timeout 5` | **501/667** pass (baseline unchanged) |
| PTY smoke | `python3 app/tests/pty_smoke.py out/zsh-blood` | PTY SMOKE OK |
| PTY job control | `python3 app/tests/pty_job_control.py out/zsh-blood` | pty_job_control: OK |
| PTY job polish | `python3 app/tests/pty_job_control_polish.py out/zsh-blood` | PTY JOB CONTROL POLISH OK |

Known limits kept explicit: foreground commands still run without a terminal
foreground-process-group handoff (so foreground Ctrl-Z and terminal job
control are not implemented), notifications are checked at command/prompt
boundaries rather than asynchronously while a line is being edited, pipeline
listings/notifications use the shared job status rather than independent
per-stage wait statuses, and `jobs -n` plus `disown -h/-a/-r` are zsh-blood
extensions that zsh 5.9.3 does not accept.
