# zsh-blood plan: a bounded zsh-compatible shell in Blood

## What this is

zsh-blood is a new shell written in Blood, aiming for observable parity with
zsh 5.9.3. The reference checkout lives at `zsh-source/` (zsh 5.9.3, permissive
MIT-style licence; some optional completion functions are GPL and are out of
scope). The system `zsh` 5.9.3 binary is the behavioural oracle.

This plan deliberately applies the lessons from Oxmpeg. The **long-term goal
is full parity with zsh 5.9.3 across all features**, built in staged,
independently finished wedges. The first wedge (v0.1) is a narrow, testable
slice of non-interactive zsh that can be finished and measured; later stages
extend parity area by area against the same oracle and test suite.

## First principle: define done before writing shell code

**Wedge promise (v0.1):**

> Execute non-interactive zsh 5.9.3 scripts and `-c` commands in the core
> language subset (grammar, quoting, redirections, assignments, pipelines,
> control flow, functions, parameter/arithmetic/command/brace expansion,
> basic globbing, and the core builtins below), with byte-identical stdout,
> stderr, exit status, and filesystem side effects against system zsh 5.9.3
> on the locked parity corpus.

**Hard stop condition for v0.1 (1.5-day sprint):**

- Mandatory locked slice: all non-skipped cases in `A03` (quoting, 11),
  `A07` (control, 17), and the core non-interactive cases of `A04`
  (redirections, 76) and `A06` (assignments, 103), minus an explicit,
  versioned exclusion list recorded in `docs/parity.md`.
- Plus the project's own differential corpus (at least 80 scripts) passes
  with zero diff, covering commands/pipelines, quoting, variables/positional
  params, control flow, functions, builtins (`echo`, `print`, `cd`, `set`,
  `unset`, `test`/`[[ ]]`, `export`, `.`/`source`, `eval`, `exit`/`return`),
  `$(( ))`, `$( )`, basic brace expansion, basic arrays/subscripts, exit
  codes, and redirections.
- Stretch (only after mandatory gate is green): `B03` (print, 66),
  `C01` (arith, 73), `C02` (cond, 55), `C04` (funcdef, 51), `D05` (array,
  20), `D06` (subscript, 36), `D08` (cmdsubst, 26), `D09` (brace, 28), and
  `D04` (parameter, 242).
- No "close enough" numbers: the report prints cases passed/failed/skipped and
  the exact failing commands.

**Explicitly deferred from v0.1 to later parity stages (do not start during
the 1.5-day sprint):** interactive line editing (ZLE), completion system,
history, job control/signals beyond simple `trap`, zsh modules (`zpty`,
`pcre`, `datetime`, `zmodload`, ...), full sh/ksh emulation, multibyte/UTF-8
edge cases, and other alphabet categories
(`W`, `X`, `Y`, `Z`, remaining `V` modules, etc.). These are part of the final
all-features parity target, just not part of v0.1. GPL-only completion
functions remain excluded from copied code; behavioural parity can still be
implemented in Blood without copying GPL completion code.

If a phase does not converge, **cut scope or stop**; do not extend the
deadline indefinitely.

## Licensing and reference boundary

- zsh's core licence is permissive (MIT-style) and allows use, modification
  and distribution with the copyright notice. If we translate code from
  `zsh-source/` into Blood, we are creating a derived work and must keep the
  zsh copyright/licence notice and avoid GPL-only completion functions.
- The implementation is written in Blood against zsh behaviour, documentation,
  and tests. `zsh-source/` and system `zsh` are behavioural references and test
  oracles. Do not paste GPL-only completion code into Blood. Do not claim a
  clean-room implementation unless a separate audit actually establishes it.
- Never mix code from projects with different licences. Record the boundary in
  `NOTICE` and `README.md` before the first commit.
- `zsh-source/` stays untracked (or as a pinned read-only reference); do not
  vendor 22 MiB of zsh source into the Blood repo unless a deliberate licence
  decision says so.

## Repository bootstrap (phase 0)

Initialise `~/Projects/zsh-blood` as a git repo (currently it only contains
`zsh-source/`):

```text
README.md            what this is, v0.1 wedge, non-goals, how to run
PLAN.md              this file
NOTICE / LICENSE     zsh reference licence notice + project licence
AGENTS.md            repo rules, scope guard, oracle-first workflow
workspace.blood      Blood workspace, pinned toolchain
src/                 Blood packages for shell implementation
tests/corpus/        hand-written differential scripts + expected cases
tools/oracle.py      differential runner against system zsh
tools/report.py      markdown/json pass table
docs/parity.md       measured pass/fail per test group (never aspirational)
```

- Pin Blood to **0.0.26** (installed at `~/.blood/toolchains/v0.0.26` /
  `~/Projects/bloodmpeg/.tools/blood` is 0.0.21; use the 0.0.26 toolchain).
  Blood is pre-alpha and changes syntax, so record the exact toolchain hash
  and upgrade deliberately in separate commits.
- Set `BLOOD_CACHE_DIR=/var/cache/zstd5/zsh-blood-cache` and keep persistent
  cargo/Blood builds under `/var/cache/zstd5/zsh-blood-target` (never `/tmp`).
- Add `.github/workflows/ci.yml` that installs the pinned Blood toolchain and
  runs `blood check`, `blood test`, and the oracle suite. Update it in the
  same PR as any toolchain bump.
- `AGENTS.md` encodes the Oxmpeg guardrails: bounded tasks, oracle first,
  no unverified parity claims, measured reports, serialize builds with
  `flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3`.

## Oracle-first verification

The installed `/usr/bin/zsh` (5.9.3) is the reference. Everything is measured
against it, never against memory or intuition.

`tools/oracle.py` must:

1. Run each case in a fresh temporary directory with a clean environment
   (`LC_ALL=C`, `TZ=UTC`, fixed `HOME`, `PATH`, no user startup files,
   `zsh -f` semantics) for both shells: system `zsh` and `./zsh-blood`.
2. Capture stdout bytes, stderr bytes, exit status, and snapshot the resulting
   filesystem tree (names, sizes, content hashes).
3. Normalise only what is provably nondeterministic (temp dir path, PID if a
   case needs it); list every normalisation in the report.
4. Compare byte-for-byte and emit a JSON + Markdown report with per-case
   status, first differing byte/line, and exact repro command.
5. Support upstream `Test/*.ztst` files through zsh's `ZTST_exe` mechanism:
   `ZTST_exe=/abs/path/zsh-blood` with host `zsh +Z -f Test/runtests.zsh`
   (or a compatible runner). This gives us a large, authoritative corpus
   without inventing our own expectations.
6. Be deterministic and fast enough to run on every PR; keep a `--quick`
   subset for inner-loop checks and full suite for merge gates.

Start by running the oracle against system zsh for baseline/triage. The
first implementation target is not the whole ztst alphabet; it is the locked
v0.1 slice plus our own corpus.

## Implementation phases and gates

Each phase ends with a measurable gate. Do not move on until the gate is
green or the scope has been explicitly revised and recorded in
`docs/parity.md`.

### Phase 1: CLI, lexer and parser for the core grammar

- CLI: `zsh-blood -c 'command'`, `zsh-blood script [args...]`, stdin script;
  accept `-f`, `-e`, `-u`, `-x`-style flags only as needed by the slice;
  `--version`/usage text is our own (do not fake zsh identity unless a test
  needs it).
- Lexer: comments, line continuation, single/double/ANSI-C quotes, escapes,
  operators (`; & && || | |&`, newline, subshell/group, redirections),
  assignment tokens, function definitions, `[[ ... ]]` token boundaries.
- Parser into an explicit AST for: lists, pipelines, simple commands,
  prefixes (assignments/redirections), `if/elif/else/fi`, `while/until`,
  `for`, `case`, functions, `[[ ]]`, `(( ))`.
- Syntax error behaviour matches zsh for the locked cases (message shape,
  exit status, non-execution of the script).
- Gate: parser accepts all cases in locked slice without unexpected crash;
  oracle reports syntax/exit/output results for syntax-error cases.

### Phase 2: execution engine and first builtins

- Process model: fork/exec external commands, argv construction, environment
  and positional parameters, `$0`, `$?`, pipeline statuses, redirections
  (stdin/stdout/stderr, `>`/`>>`/`<`, `2>&1`, `|`), subshells, command
  substitution, `cd`/`pwd`, `exit`/`return`, simple `trap` at exit for the
  slice.
- Initial builtins needed by the slice: `:`, `true`, `false`, `echo`,
  `print`, `cd`, `pwd`, `set`, `unset`, `export`, `typeset`/`local`,
  `test`/`[`, `[[ ]]`, `shift`, `eval`, `.`/`source`, `builtin`, `command`.
- Variables/scopes: global/local, positional and special parameters (`$?`,
  `$$`, `$#`, `$@`, `$*`, `$0`), assignment expansion and `+=`.
- Gate: A04 redirect, A06 assign, A07 control cases pass per-case against
  oracle, with a documented exclusion list for interactive-only lines.

### Phase 3: expansions and data model

- Parameter expansion: `$name`, `${name}`, defaults/alternates (`:-`, `:+`,
  `:=`, `:?`), length/indexing basics, prefix/suffix operators, quoting rules.
- Arrays and associative arrays: creation, indexing, slicing, `"${a[@]}"`,
  sparse subscript basics, `${#a}`, scoping with `typeset -a/-A/local`.
- Arithmetic: `(( ))`, `$(( ))`, integer semantics, operators, comparisons,
  `let`, assignment forms.
- Command substitution `$(...)` and backticks, process substitution `<( )`
  `>( )` if feasible in the slice.
- Brace expansion, IFS/word splitting, empty-field removal, glob basics
  (`* ? []`, `setopt` interactions).
- `case`, `for`, `while`, `until`, `select` (non-interactive portion),
  functions and recursion, `return` propagation.
- Gate: locked ztst slice (`D04`, `D05`, `D06`, `D08`, `D09`, `C01`, `C02`,
  `C04`, `B03`) passes with zero diff on non-skipped cases.

### Phase 4: options, traps, parity hardening

- Options needed by the slice via `setopt`/`unsetopt`/`set -o` (for example
  `SH_WORD_SPLIT`, `GLOB`, `EXTENDED_GLOB`, `NO_NOMATCH`), documented as a
  supported list with measured tests.
- `trap`/exit handling, status propagation in lists/pipelines, readonly
  variables, `read` basics, `getopts` if required by the slice.
- Fix every remaining mismatch by extracting ground truth from both shells
  (trace/log tokens, temporary debug hooks), never by guessing from outputs.
- Gate (v0.1 release): entire locked ztst slice + own 150-script corpus
  green; full report archived in `docs/parity.md`.

### Phase 5+ (staged parity roadmap, only after v0.1 is actually shipped)

Final target is **all zsh 5.9.3 features and test categories**, each delivered
as its own bounded stage with a stop condition and measured parity report.
Planned parity stages cover every upstream ztst category and subsystem:

- Remaining basic/grammar/builtin tests: `A01`, `A02`, `A05`, `A09`, `B01`-`B13`.
- Substitution/expansion/options/arithmetic/conditions/functions/traps:
  `C01`-`C05`, `D01`-`D09`, `E01`-`E03`.
- Loadable modules and V-suite: `V01`-`V14` (`zmodload`, `zregexparse`,
  mathfunc, pcre, zpty, datetime, db/gdbm, zparseopts, zformat, system, ...).
- Interactive subsystem: a REPL backed by the workspace `lineedit` package
  now exists (persistent `core.Env`, default/`PS1` prompt with
  `%#`/`%~`/`%?`/`%n`/`%m`/`%d`/`%/`/`%%`, `> ` continuation for unclosed
  quotes/braces/blocks/trailing operators, `.zshenv`/`.zshrc` startup with
  `-f`/`--no-rcs` and `-i`, errors kept non-fatal). On a TTY it provides
  raw-mode editing (arrows, Home/End, Delete, backspace, Ctrl-U/K/W/L), Up/Down
  history persisted at `$HOME/.zsh_history` (loaded, autosaved, saved at exit),
  basic Tab file/directory completion in the launch directory, Ctrl-C line and
  continuation cancel with status 130, and Ctrl-D exit with the last status.
  Piped `-i` stays on the cooked reader without editing. Measured by Blood
  tests (including 19 `lineedit` tests) plus `app/tests/pty_smoke.py`.
  Still deferred are `W` full history/jobs/job parameters and history
  expansion, `X` full ZLE editing/bindkeys/highlighting/multiline editing,
  `Y` completion (`compinit`, `compadd`, `_arguments`, quote-aware escaping,
  completion in tracked `PWD` after `cd`), `Z` helpers (`is-at-least`,
  mathfunc, run-help), and full prompt escape parity.
- Full sh/ksh/POSIX emulation, multibyte/UTF-8 locales, signals/job control,
  startup files and completion-function behaviour.

Each stage requires the relevant upstream ztst files plus its own differential
corpus to pass with zero diff (or a versioned exclusion list with rationale),
and only then expands scope. The 1.5-day v0.1 sprint remains the first gate;
nothing in the full-parity roadmap relaxes its finish line or adds scope to
the sprint.

## Working rules (Oxmpeg mistakes to avoid)

1. **No vague target.** "Rewrite zsh" is banned. Every PR implements a named
   test group or named missing behaviour with a measured before/after.
2. **Oracle before code.** Add failing differential cases first, or at least
   run the oracle to capture expected output before implementing. No
   hypothesis-only patches.
3. **Ground truth over theory.** When our output differs, run both shells
   with tracing/inspection to find the first divergent token/value. Do not
   guess for more than two attempts; after two, stop and extract data.
4. **Measured reports, no vibes.** PR/report must include exact command,
   pass/fail/skip counts, and known exclusions. Never claim parity from an
   unrelated passing test.
5. **Small PRs, bounded agents.** Work in isolated worktrees; one agent per
   test group or feature; cap concurrent agents at 2-3; serialize heavy
   builds with `flock` + `nice -n 19 ionice -c 3`; require exact commands and
   outputs; no pushing main, no force-push, no merging own PR.
6. **Check git yourself.** `git status`, `git log`, and CI status are the
   evidence, not agent summaries.
7. **Budget disk and time.** Blood stores and targets grow; keep caches under
   `/var/cache/zstd5/`, clean up per task, set `TMPDIR` explicitly, archive
   unused corpora with zstd. Do not exceed 2 concurrent heavy builds. Keep
   session memory safe (no OOM builds).
8. **Pin tools and models.** Blood 0.0.26 pinned and CI in sync. Model IDs
   expire; keep a backup list. Use allowed free/NVIDIA non-Nemotron models
   only per global rules.
9. **Licence/reference boundary is set before code.** Do not copy GPL
   completion code into Blood; keep zsh-source as reference/oracle.
10. **Repeated forced stops mean stop or cut scope.** If a test group stays
    stubborn after its timebox, document the limit, cut it from v0.1, and
    move on. Shipping a documented subset beats endless parity chasing.

## 1.5-day sprint schedule (36 hours from kickoff)

The 1.5-day budget is for the mandatory v0.1 sprint gate above. Parallel
agents may write code simultaneously, but all Blood builds/tests go through
one `flock` lock with `BLOOD_JOBS=1` and low priority because host RAM is
tight (about 15 GiB with only ~2 GiB available).

| Window | Work | Gate |
| --- | --- | --- |
| T+0 to T+2h | Bootstrap repo, AGENTS, oracle runner, baseline report, package boundaries, AST/interface spec, CI skeleton. | `tools/oracle.py` runs system zsh and compares a sample; `blood check` passes on scaffold. |
| T+2h to T+10h | Parallel: syntax package (lexer/parser/AST), expand package (value/parameter/arith expansion), exec package (process/redirections/builtins/engine), oracle/corpus harness + ztst adapter. | Syntax parses sample corpus; exec runs external commands; oracle reports first diff. |
| T+10h to T+18h | Integrate `-c` / script execution, assignments/positional params, control flow, functions, pipelines/redirections, core builtins. | `A03`, `A07`, and first half of own corpus pass; `A04`/`A06` triaged. |
| T+18h to T+28h | Expansions: parameter forms, arithmetic, command substitution, brace, basic arrays/subscripts, globbing basics; fix `A04`/`A06` diffs from ground truth. | Mandatory gate: `A03`, `A07` all non-skipped, `A04`/`A06` per exclusion list, 80-case corpus green. |
| T+28h to T+34h | Stretch: `B03`, `C04`, `D08`, `D05`, `D06`; parity hardening and traps/exit statuses. | Stretch measured and added only if v0.1 gate stays green. |
| T+34h to T+36h | Clean rebuild, full oracle report, `docs/parity.md`, git state check, summary. | Report archived; project stops at documented scope. |

Timebox rule: if a test group is still failing after two focused work
windows, move it to the documented exclusion list and continue - do not spend
the last hours chasing an unbounded corner.

## Post-sprint timeboxes (only after v0.1 is shipped)

- Phase 0 bootstrap: already covered in T+0 to T+2h.
- Phase 1 parser: T+2h to T+10h.
- Phase 2 execution: T+2h to T+18h (overlaps Phase 1).
- Phase 3 expansions/data model: T+18h to T+28h mandatory, stretch to T+34h.
- Phase 4 options/traps/hardening: T+28h to T+34h.
- At each checkpoint: run the full oracle report, update `docs/parity.md`
  with measured numbers, and decide continue/cut/stop.

## Definition of done for v0.1

`zsh-blood` builds cleanly with Blood 0.0.26, runs the locked v0.1
non-interactive zsh subset, and the report proves zero byte diffs versus
system zsh 5.9.3 on the locked ztst slice and the 150-case differential
corpus. Anything outside the subset is an explicit, documented error or
`unimplemented` - not silent divergence. At that point the project is
finished as promised; extension is a new decision, not by inertia.
