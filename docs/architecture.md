# Architecture and shared interfaces

v0.1 is one Blood package (`zshblood`) with separate source files per area so
agents can work in parallel. All files use `namespace zshblood` unless noted.
The CLI entry is `src/main.blood` -> `pub fn main() -> u8`.

## Data flow

1. `src/lexer.blood`: source bytes/str -> `Vec<Token>`.
2. `src/parser.blood`: tokens -> `Script` / `Command` AST in `src/ast.blood`.
3. `src/expand.blood` + `src/arith.blood`: expand `Word`/assignments using the
   shell `Env`/variable store into argv strings and plain values.
4. `src/exec.blood`: evaluate AST: pipelines, redirections, external
   commands (via std.sys process APIs or libc spawn), builtins, control flow.
5. `src/builtins.blood`: builtin implementations operating on `Env`/state.
6. `src/env.blood`: variables, positional parameters, options, functions.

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
