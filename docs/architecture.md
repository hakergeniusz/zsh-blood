# Architecture and package boundaries

zsh-blood is a Blood 0.0.26 workspace that aims for behavioural parity with
zsh 5.9.3. The code is split into packages so the compiler can enforce
capabilities and dependency direction, and so the test harnesses can exercise
libraries independently.

Current state on `main` (`dda4410`):

| Path | Workspace member | Namespace | Depends on | Caps |
| --- | --- | --- | --- | --- |
| `core/` | yes | `core` | none | none |
| `syntax/` | yes | `syntax` | `core` | none |
| `expand/` | yes | `expand` | `core`, `syntax` | none (`test_caps: [.Fs]`) |
| `exec/` | yes | `exec` | `core`, `syntax`, `expand` | `.Env`, `.Fs`, `.Process`, `.Stdio` |
| `lineedit/` | yes | `lineedit` | none | `.Stdio`, `.Tty`, `.Fs`, `.Env` |
| `app/` | yes | `app` | `core`, `syntax`, `expand`, `exec`, `lineedit` | `.Env`, `.Fs`, `.Process`, `.Stdio`, `.Tty` |
| `completion/` | no (standalone) | `completion` | none | `.Fs` (`test_caps: [.Fs, .Env]`) |

`workspace.blood` lists `core`, `syntax`, `expand`, `exec`, `lineedit` and
`app`, and pins toolchain `0.0.26`. `completion/` is a standalone package with
its own `package.blood`; it is not in the workspace and nothing depends on it
yet. `spikes/` contains standalone experiments that are not workspace members.
`tools/`, `tests/`, `docs/` and `launch/` are repository assets, not Blood
packages.

The CLI entry is `app/src/main.blood` (`app.main`). `app/package.blood` grants
`exec` `.Env .Fs .Process .Stdio` and `lineedit` `.Stdio .Tty .Fs .Env`, and
the app itself has `.Env .Fs .Process .Stdio .Tty`.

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
2. Unless `-f`/`--no-rcs` is set, it sources `$ZDOTDIR/.zshenv` and then
   `$ZDOTDIR/.zshrc` via `source_startup_file`.
   `ZDOTDIR` defaults to `$HOME`; missing files are ignored and parse/runtime
   failures warn without aborting the REPL. Global/login/logout rc files are
   not sourced by the current `main` implementation.
3. It creates a `lineedit.LineEditor` configured with
   `lineedit.default_history_path()` (normally `$HOME/.zsh_history`) and
   `history_autosave = true`, then loads history.
4. Each prompt iteration:
   - `app.expand_prompt` renders the prompt (using `PS1` and the prompt
     helpers in `exec/src/prompt.blood`);
   - `lineedit.LineEditor.read_line` reads a line in raw mode on a TTY
     (cooked fallback otherwise) and records submitted lines in its history;
   - `app/src/history_expand.blood` applies interactive `!` history expansion
     (`HistState`, `history_expand_line`) with event numbers, word designators
     and modifiers;
   - incomplete input (unclosed quotes/braces/structures or trailing `|`,
     `|&`, `&&`, `||`, `\`) accumulates in `pending` with a continuation
     prompt;
   - complete input is parsed and executed by `exec.run_script_state` against
     the same `core.Env`, so variables, functions, options, status and cwd
     persist across commands;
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
  `parse_word`, `parse_word_literal`, `parse_with_rcquotes`.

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
  `glob_match_capture`, `glob_match_component`, `expand_glob`,
  `expand_glob_opts`, `GlobOptions`), including dotfile rules, sorting, and
  no-match/nullglob options. Known library limits: no extglob, no `**`
  recursion, no POSIX classes, no glob qualifiers, byte-based `?`/ranges.
- `src/pattern.blood`: character-aware zsh pattern matching with POSIX and
  Unicode character classes, extendedglob repetition (`#`, `##`, `(#cN)`),
  alternation groups, and `(#b)` captures (`pattern_match`,
  `pattern_match_capture`).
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
  subshells, command substitution capture, arithmetic and condition commands,
  signal/EXIT/ERR/DEBUG/ZERR traps, `xtrace`/`PS4` rendering, `chpwd` hooks,
  and background jobs. Background shell constructs and functions run as real
  child shell processes with serialized state and status files; simple
  externals use a detached wrapper. The shell tracks `$!`, `kill`, `wait`,
  basic job status and `TRAPCHLD`-style polling. Pipelines are sequential
  capture/feed stages. Full interactive job control (process groups,
  `jobs`/`fg`/`bg`, terminal ownership) is not implemented.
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
- `src/complete.blood`: the editor's simple file/directory completion core
  and `complete_path` filesystem wrapper.
- `src/editor.blood`: `LineEditor`, `EditorConfig`, `LineResult`,
  `read_line` raw driver with terminal restoration and redraw, cooked
  fallback, history autosave, Ctrl-C/D handling.
- `src/main.blood`: standalone demo/PTY-smoke executable (`lineedit.main`).
- `src/lineedit_tests.blood` and `tests/pty_smoke.py`: unit/driver tests and
  real PTY smoke test.

The editor supports raw editing keys, history, Tab completion of paths in the
current directory, Unicode display widths and horizontal scrolling, bracketed
paste, kill ring/yank-pop, reverse history search, and Alt/Meta word editing.
It is not a full ZLE: no keymaps/bindkey, syntax highlighting, multiline
editing, quote-aware word boundaries, completion escaping, menu/multi-column
completion, mouse support or persistent per-entry history metadata.

### `completion/`

Standalone zsh compsys-style completion package written in Blood 0.0.26. It
is intentionally independent of `lineedit`, `exec` and `app`, is not listed in
`workspace.blood`, and is not wired into the REPL or shell yet. Its own
`README.md` documents the API, tests and limitations.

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
- `src/arguments.blood`: practical `_arguments` spec parser and option/arg
  suggestion helpers.
- `src/completion_tests.blood`: unit tests for matching, quoting, engine,
  menu, sources, arguments, compstate and Unicode.

Limitations are tracked in `completion/README.md`: practical matcher subset,
ASCII-only case folding, limited quoting/command-substitution parsing,
no executable-bit PATH check, scalar-count listing widths, partial
`_arguments` semantics, no `compdef`/function-loading integration and no
workspace/REPL wiring yet.

### `app/`

CLI, startup files, REPL, interactive history expansion and line-editor
integration; depends on all workspace packages.

- `src/main.blood`: argv parsing (`parse_cli`, `CliInvocation`, `CliMode`),
  version/help/usage, environment preparation (`prepare_env`), source execution
  (`execute_source`), interactive startup (`source_startup_file` for
  `.zshenv`/`.zshrc`), prompt rendering (`expand_prompt`), continuation/incomplete
  parse detection, `repl_editor_config`, persistent REPL (`run_interactive`)
  and process entry `main`.
- `src/history_expand.blood`: interactive `!` history expansion state and
  grammar (`HistState`, `history_expand_line`) for event numbers, word
  designators and `s/h/l/r/`/modifier forms.
- `src/main_tests.blood`, `src/history_expand_tests.blood` and
  `tests/pty_smoke.py`: CLI/REPL unit tests and PTY smoke coverage.

`app` currently sources only user `.zshenv` and `.zshrc` in the REPL (no
global rc files or login/logout profile flow on this branch), and its
interactive history file uses extended `: 0:0;<command>` lines from
`lineedit`.

## Supporting trees

- `tools/`:
  - `oracle.py` - differential corpus runner against a reference shell.
  - `ztst.py` - upstream ztst adapter (needs an external zsh source tree).
  - `ztst_candidate_report.py` - reporter for extracted ztst case directories.
  - `ztst_matrix*.py` - extractors/validators/matrix generators for the
    locked slices, next-stage corpus, A01/A02/A05, stage 3, stage 4, stage 5
    and stage 6 (`ztst_matrix_stage6.py`).
  - `fuzz_diff.py` - deterministic differential fuzzing.
  - `check.sh` - local quick smoke wrapper.
- `tests/`:
  - `corpus/basic/` - project differential corpus with sidecar JSON metadata
    and fixture directories.
  - `fuzz/` - expansion/parsing seed scripts.
  - `ztst_cases*/` - extracted ztst cases and zsh-captured `.expected.json`
    sidecars for mandatory, next-stage, A01/A02/A05, stage 3, stage 4,
    stage 5 and stage 6 (`V` modules / `P01` exclusions). Each directory has
    a generated `README.md`; stage matrices are in `docs/ztst/`.
- `launch/` - launch film source, generator scripts, soundtrack, fonts, and
  `zsh-blood-launch.mp4`; see `launch/README.md`.
- `spikes/process/` - verified Blood process/redirection experiments, not
  workspace members; see `spikes/process/README.md`.
- `docs/` - this architecture note, parity report/history, CI notes, process
  research notes, reviews and generated ztst matrices.

## Known limitations on `main` (`dda4410`)

- **Not a full zsh 5.9.3 replacement.** Locked corpora are strong, but
  remaining stage-3 ztst failures and broader emulation/locale/edge-case gaps
  remain; see `docs/parity.md` for measured results and exclusions. Stage 6
  `V`-module cases are extracted and oracle-validated, but candidate parity
  against zsh-blood has not been recorded yet.
- **No full interactive job control.** Background child shells, `$!`, `kill`,
  `wait`, signal traps and basic status polling exist, but `jobs`/`fg`/`bg`,
  process groups, terminal foreground/background ownership and `W02`/`W03`
  job parameters are not at zsh parity.
- **No zsh module system.** `zmodload` and loadable modules (`zpty`, `pcre`,
  `datetime`, `zsh/stat`, `zsh/regex`, `zsh/parameter` introspection, etc.)
  are not implemented; many stage-6 cases depend on modules.
- **Pipelines are sequential.** `exec` captures and feeds stdout stage by
  stage rather than running all stages concurrently through OS pipes.
- **No full ZLE or compsys.** `lineedit` covers a practical subset of ZLE
  keys/features and still uses its own simple path completion; `completion/`
  is a standalone engine not wired into the editor, has no `compinit`/
  `compdef`/function-loading layer, and does not read shell runtime state.
- **Startup/emulation are partial.** The REPL sources only `.zshenv` and
  `.zshrc`; login/logout/global rc files, full sh/ksh/POSIX emulation, and
  some option/emulation interactions are incomplete. A startup/CLI expansion
  branch exists outside `main` and is not part of these claims.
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
  workspace package that depends on it. `completion` remains standalone until
  an integration change adds it to the workspace and wires a caller.
- The system `/usr/bin/zsh` 5.9.3 oracle and the harnesses in `tools/` are the
  final contract for behaviour; tests and measurements live in `tests/` and
  `docs/parity.md`.
