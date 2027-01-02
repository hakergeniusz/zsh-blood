# Architecture and package boundaries

zsh-blood is a Blood 0.0.26 workspace that aims for behavioural parity with
zsh 5.9.3. The code is split into packages so the compiler can enforce
capabilities and dependency direction, and so the test harnesses can exercise
libraries independently.

Current state on `main` (`35db9fa`):

| Path | Workspace member | Namespace | Depends on | Caps |
| --- | --- | --- | --- | --- |
| `core/` | yes | `core` | none | none |
| `syntax/` | yes | `syntax` | `core` | none |
| `expand/` | yes | `expand` | `core`, `syntax` | none (`test_caps: [.Fs]`) |
| `exec/` | yes | `exec` | `core`, `syntax`, `expand`, `completion`, `lineedit` | `.Env`, `.Fs`, `.Process`, `.Stdio`, `.Tty` |
| `completion/` | yes | `completion` | none | `.Fs` (`test_caps: [.Fs, .Env]`) |
| `lineedit/` | yes | `lineedit` | `completion` (`.Path`, caps `.Fs`) | `.Stdio`, `.Tty`, `.Fs`, `.Env` |
| `app/` | yes | `app` | `core`, `syntax`, `expand`, `exec`, `lineedit`, `completion` | `.Env`, `.Fs`, `.Process`, `.Stdio`, `.Tty` |

`workspace.blood` lists `core`, `syntax`, `expand`, `exec`, `completion`,
`lineedit` and `app`, and pins toolchain `0.0.26`. `completion/` is a workspace
member; `lineedit` depends on it via a `.Path` dependency and uses its
matcher/quoting/engine/sources for Tab completion, and `app` lists it with
`.Fs` caps for the REPL completion environment. `spikes/` contains standalone
experiments that are not workspace members. `tools/`, `tests/`, `docs/` and
`launch/` are repository assets, not Blood packages.

The CLI entry is `app/src/main.blood` (`app.main`). `app/package.blood` grants
`exec` `.Env .Fs .Process .Stdio .Tty` and `lineedit` `.Stdio .Tty .Fs .Env`,
and the app itself has `.Env .Fs .Process .Stdio .Tty`. `exec` depends on
`completion` (`.Path`, `.Fs`) for the compsys completion builtins and on
`lineedit` for the interactive `read` path, so `Tty` is threaded through the
executor functions that can reach the `read` builtin.

## Data flow

### Non-interactive command, script or stdin

1. `app/src/main.blood` parses argv (`parse_cli`), selects a `CliMode`
   (Version, Help, UsageError, Command, Script or Stdin), and builds an
   initial `core.Env` in `prepare_env` from process environment, arguments,
   PID, status and `PWD`/cwd.
2. Source text is parsed by `syntax` (`lexer.blood` -> `parser.blood`) into a
   `core.Script` whose commands are `core.Command` nodes (wrapped with
   `Command.Located { line, body }` where line metadata matters, and with
   `Command.Cond` for `[[ ... ]]` conditions).
3. `exec.run_script` clones the incoming `core.Env` for one-shot callers and
   executes the script through `exec.run_script_state`; non-interactive
   `app.execute_source` passes the prepared env and returns the normalized
   status. `.zshenv` is sourced first when RCS is enabled and `-f`/`--no-rcs`
   is not set.
4. `exec` dispatches each command:
   - words are expanded by `expand` (with command substitution captured by
     `exec` and substituted before expansion);
   - redirections are planned and applied around builtins, functions,
     subshells and external processes;
   - builtins and shell constructs operate directly on `core.Env`;
   - external commands run through `std.sys.Process` (`spawn_io`, pipes and
     `run_status`), with the logical `PWD` passed via `std.sys.in_dir` rather
     than changing the host process cwd;
   - pipeline stages are currently executed sequentially by capturing each
     stage's stdout and feeding it to the next stage. They are not concurrent
     OS pipes.
5. `core.Env` is updated (status, variables, positional parameters, options,
   functions, cwd, last background PID) and propagates through nested
   constructs by value/return of `ExecResult`.

### Interactive REPL

1. `app.run_interactive` prepares and initializes one persistent `core.Env`
   through `exec.init_interactive_env` (`init_env` initializes `PWD`, special
   parameters and option defaults).
2. Unless `-f`/`--no-rcs` is set, it runs the zsh 5.9.3 startup order:
   unconditional global `zshenv`, user `.zshenv`, login global/user
   `zprofile`, interactive global/user `zshrc`, login global/user `zlogin`
   (and interactive-login user/global `zlogout` on exit) via
   `source_startup_file`/`source_startup_path`. `ZDOTDIR` defaults to `$HOME`;
   the global directory resolves `/etc/zsh` when present, else `/etc`; missing
   files are ignored and parse/runtime failures warn without aborting the
   REPL.
3. It creates a `lineedit.LineEditor` configured with
   `lineedit.default_history_path()` (normally `$HOME/.zsh_history`) and
   `history_autosave = true`, then loads history. The loaded entries seed the
   executor's `fc` history table (`exec.zshb_history_seed`).
4. Each prompt iteration:
   - `app.expand_prompt` renders the prompt (using `PS1` and the prompt
     helpers in `exec/src/prompt.blood`);
   - `lineedit.LineEditor.read_line` reads a line in raw mode on a TTY
     (cooked fallback otherwise) and records submitted lines in its history;
     before each prompt the REPL syncs the completion environment
     (`set_completion_env` with the logical `PWD`, `PATH`, and `HOME`) so Tab
     completion follows `cd` and environment changes; when a `compdef`
     function is registered, Tab invokes it in the shell with the compsys
     variables and feeds `compadd` results through the editor listing/menu
     path, otherwise the default path/command completion is used;
   - `app/src/history_expand.blood` applies interactive `!` history expansion
     (`HistState`, `history_expand_line`) with event numbers, word designators
     and modifiers;
   - incomplete input (unclosed quotes/braces/structures or trailing `|`,
     `|&`, `&&`, `||`, `\`) accumulates in `pending` with a continuation
     prompt;
   - complete input is parsed and executed by `exec.run_script_state` against
     the same `core.Env`, so variables, functions, options, status and cwd
     persist across commands. Before execution the REPL appends the command to
     the executor history and sets `__zshb_hist_current`, so `fc` can select
     the previous event without re-running itself;
   - the `read` builtin (`exec.exec_builtin_read`) uses
     `lineedit.LineEditor.read_line` for terminal input, `read_line_secret`
     for `-s`, and `read_raw_chars` for `-q`/`-k`. Redirections, pipelines,
     `-u` and `-t` keep the cooked path. `fc` (`exec/src/builtins_fc.blood`)
     selects events, renders `-l`, applies `old=new`, re-executes `-s`, and
     runs an external editor for `-e`;
   - with `INTERACTIVE`/`MONITOR` on a TTY, background job starts print
     `[n] pid` and completion/stop/continue notifications are drained at the
     safe prompt boundary before the next prompt;
   - Ctrl-C maps to status `130` and clears pending input; Ctrl-D/EOF returns
     the last status; `exit` exits explicitly; history is saved on exit and
     autosaved after commands.
5. Piped `-i` input uses the cooked reader path without editing or multiline
   redraw, but still runs the persistent REPL loop and startup files.

## Packages

### `core/`

Pure shell state and shared types; no capabilities and no I/O.

- `src/ast.blood`: `TokenKind`, `Token`, `QuoteKind`, `WordPart`, `Word`,
  `RedirectKind`, `Redirect`, `SimpleCmd`, `Command` (Simple, Pipeline,
  AndOr, List, If, While, For, Case, Function, AnonCall, Redirected, Group,
  Subshell, Arith, Cond, Located, Noop), `Script`, `ParseError`.
- `src/env.blood`: `Variable` (Scalar, Array, Assoc with exported/readonly
  flags), `ParamValue`, `EnvError`, `Env` (`vars`, `positional`, `argv0`,
  `status`, `options`, `functions`, `pid`, `last_bg_pid`, `cwd`) and helpers
  for scalar/array/assoc access, export/readonly, environment import/export,
  positional shifts, special parameters, options, and function tables.
  `DEFAULT_IFS` matches zsh native emulation. Process environment values are
  pushed in by `app` via `Env.import_var` / `Env.import_environment`.
  `locale_utf8` (derived from `LC_ALL`/`LC_CTYPE`/`LANG` and refreshed on
  assignment/unset via `Env.refresh_locale`) selects multibyte vs C/POSIX
  byte semantics for scalar length/slices, subscripts, printf widths and POSIX
  character classes. Internal `__zshb_*` state is hidden from user parameter
  expansion (`__zshb_sub_*`/`__zshb_pc_*` command-substitution carriers excepted).

### `syntax/`

Lexer and parser for the zsh subset; depends only on `core`.

- `src/lexer.blood`: byte/UTF-8 aware lexing of words, quoting (single,
  double, `$'...'`, backticks), parameter/command/arithmetic substitution
  bodies, heredocs (quoted/unquoted, strip-tabs, continuations), operators,
  redirections, assignments, `[[ ... ]]` condition words, and optional
  `RC_QUOTES`. Public entry points: `lex`, `lex_opts`.
- `src/parser.blood`: tokens to `core.Script`; parses lists, pipelines,
  and-or, compound commands (`if`/`elif`/`else`, `while`/`until`, `for`,
  `foreach`, `repeat`, `select`, `case`), functions and anonymous calls,
  groups, subshells, redirections, arithmetic commands, conditions and
  `Located` line wrappers. Public entry points: `parse`, `parse_lines`,
  `parse_word`, `parse_word_literal`, `parse_with_rcquotes`. Fuzz-found
  hardening (`0dd3f7a`) covers numeric-range `case` words, unbraced
  multi-digit positional parameters, heredoc EOF, trailing-pipeline errors and
  deep-nesting recursion limits.

### `expand/`

Expansion, arithmetic, globbing and pattern logic; depends on `core` and
`syntax`. Library capability is empty; `expand_glob*` requires
`std.sys.Fs` from the caller and the package grants `.Fs` only to tests.

- `src/expand.blood`: pure word expansion (`expand_word`, `expand_word_mut`,
  `expand_words`, `expand_words_mut`, assignment-value expansion), variable
  and special-parameter lookup, quote/IFS splitting, `$@`/`$*`, command
  substitution placeholders (executor replaces `CmdSub` before calling),
  arrays and associative arrays. Command substitution is intentionally not
  executed here.
- `src/param_engine.blood`: full `${...}` engine used by expansion and
  `typeset` display: flags, subscripts/slices, default/assign/alternate/error
  forms, substring/strip/substitute/modifiers, quoting flags (`q`, `Q`,
  `b`, `V`, etc.), sorting/join/split flags, and float/attributed value
  formatting.
- `src/arith.blood`: shell arithmetic evaluator (`eval_arith`,
  `eval_arith_mut`, `eval_arith_env`, `eval_arith_text`) with precedence,
  assignment operators, bases, ternary/comma, integer/float attributes and
  error reporting.
- `src/glob.blood`: pathname expansion and glob matching (`glob_match`,
  `glob_match_ext`, `glob_match_flags`, `glob_match_capture`,
  `glob_match_component`, `expand_glob`, `expand_glob_opts`, `glob_paths`,
  `GlobCtx`, `GlobOptions`), including dotfile rules, sorting, no-match/
  nullglob options, POSIX and Unicode classes, extendedglob `#`/`##`/`~`/`^`
  and alternation, `**` recursion, numeric ranges, and ksh/sh glob modes.
  Glob qualifier parsing and filtering (`(.)`, `(/)`, `(N)`, `(Y)`, `(L)`,
  `e`/`+` code, time/mode/size filters, numeric ranges and modifiers) live in
  `exec` (`exec_glob_qualifiers`, `exec_apply_qualifiers`, `zq_*`).
- `src/pattern.blood`: character-aware zsh pattern matching with POSIX and
  Unicode character classes, extendedglob repetition (`#`, `##`, `(#cN)`),
  alternation groups, and `(#b)` captures (`pattern_match`,
  `pattern_match_capture`), plus the compiled pattern program API
  (`pat_compile`, `pat_match_capture`, `pat_match_opts`).
- `src/brace.blood`: brace expansion (`expand_braces`, `expand_braces_opts`)
  with literal protection for expansion output.

Prompt expansion proper is implemented in `exec/src/prompt.blood`
(`prompt_expand_env`, `print -P`, `PS4`, `${(%)...}`, named directories and
related hooks). `expand/src/prompt_tests.blood` covers the shared formatting
flag and padding helpers used by prompt expansion.

### `exec/`

AST execution engine, builtins, traps, prompt expansion and shell runtime
state; depends on `core`, `syntax`, `expand`, and declares
`std.sys.Env/Fs/Process/Stdio`.

- `src/exec.blood`: `ExecResult` (status, `exit_shell`, `return_func`,
  break/continue counts, `explicit_exit`, `err_handled`), `run_script`,
  `run_script_state`, `init_env`, `init_interactive_env`, command dispatch,
  pipelines, redirection/fd planning, external process execution, functions,
  subshells, command substitution capture, glob expansion and qualifier
  filtering, process substitution, arithmetic and condition commands,
  signal/EXIT/ERR/DEBUG/ZERR traps, `xtrace`/`PS4` rendering, `chpwd` hooks,
  and background jobs. Background shell constructs and functions run as real
  child shell processes with serialized state and status files; simple
  externals use a detached wrapper. The shell tracks `$!`, `kill`, `wait`,
  and `TRAPCHLD`-style polling. Interactive monitor job control keeps a job
  table (`jobs`/`fg`/`bg`/`disown` with `%+`/`%-`/`%%`/`%n`/`%?str`/`%str`
  specs), prints zsh-style `[n] pid` starts and completion/stop/continue
  notifications at safe prompt boundaries, maintains `$jobstates`/
  `$jobtexts`/`$jobdirs`/`$pipestatus`, and runs background pipelines as one
  job with one process per stage in a shared process group. Pipelines are
  sequential capture/feed stages; the terminal foreground process-group
  handoff (foreground Ctrl-Z) is not implemented.
- `src/builtins.blood`: builtin dispatch table (`is_builtin`) and execution
  for shell builtins including `:`, `true`, `false`, `echo`, `print`,
  `printf`, `cd`/`pwd`/`pushd`/`popd`/`dirs`, `export`, `readonly`, `unset`,
  `set`, `shift`, `typeset`/`local`/`declare`/`integer`/`float`, `test`/`[`,
  `eval`, `.`/`source`, `exit`/`return`, `builtin`, `command`, `read`,
  `getopts`, `alias`/`unalias`, `setopt`/`unsetopt`, `emulate`, `trap`,
  `ulimit`, `hash`, `whence`/`which`/`type`, `autoload`/`unfunction`/
  `functions`, `kill`, `wait`, `time`, `let`, `umask`, `history`/`fc`,
  `coproc`, `disable`/`enable` and `zcompile`. Helpers are split across
  `builtins_extra.blood` (print/echo/printf/test/declaration/path planners)
  and `builtins_more.blood` (read/getopts/alias/options/trap/ulimit and
  history helpers).
- `src/modules.blood`: module bootstrap/refresh (`zmodload` support) and the
  in-process core zsh modules (`zsh/main`, `zsh/parameter`, `zsh/mathfunc`,
  `zsh/datetime`, `zsh/stat`, `zsh/system`, `zsh/zutil`) with feature gating
  and their builtins (`zparseopts`, `zformat`, `zstyle`, `zregexparse`,
  `zstat`, `sysread`/`syswrite`/`sysopen`/...). Partial in-process loadable
  support exists for `pcre` (`pcre.blood`), `db/gdbm` tied arrays (`gdbm.blood`),
  `zregexparse` (`zregexparse.blood`) and `zpty` (`zpty.blood`, an in-memory
  line-buffer stub, not a kernel PTY child); `zsh/regex`, `zsh/zprof` and
  real PTY-backed `zpty` spawning are not implemented. Stage 6 candidate parity
  is 230/278. The `options` associative array is synced at bootstrap and after
  option-mutating builtins rather than on every command. Covered by
  `src/modules_tests.blood` and `src/stage6_latest_tests.blood`.
- `src/compsys.blood`: compsys-style completion builtins and driver
  (`compinit`, `compdef`, `compadd`, `compset`), compdef function invocation
  with `words`/`CURRENT`/`PREFIX`/`SUFFIX`/`IPREFIX`/`ISUFFIX`/`curcontext`/
  `compstate`, and the builtin `_files`/`_directories`/`_commands`/
  `_path_files`/`_arguments` fallbacks. Covered by `src/compsys_tests.blood`
  and `app/tests/pty_compsys.py`.
- `src/prompt.blood`: zsh prompt expansion (`prompt_expand_env`), named
  directories (`hash -d`, directory-name hooks), prompt path/user/host/line
  helpers used by both `print -P`/`PS4`/`${(%)...}` and the REPL.

### `lineedit/`

Raw-mode interactive line editor, workspace member and `app` dependency;
depends on no shell package and needs `.Stdio .Tty .Fs .Env`.

- `src/key.blood`: streaming key decoder for printable UTF-8, CSI/SS3
  sequences, Alt/Meta keys, bracketed paste markers, control keys.
- `src/buffer.blood`: `LineBuffer`, `LineState`, `KillRing`, editing,
  word/cursor movement, kill/yank, transpose, overwrite mode and key outcome
  dispatch.
- `src/width.blood`: wcwidth-like scalar/display width, prompt ANSI escape
  stripping and visible width.
- `src/history.blood`: plain/extended history format, limits, navigation
  with draft restore, search, file load/save.
- `src/complete.blood`: the editor's legacy simple file/directory completion
  core and `complete_path` filesystem wrapper (public API kept).
- `src/completion_glue.blood`: adapter to the `completion` package and the
  shell compsys layer (command-position detection, path/command candidate
  selection, quoting/escaping and tilde insertion, grouped listings, menu
  cycling, and compdef-driven candidates).
- `src/editor.blood`: `LineEditor`, `EditorConfig`, `LineResult`,
  `read_line` raw driver with terminal restoration and redraw, cooked
  fallback, history autosave, Ctrl-C/D handling.
- `src/main.blood`: standalone demo/PTY-smoke executable (`lineedit.main`).
- `src/lineedit_tests.blood`, `tests/pty_smoke.py` and the app PTY suites:
  unit/driver tests, real PTY smoke, completion, compsys, and job-control
  coverage.

The editor supports raw editing keys, history, Unicode display widths and
horizontal scrolling, bracketed paste, kill ring/yank-pop, reverse history
search, and Alt/Meta word editing. Tab completion is delegated to the
`completion` package through `src/completion_glue.blood`: quote/escape-aware
path completion, `~`/`~/` via a supplied `HOME`, hidden entries only with a
leading dot, PATH command completion in command position, grouped ambiguous
listings, and repeated-Tab menu cycling with wrap-around. When the shell has
compsys armed, registered `compdef` functions drive candidates through
`compadd`; otherwise the default path/command completion path is used. It is
not a full ZLE: no keymaps/bindkey, syntax highlighting, multiline editing,
quote-aware word boundaries for editing keys, mouse support or persistent
per-entry history metadata.

### `completion/`

Workspace-member zsh compsys-style completion package written in Blood 0.0.26.
It is independent of `lineedit`, `exec` and `app` (pure APIs need no
capabilities; filesystem sources need `.Fs`), and is wired into interactive use
through the `lineedit` completion glue, the shell compsys driver in
`exec/src/compsys.blood`, and the REPL's `set_completion_env` sync of logical
`PWD`/`PATH`/`HOME`. Its own `README.md` documents the API, tests and
limitations.

- `src/types.blood`: `Candidate`, `CandidateKind`, `CompletionContext`,
  `QuoteState`, `Insertion`, matcher/path/command option structs.
- `src/matcher.blood`: matcher spec parsing (`b`, `l`, `r`, `e`, `f`, `i`,
  `m:from=to`, `|` alternatives), filtering, deduplication and deterministic
  sorting.
- `src/quote.blood`: word/quote scanning (`context_from_line`), unquoting,
  shell escaping/quoting and insertion ranges.
- `src/engine.blood`: `CompletionResult`, grouping/listing, completion engine,
  `MenuState` and `CompState` (`compset`/`compadd`-style state).
- `src/sources.blood`: `_files`-style path candidates, PATH command
  candidates and caller-supplied builtin/function/variable/alias candidates.
- `src/shellpos.blood`: shared command-position and word-splitting helpers
  used by the shell compsys driver and the editor glue.
- `src/arguments.blood`: practical `_arguments` spec parser and option/arg
  suggestion helpers.
- `src/completion_tests.blood`: unit tests for matching, quoting, engine,
  menu, sources, arguments, compstate and Unicode.

Limitations are tracked in `completion/README.md`: practical matcher subset,
ASCII-only case folding, limited quoting/command-substitution parsing,
no executable-bit PATH check, scalar-count listing widths, and partial
`_arguments` semantics. The shell-side compsys layer lives in
`exec/src/compsys.blood`; `zstyle` and fpath/autoload loading of zsh's
completion library are not implemented.

### `app/`

CLI, startup files, REPL, interactive history expansion and line-editor
integration; depends on all workspace packages.

- `src/main.blood`: argv parsing (`parse_cli`, `CliInvocation`, `CliMode`),
  version/help/usage, environment preparation (`prepare_env`), source execution
  (`execute_source`), the zsh/sh/ksh startup branches (`source_startup_file`,
  global/user `zshenv`/`zprofile`/`zshrc`/`zlogin`, logout files, sh/ksh
  `/etc/profile`/`.profile`/`$ENV`), prompt rendering (`expand_prompt`),
  continuation/incomplete parse detection, `repl_editor_config`, persistent
  REPL (`run_interactive`, with completion environment sync, compsys Tab
  driver and job notifications at prompt boundaries) and process entry
  `main`.
- `src/history_expand.blood`: interactive `!` history expansion state and
  grammar (`HistState`, `history_expand_line`) for event numbers, word
  designators and `s/h/l/r/`/modifier forms.
- `src/main_tests.blood`, `src/history_expand_tests.blood` and
  `tests/pty_smoke.py`, `tests/pty_completion.py`, `tests/pty_compsys.py`,
  `tests/pty_job_control.py`, `tests/pty_job_control_polish.py`: CLI/REPL unit
  tests and PTY coverage for smoke, completion, compsys, job control and
  job-control polish.

`app` implements the full native zsh startup/logout ordering (global config
resolves `/etc/zsh` when present, else `/etc`) plus the sh/ksh Bourne branch,
and its interactive history file uses extended `: 0:0;<command>` lines from
`lineedit`.

## Supporting trees

- `tools/`:
  - `oracle.py` - differential corpus runner against a reference shell.
  - `ztst.py` - upstream ztst adapter (needs an external zsh source tree).
  - `ztst_candidate_report.py` - reporter for extracted ztst case directories.
  - `ztst_matrix*.py` - extractors/validators/matrix generators for the
    locked slices, next-stage corpus, A01/A02/A05, stage 3, stage 4, stage 5,
    stage 6 (`ztst_matrix_stage6.py`), stage 7
    (`ztst_matrix_stage7.py`, interactive/PTY corpus), and milestone 6
    (`milestone6_matrix.py`: locale/emulation/startup/hardening).
  - `fuzz_diff.py` - deterministic differential fuzzing.
  - `check.sh` - local quick smoke wrapper.
- `tests/`:
  - `corpus/basic/` - project differential corpus with sidecar JSON metadata
    and fixture directories.
  - `fuzz/` - 60 expansion/parsing seed scripts (seeds 58-60 came from the
    fuzz-robustness pass) plus generated cases via `fuzz_diff.py`.
  - `ztst_cases*/` - extracted ztst cases and zsh-captured `.expected.json`
    sidecars for mandatory, next-stage, A01/A02/A05, stage 3, stage 4,
    stage 5, stage 6 (`V` modules / `P01` exclusions) and stage 7
    (`W02`/`W03` jobs, `X02`-`X04` ZLE, `Y01`-`Y03` completion). Each
    directory has a generated `README.md`; stage matrices are in `docs/ztst/`.
- `launch/` - launch film source, generator scripts, soundtrack, fonts, and
  `zsh-blood-launch.mp4`; see `launch/README.md`.
- `spikes/process/` - verified Blood process/redirection experiments, not
  workspace members; see `spikes/process/README.md`.
- `docs/` - this architecture note, parity report/history, CI notes, process
  research notes, reviews and generated ztst matrices.

## Known limitations on `main` (`35db9fa`)

- **Not a full zsh 5.9.3 replacement.** Locked corpora are strong, but
  remaining stage-3 ztst failures (623/667, 44 remaining) and broader
  emulation/locale/edge-case gaps remain; see `docs/parity.md` for measured
  results and exclusions. Stage 6 candidate parity is active (92/278, with
  repeat-run determinism 275/278), and stage-7 interactive/PTY candidate
  parity is extracted and oracle-validated (314 cases) but not measured
  against the candidate yet.
- **Interactive job control is partial.** Monitor job control on a TTY
  (job table, background pipeline stages in a shared process group,
  `jobs`/`fg`/`bg`/`disown`/`wait`/`kill` with job specs, notifications at
  prompt boundaries, `$jobstates`/`$jobtexts`/`$jobdirs`/`$pipestatus`) has
  landed with differential PTY gates, but the terminal foreground
  process-group handoff (foreground Ctrl-Z), asynchronous notifications while
  a line is being edited, and independent per-stage pipeline wait statuses
  are not implemented.
- **Module system is partial.** `zmodload` and the in-process core modules
  (`zsh/main`, `zsh/parameter`, `zsh/mathfunc`, `zsh/datetime`, `zsh/stat`,
  `zsh/system`, `zsh/zutil`) are implemented, plus partial in-process
  `pcre`, `db/gdbm`, `zregexparse` and a non-kernel-PTY `zpty` stub; real
  PTY-backed `zpty` spawning, `zsh/regex` and `zsh/zprof` are not, so stage-6
  `V`-module parity is active at 230/278 and stage-7 PTY cases remain blocked.
- **Pipelines are sequential.** `exec` captures and feeds stdout stage by
  stage for foreground pipelines rather than running all stages concurrently
  through OS pipes; background pipelines run one process per stage but share
  one job status.
- **No full ZLE or compsys.** `lineedit` covers a practical subset of ZLE
  keys/features. Tab completion is driven by the `completion` package plus the
  shell compsys layer (`compinit`/`compdef`/`compadd`/`compset`, builtin
  `_files`/`_directories`/`_commands`/`_arguments` fallbacks). Still missing:
  `bindkey`/keymaps, `zstyle`, fpath/autoload loading of zsh's completion
  library, full `_arguments` state-machine semantics, and several `compadd`
  options (`-Q`/`-U`/`-o`/`-W` are accepted as no-ops).
- **Startup/emulation are largely landed but not complete.** Native zsh
  global/user startup and logout ordering, the sh/ksh Bourne branch
  (`/etc/profile`, `.profile`, expanded `$ENV`, Bourne option letters, `$-`),
  zwc precompiled startup files (newer `.zwc` preferred over source, covered
  by the milestone 6 matrix) and CLI option flow are implemented; the
  `zsh/newuser` module and full sh/ksh/POSIX emulation edge cases are not.
- **Multibyte/locale and prompt support are partial.** UTF-8 handling and
  prompt expansion cover tested cases, but full locale-sensitive width/
  collation/case behaviour and every zsh prompt escape/conditional/truncation
  form are not guaranteed.
- **History expansion is partial.** `app` implements bang events, word
  designators and common modifiers, but not full zsh `fc`/history-expansion
  semantics; `lineedit` history search is substring-based and extended history
  timestamps are written as `: 0:0;`.

## Interface rules

- Shared AST/state types belong in `core/src/ast.blood` and
  `core/src/env.blood`; keep call sites and this document in sync when
  signatures change.
- `syntax` must not perform I/O; `core` and `syntax` declare no capabilities.
- `expand` stays pure; filesystem globbing receives `std.sys.Fs` from the
  caller. Command substitution is executed by `exec` before `expand` sees the
  word.
- `exec.run_script(env, script) -> i32` is the stable one-shot entry point;
  `exec.run_script_state(mut env, script) -> ExecResult` is the stateful entry
  point used by the interactive REPL and startup files so mutations and flow
  control propagate to the caller.
- `lineedit` exposes a library API plus a demo `main`; `app` is the only
  workspace package that depends on it. `completion` is a workspace member
  used by `lineedit` (`.Path` dependency) and `app`; `exec/src/compsys.blood`
  provides the shell builtins that drive compdef functions and feed candidates
  to the editor.
- The system `/usr/bin/zsh` 5.9.3 oracle and the harnesses in `tools/` are the
  final contract for behaviour; tests and measurements live in `tests/` and
  `docs/parity.md`.
