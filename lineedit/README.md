# lineedit

A small interactive line editor library for the zsh-blood REPL, written in Blood
0.0.26. It is a member of the root `workspace.blood` and `app` depends on it; the
library depends only on the sibling `completion` package (for Tab completion), so
it can also be checked and tested in package scope when `../completion` is present.
It uses the existing `std.sys.Tty` service for raw mode and
`std.sys.Tty.restore` for guaranteed terminal restoration, `std.sys.Stdio` for
byte input and stderr output, and `std.sys.Fs` for Tab completion and history files.
No extra FFI declarations or terminal packages are required.

## Files

| File | Contents |
| --- | --- |
| `package.blood` | Workspace member package manifest: caps (`.Stdio`, `.Tty`, `.Fs`, `.Env`) and the `.Path` dependency on `../completion` (`.Fs`). |
| `src/key.blood` | `Key`, streaming `KeyDecoder`, `decode_bytes`, `decode_str`, bracketed paste. |
| `src/buffer.blood` | `LineBuffer`, `LineState`, `KillRing`, `KeyOutcome`, editing/kill/cursor helpers. |
| `src/width.blood` | `scalar_width`, `display_width`, `visible_width` (wcwidth-like width + prompt escapes). |
| `src/history.blood` | `History`, `HistoryFormat`, history parsing/serialization/search and file I/O. |
| `src/complete.blood` | Legacy pure completion core and `complete_path` filesystem wrapper (public API kept). |
| `src/completion_glue.blood` | Adapter to the `completion` package: command-position detection, path/command candidate selection, tilde/quote insertion fixes, grouped listing. |
| `src/editor.blood` | `LineEditor`, `EditorConfig`, `LineResult`, `read_line`, raw/cooked drivers. |
| `src/main.blood` | Standalone demo executable used by the PTY smoke test. |
| `src/lineedit_tests.blood` | Unit tests and Capture/MockTty driver tests. |
| `tests/pty_smoke.py` | Real PTY smoke test against the built demo binary. |

## Public API (`namespace lineedit`)

### Reading lines

```blood
pub enum LineResult { Line(str), Eof, Interrupt }

pub struct EditorConfig {
    pub history_path: str = ""          // "" disables persistence
    pub history_limit: u64 = 10000
    pub history_format: HistoryFormat = HistoryFormat.Extended
    pub history_autosave: bool = false
    pub completion: bool = true
    pub bell: bool = true
    pub term_width: u64 = 0             // 0 = Tty.winsize, fallback 80
    pub overwrite: bool = false         // Insert toggles at runtime
    pub bracketed_paste: bool = true    // ESC[?2004h / ESC[?2004l on raw entry/exit
    pub completion_cwd: str = "."       // synced by app for path completion after cd
    pub completion_path: str = ""       // PATH for command-position completion
    pub completion_home: str = ""       // HOME for ~ / ~/ completion
    pub completion_matcher: str = ""    // completion matcher spec ("" = prefix)
}

pub struct LineEditor { /* history + cfg */ }

pub fn LineEditor.new() -> LineEditor
pub fn LineEditor.with_config(cfg: EditorConfig) -> LineEditor
pub fn LineEditor.with_history_path(path: str) -> LineEditor
pub fn LineEditor.set_completion_env(mut ed: LineEditor, cwd: str, path_var: str, home: str)
pub fn LineEditor.history(ed: LineEditor) -> History
pub fn LineEditor.history_len(ed: LineEditor) -> u64
pub fn LineEditor.history_entries(ed: LineEditor) -> Vec<str>
pub fn LineEditor.add_history(mut ed: LineEditor, line: str)
pub fn LineEditor.load_history(mut ed: LineEditor) needs { std.sys.Fs }
pub fn LineEditor.save_history(ed: LineEditor) -> () needs { std.sys.Fs } fails { std.sys.IoError }
pub fn LineEditor.read_line(mut ed: LineEditor, prompt: str) -> LineResult
    needs { std.sys.Stdio, std.sys.Tty, std.sys.Fs } fails { std.sys.IoError }

pub fn default_history_path() -> str needs { std.sys.Env }   // "$HOME/.zsh_history" or ""
pub fn read_cooked(prompt: str) -> LineResult needs { std.sys.Stdio } fails { std.sys.IoError }
pub fn read_line_secret(prompt: str) -> LineResult
    needs { std.sys.Stdio, std.sys.Tty } fails { std.sys.IoError }
pub fn read_raw_chars(prompt: str, count: u64) -> LineResult
    needs { std.sys.Stdio, std.sys.Tty } fails { std.sys.IoError }
pub fn terminal_width(configured: u64) -> u64 needs { std.sys.Tty }
```

`read_line` returns `.Line(str)` with the submitted text (the trailing newline is not
included), `.Eof` on Ctrl-D at an empty line / real EOF with an empty line, or `.Interrupt`
on Ctrl-C. The REPL should map `.Interrupt` to shell status `130`.

`read_line_secret` is the `read -s` driver: it enters raw mode, writes the prompt, and
collects a line without echoing typed characters (backspace removes one UTF-8 scalar).
`read_raw_chars` is the `read -q`/`read -k` driver: it enters raw mode, writes the
prompt, and returns up to `count` UTF-8 characters immediately, without waiting for
Enter, and echoes nothing. Both restore the
terminal mode on every exit path.

- The prompt and all editor echo/redraw/control output go to **stderr** through
  `std.sys.Stdio.write_err_bytes_no_sigpipe`; stdout is never written by the editor.
- On a TTY, stdin (fd 0) is put in raw mode with `std.sys.Tty.raw_mode` before the prompt
  and restored with `std.sys.Tty.restore` on every structured exit, including Ctrl-C,
  Ctrl-D, EOF, and I/O errors (`defer` plus an explicit restore on the success path).
- On non-TTY input (`Stdio.is_tty(0) == false`) `read_line` uses the cooked fallback:
  bytes are read until `\n`/CRLF with no editing; Ctrl-C returns `.Interrupt`, Ctrl-D on an
  empty line returns `.Eof`. The prompt string is still written to stderr if non-empty.
- `load_history` ignores missing or malformed files. `save_history` writes the configured
  path and propagates `IoError`; with `history_autosave = true`, a failed save after a
  submitted line is ignored so the prompt keeps working.

### Editing state (pure)

```blood
pub enum Key { Char(u32), Enter, Backspace, Delete, Left, Right, Up, Down, Home, End,
               Tab, CtrlC, CtrlD, CtrlG, CtrlU, CtrlK, CtrlW, CtrlL,
               CtrlR, CtrlT, CtrlV, CtrlY,
               AltB, AltD, AltF, AltY, AltBackspace, AltLeft, AltRight,
               Insert, PasteStart, PasteEnd, Esc, Unknown(u8) }

pub struct KeyDecoder { ... }
pub fn KeyDecoder.new() -> KeyDecoder
pub fn KeyDecoder.feed(mut dec: KeyDecoder, b: u8) -> Vec<Key>
pub fn KeyDecoder.take_paste(mut dec: KeyDecoder) -> str   // text between paste markers
pub fn decode_bytes(bytes: [u8]) -> Vec<Key>
pub fn decode_str(s: str) -> Vec<Key>

pub struct LineBuffer { /* UTF-8 text + byte cursor */ }
pub fn LineBuffer.new() -> LineBuffer
pub fn LineBuffer.with_text(text: str) -> LineBuffer
// text, len, cursor, is_empty, set_text, set_cursor, replace_range, insert_scalar,
// insert_scalar_overwrite, insert_str, backspace, delete, left, right, home, end,
// word_left, word_right, kill_to_end, kill_to_start, kill_word, kill_word_forward,
// transpose

pub struct KillRing { /* oldest..newest killed text */ }
pub fn KillRing.new() -> KillRing
// len, is_empty, get(index), entries_snapshot

pub enum KeyOutcome { Continue, Submit, Eof, Interrupt, PrevHistory, NextHistory,
                       Complete, ClearScreen, ReverseSearch }
pub struct LineState { /* LineBuffer + kill ring + flags */ }
pub fn LineState.new() -> LineState
// text, cursor, len, is_empty, set_text, set_cursor, replace_range, insert_paste,
// apply(key) -> KeyOutcome, overwrite, set_overwrite, is_quoted, kill_ring
pub fn word_start(text: str, cursor: u64) -> u64
pub fn scalar_count(s: str) -> u64

// Display width (src/width.blood)
pub fn scalar_width(c: u32) -> u64
pub fn display_width(s: str) -> u64
pub fn visible_width(s: str) -> u64   // strips ANSI CSI/OSC prompt escapes
```

### History

```blood
pub enum HistoryFormat { Plain, Extended }

pub struct History { /* entries, limit, format, navigation cursor + draft */ }
pub fn History.new() -> History
pub fn History.with_limit(limit: u64) -> History
pub fn History.set_format(mut h: History, format: HistoryFormat)
pub fn History.len(h: History) -> u64
pub fn History.is_empty(h: History) -> bool
pub fn History.get(h: History, index: u64) -> Option<str>
pub fn History.entries_snapshot(h: History) -> Vec<str>
pub fn History.add(mut h: History, line: str)         // ignores empty lines
pub fn History.reset_navigation(mut h: History)
pub fn History.previous(mut h: History, current: str) -> Option<str>
pub fn History.next(mut h: History) -> Option<str>
pub fn History.load_text(mut h: History, text: str)
pub fn History.to_text(h: History) -> str
pub fn History.load_file(mut h: History, path: str) -> ()
    needs { std.sys.Fs } fails { std.sys.IoError, std.Malformed }
pub fn History.load_file_or_empty(mut h: History, path: str) needs { std.sys.Fs }
pub fn History.save_file(h: History, path: str) needs { std.sys.Fs } fails { std.sys.IoError }
pub fn History.search_backward(h: History, query: str, before_exclusive: Option<u64>) -> Option<u64>

pub fn parse_history_line(line: str) -> Option<str>
pub fn parse_history_text(text: str) -> Vec<str>
```

Loading auto-detects both formats: every line is stripped of trailing `\r`; a line starting
with `: ` and containing `;` is read as simple extended history
(`: <begin>:<elapsed>;<command>`), everything else is a plain command line. Empty lines and
empty commands are skipped. `Extended` output writes deterministic `: 0:0;<command>` lines;
`Plain` writes one command per line. History navigation keeps the live line as a draft and
restores it after moving past the newest entry. Limits trim the oldest entries; `0` keeps
entries unbounded.

### Completion

The editor depends on the `completion` package (`.Path` dependency `../completion`,
caps `.Fs`) and uses its matcher/quoting/engine/sources for interactive Tab:

- `CompletionCandidate`/`Completion`/`complete_path` from `src/complete.blood`
  remain as a supported legacy public API.
- `EditorConfig.completion_cwd`/`completion_path`/`completion_home`/
  `completion_matcher` and `LineEditor.set_completion_env(cwd, path_var, home)`
  supply shell state; `app` syncs logical `PWD`, `PATH`, and `HOME` before each
  prompt (so completion follows `cd`).
- Command position (start of line, after separators/assignments/command
  keywords, and without `/` or leading `~`) completes PATH commands; an empty
  line lists PATH commands. Other words use path completion with quoting for
  spaces/special characters, `~`/`~/` via HOME, hidden files only with a
  leading dot, trailing `/` for directories, and a trailing space for unique
  files.
- Ambiguous matches: first Tab fills the longest common prefix; if there is no
  progress, or on the next Tab, a grouped listing (`files:`, `directories:`,
  `commands:`) is printed on its own line and the prompt/line is redrawn
  without touching the buffer. Further Tabs cycle candidates via
  `completion.MenuState` with wrap-around; any non-Tab key clears the menu.
- No matches emit BEL when `bell` is enabled.

```blood
pub fn LineEditor.set_completion_env(mut ed: LineEditor, cwd: str, path_var: str, home: str)
```

## Integration example

```blood
let path = lineedit.default_history_path()
let editor = if path.is_empty() {
    lineedit.LineEditor.new()
} else {
    lineedit.LineEditor.with_config(lineedit.EditorConfig {
        history_path: path.clone(),
        history_autosave: true,
    })
}
editor.load_history()

loop {
    match editor.read_line("$ ") catch {
        _ => return 1,
    } {
        lineedit.LineResult.Line(line) => { /* execute line via exec.run_script */ },
        lineedit.LineResult.Eof => { let _ = (try editor.save_history()).is_ok(); return 0 },
        lineedit.LineResult.Interrupt => { /* set status 130 and show a new prompt */ },
    }
}
```

Integrator notes:

- `lineedit` is a member of the root `workspace.blood`; `app` depends on it with caps
  `[.Stdio, .Tty, .Fs, .Env]`. `lineedit/package.blood` depends on `completion` via
  `.Path { path: "../completion" }` with `.Fs`. The root `blood test` includes all
  workspace member tests including completion and lineedit; run only the package
  tests with `blood test src/lineedit_tests.blood --all-errors` from `lineedit/`
  (the sibling `../completion` package must exist).
- `src/main.blood` is only the demo/smoke executable. Because Blood forbids a non-root
  workspace member's `main` from carrying `needs` as a binary entry, build the demo from
  a standalone copy of `package.blood` + `src/` outside the workspace, with the
  sibling `completion` package copied to `../completion` (for example
  `/tmp/ai-agent/lineedit/lineedit-src` and `/tmp/ai-agent/lineedit/completion`),
  using `blood build lineedit.main -o /tmp/ai-agent/lineedit/lineedit-demo`; this
  copy is only for the demo build and does not change the workspace membership of
  `lineedit/` or the `app` dependency. The app entry depends on the library
  normally. If the demo is unwanted in the workspace, the integrator may drop
  `src/main.blood` without affecting the library API.

## Terminal sequences handled

- Printable UTF-8 input (decoded scalars, up to 4 bytes, split across reads).
- Enter: `\r` (CR) and `\n` (LF).
- Backspace: `0x7f` (DEL) and `0x08` (BS); deletes one UTF-8 scalar.
- Delete: CSI `3~`; Insert: CSI `2~` (toggles overwrite mode).
- Left/Right: CSI `D`/`C`, SS3 `OD`/`OC`; also Ctrl-B/Ctrl-F.
- Alt-Left/Right: CSI `1;3D`/`1;3C` (also `1;5D`/`1;5C`); Alt-b/Alt-f move words.
- Up/Down: CSI `A`/`B`, SS3 `OA`/`OB`; also Ctrl-P/Ctrl-N.
- Home/End: CSI `H`/`F`, CSI `1~`/`4~`/`7~`/`8~`, SS3 `OH`/`OF`; also Ctrl-A/Ctrl-E.
- Tab (`0x09`), Ctrl-C (`0x03`), Ctrl-D (`0x04`), Ctrl-U (`0x15`), Ctrl-K (`0x0b`),
  Ctrl-W (`0x17`), Ctrl-L (`0x0c`, clear screen + redraw).
- Alt/Meta: ESC `b`/`f`/`d`/`y`, ESC DEL/BS (kill word backward), Alt-y yank-pop.
- Ctrl-Y yank, Ctrl-T transpose, Ctrl-V quoted-insert (next key inserted literally),
  Ctrl-R reverse incremental history search, Ctrl-G cancels search.
- Bracketed paste: `ESC[?2004h` on raw entry, `ESC[?2004l` on every exit, and
  `ESC[200~ ... ESC[201~` is inserted literally without interpreting keys/newlines.
- Kill ring: Ctrl-U/Ctrl-K/Ctrl-W/Alt-Backspace/Alt-d record killed text; consecutive
  kills merge (backward kills prepend, forward kills append); Ctrl-Y yanks newest.

Display width and redraw:

- `scalar_width`/`display_width` apply a wcwidth-like range table: combining marks,
  variation selectors, joiners, format characters and controls are zero-width; CJK and
  emoji ranges are two cells; other scalars are one cell.
- `visible_width` strips ANSI CSI/OSC sequences from the prompt so prompt columns are
  computed from visible text. The prompt itself is still written verbatim.
- Redraw reserves the last column, clips to the configured/ioctl width (`term_width`, then
  `Tty.winsize`, fallback 80) and scrolls horizontally so the cursor stays visible; cursor
  left movement uses display cells rather than scalar counts.

Not handled (documented limitations):

- No full Unicode East Asian Width/emoji cluster tables or grapheme-cluster cursor
  movement; combining marks are zero-width and scalars are edited individually.
- `COLUMNS` is not read from the environment (width comes from `EditorConfig.term_width`
  or `Tty.winsize`); custom `Stdio` layers must implement `read_in_max`, and the editor
  still reads one byte at a time.
- No multiline editing/continuation prompts: pasted or quoted-inserted newlines/control
  characters are stored literally in the line and hidden during single-line redraw.
- Completion is a practical subset: `compinit`/`compadd`/`compdef`/`compset`
  exist as minimal/practical builtins in `exec` and the editor supports
  scripted completion round-trips (`EditorConfig.completion_scripted`,
  `arm_external`, `read_line_resuming`, `LineResult.Complete`) so the REPL can
  run compdef functions through the shell; there is no `zstyle`, no fpath
  completion-library loading, no `~user`/`$VAR`/glob completion, no
  executable-bit check for PATH commands, no hidden-file cycling beyond an
  explicit leading dot, single-column grouped listings, and
  repeated-Tab menu cycling (no arrow-key/Insert menu widget).
- No quote-aware word boundaries for editing keys (completion insertion itself
  respects adjacent open quotes).
- No mouse, syntax highlighting, per-entry history edit preservation, history timestamps
  (extended output uses `: 0:0;`), or duplicate suppression. Search is substring-based
  (case-sensitive) and does not highlight matches.
- Raw mode is full raw (`std.sys.Tty.raw_mode` clears `ICANON`, `ECHO`, `ISIG`, `OPOST`);
  Ctrl-C is therefore a byte handled by the editor, not a signal. A terminal that ignores
  bracketed paste still works, but pasted newlines then arrive as Enter.
- The cooked non-TTY fallback has no editing, prompt redraw, history, or completion.

## Verification

From the `lineedit/` package directory (it is a workspace member):

```sh
export PATH="$HOME/.blood/toolchains/v0.0.26:$PATH"
export BLOOD_CACHE_DIR=/mnt/remote-cache/blood-cache
flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3 \
  env BLOOD_JOBS=1 blood check --all-errors
flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3 \
  env BLOOD_JOBS=1 blood test src/lineedit_tests.blood --all-errors
# Standalone demo copy (outside the workspace, see integration notes):
mkdir -p /tmp/ai-agent/lineedit/lineedit-src /tmp/ai-agent/lineedit/completion
cp -r package.blood src /tmp/ai-agent/lineedit/lineedit-src/
cp -r ../completion/package.blood ../completion/src /tmp/ai-agent/lineedit/completion/
cat > /tmp/ai-agent/lineedit/workspace.blood <<'WB'
Workspace {
    toolchain: "0.0.26"
    members: ["lineedit-src", "completion"]
}
WB
(cd /tmp/ai-agent/lineedit && flock /tmp/opencode/zsh-blood-build.lock \
  nice -n 19 ionice -c 3 env BLOOD_JOBS=1 blood build lineedit.main \
  -o /tmp/ai-agent/lineedit/lineedit-demo)
python3 tests/pty_smoke.py /tmp/ai-agent/lineedit/lineedit-demo
```

Measured results in this worktree (2026-12-31): `blood check --all-errors` ok;
`blood test src/lineedit_tests.blood --all-errors` 34/34 passed (includes completion
adapter/driver tests for command position, quoting/escaping, tilde, hidden files,
PATH commands and menu cycling, plus two scripted-completion round-trip tests);
standalone demo build ok;
`pty_smoke.py` prints `PTY SMOKE OK` (raw mode + bracketed paste entered, editing, Up
history, Tab completion common/list/file/dir, bracketed paste literal insert, Alt word
movement / kill word / Ctrl-Y yank, Ctrl-T transpose, Insert overwrite mode, Ctrl-R
search accept and Ctrl-G cancel, Unicode wide-character editing, Ctrl-C interrupt +
recovery, Ctrl-D EOF + bracketed paste disabled + termios restoration, history file
autosave). Only Linux was exercised. The app REPL adds
`app/tests/pty_completion.py` covering spaces, tilde, command completion and
menu cycling.
