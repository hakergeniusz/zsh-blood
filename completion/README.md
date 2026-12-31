# completion

A standalone zsh compsys-style completion package for zsh-blood, written in Blood
0.0.26. It is designed like `lineedit/`: independent of `app/`, `exec/`, and
`lineedit/`, testable on its own, and ready to be wired into interactive
completion later.

Pure matching, quoting, argument parsing, listing and menu state need no
capabilities. Filesystem-backed path and PATH command completion use
`std.sys.Fs`.

## Files

| File | Contents |
| --- | --- |
| `package.blood` | Standalone package manifest (`name: "completion"`, `src: "src"`, caps `.Fs`, test caps `.Fs` + `.Env` for `TempDir` tests). |
| `src/types.blood` | `Candidate`, `CandidateKind`, `CompletionContext`, `QuoteState`, `Insertion`, `EnvVar`, matcher/path/command option structs and candidate helpers. |
| `src/matcher.blood` | Matcher spec parsing, prefix/contains/suffix/exact/fuzzy matching, mapping normalization, filtering, deduplication and deterministic sorting. |
| `src/quote.blood` | Word/quote scanning (`context_from_line`), unquoting, shell escaping and quoting, `render_for_quote`, `apply_insertion`. |
| `src/engine.blood` | `CompletionResult`, `CandidateGroup`, grouped listing formatting, completion engine, `MenuState` navigation and `CompState` (`compset`/`compadd`-style state). |
| `src/sources.blood` | `_files`-equivalent path candidates, PATH command candidates, and builtin/function/variable/alias helpers over caller-provided lists. |
| `src/arguments.blood` | Practical `_arguments` specification parser and simple option/argument suggestion helpers. |
| `src/completion_tests.blood` | 28 unit tests (matching, sorting, quoting, engine, menu, path with MemFs and real `TempDir`, commands, argument specs, compstate, Unicode). |

## Public API (`namespace completion`)

### Candidates and context (`src/types.blood`)

```blood
pub enum CandidateKind { File Dir Alias Function Builtin Option Command Variable Other }
pub enum QuoteState { Bare Single Double Escaped }

pub struct Candidate {
    pub name: str
    pub description: str = ""
    pub group: str = "default"
    pub priority: i64 = 0i64
    pub kind: CandidateKind = CandidateKind.Other
    pub suffix: str = ""           // appended after insertion text; Dir defaults to "/"
    pub display: str = ""          // overrides name in listings
    pub insertion: str = ""        // overrides name as inserted text (suffix still applies)
    pub unique: bool = false       // append a trailing space on a sole match
}

pub struct CompletionContext {
    pub line: str
    pub cursor: u64
    pub word_start: u64
    pub word_end: u64
    pub prefix: str                // raw text from word_start to cursor
    pub quote: QuoteState = QuoteState.Bare
    pub cwd: str = "."
    pub env_path: str = ""         // colon-separated PATH for command completion
    pub env: Vec<EnvVar> = []      // optional bindings (e.g. HOME)
}

pub struct Insertion { pub start: u64 pub end: u64 pub replacement: str pub line: str }
```

Helpers: `Candidate.new`, `Candidate.with_kind`, `Candidate.described`,
`Candidate.base_suffix`, `Candidate.insertion_text`, `Candidate.display_text`,
`default_group_for`.

### Matching, filtering and sorting (`src/matcher.blood`)

- `parse_matcher_spec(str) -> MatcherSpec` accepts whitespace-separated tokens:
  `b` (prefix, default), `l` (contains), `r` (suffix), `e` (exact),
  `f` (fuzzy subsequence), `i` (ASCII case-insensitive) and `m:from=to`
  (`m:{a-z}={A-Z}` expands brace ranges; mappings are applied to both pattern
  and candidate).
- `parse_matcher_list(str)` parses `|`-separated alternatives.
- `spec_matches`, `specs_match`, `normalize_for_matcher`, `lower_ascii`.
- `spec_from_options`, `candidate_matches`, `filter_candidates`,
  `filter_with_matcher_list`, `dedupe_candidates`, `sort_candidates`.
- Sorting is deterministic: `group_order` rank, then higher `priority`, then
  numeric-aware display-name comparison (case-folded by default), then
  description and insertion text as tie-breakers.

### Quoting and insertion ranges (`src/quote.blood`)

```blood
pub fn context_from_line(line: str, cursor: u64, cwd: str) -> CompletionContext
pub fn unquote_prefix(raw: str) -> str
pub fn context_unquoted_prefix(ctx: CompletionContext) -> str
pub fn needs_quoting(s: str) -> bool
pub fn escape_backslash_word(s: str) -> str
pub fn escape_single_content(s: str) -> str
pub fn escape_double_content(s: str) -> str
pub fn quote_word(s: str, style: ShellQuote, force: bool) -> str
pub fn render_for_quote(text: str, state: QuoteState) -> str
pub fn apply_insertion(ctx: CompletionContext, replacement: str) -> Insertion
```

`context_from_line` tracks bare/single/double/backslash state up to the cursor,
finds byte `word_start`/`word_end` on UTF-8 scalar boundaries and returns the
raw `prefix`. Insertion always replaces the whole `[word_start, word_end)` word
range.

### Engine, listing and menu (`src/engine.blood`)

```blood
pub struct CompletionOptions {
    pub matcher: MatcherOptions = MatcherOptions {}
    pub listing_width: u64 = 0u64          // 0 = auto (max display width + 2)
    pub unique_space: bool = true
    pub group_labels: Vec<GroupLabel> = []
}

pub fn complete(ctx: CompletionContext, candidates: Vec<Candidate>) -> CompletionResult
pub fn complete_with(ctx, candidates, options) -> CompletionResult
pub fn CompletionEngine.new() -> CompletionEngine
pub fn CompletionEngine.with_options(options) -> CompletionEngine
pub fn CompletionEngine.run(eng, ctx, candidates) -> CompletionResult
pub fn common_prefix(strings: Vec<str>) -> str
pub fn group_candidates(candidates, labels) -> Vec<CandidateGroup>
pub fn format_listing(groups, width: u64) -> str
```

`CompletionResult` exposes `candidates` (filtered, deduped, sorted), `groups`
(grouped with descriptions), `common_prefix`, `insertion` (replacement range and
resulting line), `ambiguous`, `no_match`, `bell` and `listing`. A single match
gets its suffix and, when `Candidate.unique` and `unique_space` are set, a
trailing space (directories ending in `/` never get a space). On ambiguity the
longest common prefix is inserted; `bell` is true on no match or when the common
prefix cannot extend the typed pattern. No match leaves the line unchanged.

`MenuState` is a pure menu cursor: `new`, `len`, `is_active`, `original`,
`current`, `next`, `prev` (both wrap), `select`, `index`, `selected_text`,
`apply_current` and `clear`.

### `compset` / `compadd` state (`src/engine.blood`)

`CompState` is a pure mutable state object with `context_name`, `group`,
`group_description`, `prefix`, `matcher`, `candidates` and `group_labels`:

- Setters: `set_context`, `set_group`, `set_description`, `set_prefix`,
  `set_matcher`.
- `add` (candidate, current group fallback, dedupe by insertion text keeping the
  higher-priority duplicate), `add_named`, `add_all`.
- `matches(pattern)` (empty pattern uses the stored prefix; uses stored matcher),
  `complete(ctx, options)` (uses stored matcher and group labels when options do
  not override them).

### Built-in sources (`src/sources.blood`)

```blood
pub fn path_candidates(pattern, cwd, opts: PathOptions, env: Vec<EnvVar>) -> Vec<Candidate>
    needs { std.sys.Fs }
pub fn complete_path(token: str, cwd: str) -> Vec<Candidate> needs { std.sys.Fs }
pub fn path_candidates_for_context(ctx, opts) -> Vec<Candidate> needs { std.sys.Fs }
pub fn command_candidates(prefix, path_var, opts: CommandOptions) -> Vec<Candidate>
    needs { std.sys.Fs }
pub fn command_candidates_for_context(ctx, opts) -> Vec<Candidate> needs { std.sys.Fs }
pub fn expand_tilde(path, home) -> str
pub fn env_value(env, name) -> str
pub fn builtin_candidates(prefix, names) -> Vec<Candidate>
pub fn function_candidates(prefix, names) -> Vec<Candidate>
pub fn variable_candidates(prefix, names) -> Vec<Candidate>
pub fn alias_candidates(prefix, names) -> Vec<Candidate>
pub fn name_candidates(prefix, names, kind, group, description, unique) -> Vec<Candidate>
```

Path completion lists the directory with `std.sys.Fs.list`, includes hidden
entries only when the typed basename starts with `.` (or `include_hidden` is
set), keeps dirs as `CandidateKind.Dir` (trailing `/`), gives files
`unique = append_space`, and expands a leading `~`/`~/` from `PathOptions.home`
or `HOME` in `env`. Command completion walks colon-separated PATH entries
(empty means `.`), skips directories, and deduplicates repeated names.

### `_arguments` subset (`src/arguments.blood`)

```blood
pub fn parse_argument_spec(raw: str) -> Option<OptionSpec>
pub fn parse_arguments(specs: Vec<str>) -> Vec<OptionSpec>
pub fn action_alternatives(action: str) -> Vec<str>
pub fn complete_action(spec, prefix, option_name) -> ArgumentCompletion
pub fn complete_arguments(specs, prefix) -> ArgumentCompletion
pub fn complete_arguments_with_used(specs, prefix, used) -> ArgumentCompletion
pub fn complete_argument_line(specs, tokens, current_prefix) -> ArgumentCompletion
```

Supported spec forms (documented practical subset):

- `-a`, `--long`, `-a[description]`, `--long[description]`
- `-a+` / `--out+` required argument, `-a=` / `--color=` optional argument with
  `attached_equals = true`
- `:message:action` (required), `::message:action` (optional) after an option or
  as a positional spec
- `*` leading repeat marker on options or positionals
- leading `(group)` exclusion list, e.g. `(-a -b)-c[desc]:arg:action`
- actions `->state` (sets `OptionSpec.state`), `(a b c)` literal alternatives,
  and opaque actions such as `_files` (stored; caller resolves them)

`complete_arguments*` suggests option names matching a dash prefix, honors
`used` options and exclusions, evaluates literal `(a b)` actions and `->state`,
and `complete_argument_line` recognizes a pending option argument from already
typed tokens. Attached `--opt=value` forms are not interpreted.

## Integration notes

- The package is a workspace member (`workspace.blood`) and a `.Path`
  dependency of `lineedit` (`../completion`); `app` also lists it with `.Fs`
  caps.
- The interactive adapter lives in `lineedit/src/completion_glue.blood` and
  `lineedit/src/editor.blood`: it builds a `CompletionContext` from the line,
  chooses PATH command completion in command position (when the word has no
  `/` or leading `~`) and path completion otherwise, runs
  `complete_with`, applies the returned insertion with cursor placement, and
  preserves a leading unescaped `~` in bare words.
- Tab on an ambiguous word fills the common prefix; when there is no progress
  (or on the next Tab after a prefix fill) it prints a grouped listing built
  from `CompletionResult.groups` and leaves the line unchanged; subsequent Tabs
  drive `MenuState.next` to cycle candidates (with wrap-around). Any non-Tab
  key or line submission clears the menu.
- Shell builtins (`exec/src/compsys.blood`) now wire a compsys-style layer to
  this engine: `compinit` (minimal, idempotent, `-d` clears definitions),
  `compdef` (define/alias/list/delete), `compadd` (practical option subset
  including `-a`, `-d`, `-k`, `-f`, `-q`, `-S`, `-P`, `-p`, `-M`, `-X`, `-J`,
  `-V`, `-O`, `-D`, `-A`, `-E`, and no-op `-Q`/`-U`/`-o`/`-W`), `compset`
  (`-P`/`-p`/`-S`/`-s` test-and-strip on `PREFIX`/`SUFFIX` updating
  `IPREFIX`/`ISUFFIX`, plus zsh-blood state setters `-A`/`-g`/`-d`/`-M`), and
  builtin helper fallbacks `_files`, `_directories`, `_commands`,
  `_path_files`, `_arguments`. The REPL delegates Tab to a registered
  `compdef` function (or `_cmd` convention function), sets compsys context
  variables (`words`, `CURRENT`, `PREFIX`, `SUFFIX`, `IPREFIX`, `ISUFFIX`,
  `curcontext`, `compstate`), collects `compadd` candidates and feeds them
  through the normal listing/menu/quoting path. Default in-process sources are
  still used when no `compinit`/`compdef` is active.
- `completion/src/shellpos.blood` owns `command_position` and
  `split_line_words`; both `lineedit` and the shell driver use the same rules.
- Callers supply PATH (`ctx.env_path`), HOME (`ctx.env`), and the
  builtin/function/variable/alias name lists; the REPL syncs logical `PWD`,
  `PATH`, and `HOME` before each prompt. This package does not read shell
  runtime state itself.
- The filesystem sources only need `std.sys.Fs`; pure APIs are `provide`-free.

## Limitations

- Matcher specs are a practical subset: `b`, `l`, `r`, `e`, `f`, `i`, `m:from=to`
  and `|` alternatives (first non-empty spec wins). Zsh wildcard pattern mappings
  (e.g. `r:|[._-]=*`), multiline specs, and full compsys matcher flags are not
  implemented. `f` is a plain subsequence test with no ranking.
- Case-insensitive matching/sorting folds ASCII A-Z only. UTF-8 scalar
  boundaries are respected everywhere for slicing, prefix matching, listings and
  fuzzy matching, but Unicode case folding is not implemented.
- Quoting handles shell words and open single/double/backslash states. It does
  not parse command substitution, parameter expansion, nested quotes beyond the
  simple scan, or close an open quote for the caller; completing inside quotes
  re-opens the quote and leaves it open.
- Path completion supports `~` and `~/` via a supplied home directory, not
  `~user`, `$VAR`, glob patterns, or symlink/follow-dir semantics (only
  `FileKind.Dir` gets `/`). Path source filtering is case-sensitive; the engine
  matcher is applied afterwards.
- Command completion from PATH has no executable-bit check; it offers non-dir
  entries.
- Listing padding uses Unicode scalar count, not terminal cell width (`wcwidth`),
  so wide CJK/emoji columns may not align in a real terminal.
- `_arguments` parsing/suggestion is intentionally limited as listed above:
  opaque actions (`_files`, `_command_names`, ...) are returned for the caller
  to resolve; `--opt=value` attached forms, nested actions and full zsh
  `_arguments` semantics (option stacking, state machine execution) are absent.
- MenuState tracks selection/cycling; terminal drawing, key handling and line
  mutation stay with the caller (integrated in `lineedit` as a simple
  repeated-Tab cycle, not a full zle menu widget or arrow-key menu).
- No `zstyle` configuration, no fpath/autoload loading of zsh's completion
  functions (`_git`, `_complete`, ...), and no full `_arguments` state machine;
  the builtin helpers cover `_files`/`_directories`/`_commands`/`_path_files`
  and a practical `_arguments` subset. `compadd` `-Q`/`-U`/`-o`/`-W` are accepted
  as no-ops; `-f` marks candidates as file-kind. No `~user`, `$VAR` or glob
  completion, and PATH commands are not checked for the executable bit.
- `compinit` is a minimal builtin (does not write/read a compdump or load
  fpath functions); `compadd` outside a completion function reports zsh's
  "can only be called from completion function" error and status 1.
