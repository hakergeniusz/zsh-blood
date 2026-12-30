# Architecture and shared interfaces

v0.1 is a Blood workspace with package boundaries so agents can work in
parallel:

- `core/` (`namespace core`): shared AST (`src/ast.blood`) and shell state
  (`src/env.blood`: `Variable`, `Env`).
- `syntax/` (`namespace syntax`): lexer/parser (`src/lexer.blood`,
  `src/parser.blood`), depends on `core`.
- `expand/` (`namespace expand`): expansion and arithmetic
  (`src/expand.blood`, `src/arith.blood`), depends on `core` + `syntax`.
- `exec/` (`namespace exec`): execution engine and builtins
  (`src/exec.blood`, `src/builtins.blood`), depends on `core` + `syntax` +
  `expand`.
- `app/` (`namespace app`): CLI entry `pub fn main() -> u8` in
  `src/main.blood`, depends on all packages.

The CLI entry is `app/src/main.blood`.

## Data flow

1. `syntax/src/lexer.blood`: source bytes/str -> `Vec<core.Token>`.
2. `syntax/src/parser.blood`: tokens -> `core.Script` / `core.Command` AST in
   `core/src/ast.blood`.
3. `expand/src/expand.blood` + `expand/src/arith.blood`: expand `core.Word`
   and assignments using `core.Env` into argv strings and plain values.
4. `exec/src/exec.blood`: evaluate AST: pipelines, redirections, external
   commands, builtins, control flow.
5. `exec/src/builtins.blood`: builtin implementations operating on `Env`.
6. `core/src/env.blood`: variables, positional parameters, options, functions.

## AST sketch (owned by syntax agent; keep names stable)

- `TokenKind`: Word, IoNumber, operators (`Semi`, `Amp`, `And`, `Or`, `Pipe`,
  `PipeAmp`, `Lparen`, `Rparen`, `Newline`, `Redirect...`, `Assign`), EOF.
- `Token { kind, text: str, line: u64 }`.
- `Script { items: Vec<Command> }` (list separated by `;`/`&`/newline).
- `Command`: Simple(SimpleCmd), Pipeline(Pipeline), If, While, For, Case,
  Function, Group, Subshell, AndOr, Arith, Cond, etc. (exact enum in
  `src/ast.blood`).
- `Word { parts: Vec<WordPart> }` with `Lit`, `SingleQuoted`, `DoubleQuoted`,
  `AnsiC`, `Var`, `Param`, `CmdSub`, `Arith`, `Tilde`, `Glob`, `Brace`.
- `Redirect { fd: i32, kind: RedirectKind, target: Word, heredoc: str }`.
- `Variable` values: `scalar: str`, `array: Vec<str>`, `assoc: Map<str, str>`;
  v0.1 only needs scalar + indexed arrays for D05/D06 stretch.

## Module APIs (initial expectations)

- lexer: `pub fn lex(src: str) -> Vec<Token> fails { ParseError }`
- parser: `pub fn parse(src: str) -> Script fails { ParseError }`
- expand: `pub fn expand_word(env: Env, w: Word, ...) -> Vec<str> fails {...}`
- arith: `pub fn eval_arith(env: Env, expr: str) -> i64 fails {...}`
- exec: `pub fn run_script(env: Env, script: Script) -> i32`
- builtins: `pub fn try_builtin(env: Env, name: str, args: Vec<str>) -> Option<i32>`
  or a `BuiltinResult` enum distinguishing "not a builtin" from status.
- main: parse argv (`-c CMD`, script path, stdin), read source, lex/parse,
  run, return status. `-f` accepted (no startup files in v0.1);
  `--version` prints `zsh-blood 0.1.0`.

Exact signatures can be adjusted during integration; keep call sites and this
document in sync. Prefer small pure functions and explicit `fails` types.
The oracle and tests are the final contract.

## Exec agent notes (2026-12-30)

- `exec.run_script(env: core.Env, script: core.Script) -> i32` remains the
  stable public entry point. It clones the incoming `Env` so the existing app
  call site does not need a source edit. `exec.run_script_state(mut env,
  script)` returns `ExecResult { status, exit_shell, return_func }` for
  `exit`/`return` propagation.
- `exec` contains a local fallback expander because `expand` is still a stub:
  literals, `$var`, numeric/`@`/`*`/`#`/`?`/`$`/`0`, basic `${name:-...}`,
  `${name:=...}`, `${name:+...}`, `${name:?...}`, `${#name}`, IFS splitting for
  unquoted single expansions, and integer arithmetic with `+ - * / %`,
  parentheses, unary `! - +`, comparisons, `&&`, and `||`. Command substitution
  is parsed but returns `""` until execution capture is wired.
- Redirections use an ordered fd-sink model. Supported AST kinds: `<`, `>`,
  `>>`, `>|`, `2>`/fd-targeted output, `2>&1`, `>&2`, `&>`, `&>>`, `<<<`,
  heredoc strings, and basic `<&`/`>&`. Output is captured and forwarded or
  written after the child/builtin returns.
- External commands use `std.sys.Process.run_status` for ordinary commands and
  `std.sys.spawn_io` for stdin data/files and pipeline stages. `PWD` is passed
  to `std.sys.in_dir`; the host process itself is not chdir'ed. Pipelines are
  sequential capture/feed stages, not concurrent OS pipes.
- Builtins implemented: `:`, `true`, `false`, `echo` (`-n`), `print` (`-n`,
  `-r`), `pwd`, `cd` (validation, `OLDPWD`, `cd -`, `PWD`), `export`, `unset`,
  `set` (basic options and `set --`), `shift`, `exit`, `return`, `eval`,
  `.`/`source`, `test`/`[` (string, integer, `!`, `-e/-d/-f/-r/-w/-x`),
  basic `[[ ... ]]`, `typeset`/`local`/`declare`, `builtin`, and `command`.
- Functions, `if/elif/else`, `while`, `until`, `for`, `case` glob matching,
  `&&`/`||`, lists, groups, subshells, and pipeline status/negation are
  implemented over the current AST. Background `&` is accepted by the AST/list
  path but currently runs in the foreground; job control and `trap` are not
  implemented.
- Known data-model limitation: the current `core.SimpleCmd.assigns` tuple has
  no array/`+=` operator, so indexed arrays and array append cannot be fully
  represented until `core`/`syntax` extend the AST. Exported shell variables are
  tracked in `Env`, but injection into child environments is limited because
  `std.sys.Command.env` is private to the std package.
- Verification in this worktree:
  - `blood check exec --all-errors`: ok.
  - `blood check app --all-errors`: ok.
  - `blood test exec --all-errors`: 12/12 passed.
  - `blood build app -o /tmp/ai-agent/zshblood-exec/zsh-blood`: ok;
    `zsh-blood --version` prints `zsh-blood 0.1.0`.
  - The built app's `-c 'echo hi'` currently exits 0 with no output because
    `syntax.parse` is still the stub that returns an empty `Script`; this is a
    syntax-package integration boundary, not an exec test failure.
- `app/package.blood` grants the exec dependency the same
  `.Env .Fs .Process .Stdio` caps already granted to the app; without that
  grant the workspace manifest refuses `blood check exec`.
