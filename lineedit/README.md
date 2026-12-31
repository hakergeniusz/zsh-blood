# lineedit

A small, standalone interactive line editor for the zsh-blood REPL, written in Blood
0.0.26. It uses the existing `std.sys.Tty` service for raw mode and `std.sys.Tty.restore`
for guaranteed terminal restoration, `std.sys.Stdio` for byte input and stderr output,
and `std.sys.Fs` for Tab completion and history files. No extra FFI declarations or
terminal packages are required.

## Files

| File | Contents |
| --- | --- |
| `package.blood` | Standalone package manifest/caps (`.Stdio`, `.Tty`, `.Fs`, `.Env`). |
| `src/key.blood` | `Key`, streaming `KeyDecoder`, `decode_bytes`, `decode_str`. |
| `src/buffer.blood` | `LineBuffer`, `LineState`, `KeyOutcome`, editing/kill/cursor helpers. |
| `src/history.blood` | `History`, `HistoryFormat`, history parsing/serialization and file I/O. |
| `src/complete.blood` | Pure completion core and `complete_path` filesystem wrapper. |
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
}

pub struct LineEditor { /* history + cfg */ }

pub fn LineEditor.new() -> LineEditor
pub fn LineEditor.with_config(cfg: EditorConfig) -> LineEditor
pub fn LineEditor.with_history_path(path: str) -> LineEditor
pub fn LineEditor.history(ed: LineEditor) -> History
pub fn LineEditor.history_len(ed: LineEditor) -> u64
pub fn LineEditor.add_history(mut ed: LineEditor, line: str)
pub fn LineEditor.load_history(mut ed: LineEditor) needs { std.sys.Fs }
pub fn LineEditor.save_history(ed: LineEditor) -> () needs { std.sys.Fs } fails { std.sys.IoError }
pub fn LineEditor.read_line(mut ed: LineEditor, prompt: str) -> LineResult
    needs { std.sys.Stdio, std.sys.Tty, std.sys.Fs } fails { std.sys.IoError }

pub fn default_history_path() -> str needs { std.sys.Env }   // "$HOME/.zsh_history" or ""
pub fn read_cooked(prompt: str) -> LineResult needs { std.sys.Stdio } fails { std.sys.IoError }
```

`read_line` returns `.Line(str)` with the submitted text (the trailing newline is not
included), `.Eof` on Ctrl-D at an empty line / real EOF with an empty line, or `.Interrupt`
on Ctrl-C. The REPL should map `.Interrupt` to shell status `130`.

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
               Tab, CtrlC, CtrlD, CtrlU, CtrlK, CtrlW, CtrlL, Esc, Unknown(u8) }

pub struct KeyDecoder { ... }
pub fn KeyDecoder.new() -> KeyDecoder
pub fn KeyDecoder.feed(mut dec: KeyDecoder, b: u8) -> Vec<Key>
pub fn decode_bytes(bytes: [u8]) -> Vec<Key>
pub fn decode_str(s: str) -> Vec<Key>

pub struct LineBuffer { /* UTF-8 text + byte cursor */ }
pub fn LineBuffer.new() -> LineBuffer
pub fn LineBuffer.with_text(text: str) -> LineBuffer
// text, len, cursor, is_empty, set_text, replace_range, insert_scalar, insert_str,
// backspace, delete, left, right, home, end, kill_to_end, kill_to_start, kill_word

pub enum KeyOutcome { Continue, Submit, Eof, Interrupt, PrevHistory, NextHistory,
                       Complete, ClearScreen }
pub struct LineState { /* LineBuffer */ }
pub fn LineState.new() -> LineState
// text, cursor, len, is_empty, set_text, replace_range, apply(key) -> KeyOutcome
pub fn word_start(text: str, cursor: u64) -> u64
pub fn scalar_count(s: str) -> u64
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

```blood
pub struct CompletionCandidate { pub name: str, pub is_dir: bool }
pub struct Completion { pub matches: Vec<str>, pub common: str }

pub fn common_prefix(matches: Vec<str>) -> str
pub fn complete_in(token: str, dir_part: str, base: str,
                   candidates: Vec<CompletionCandidate>) -> Completion
pub fn complete_token(token: str, candidates: Vec<CompletionCandidate>) -> Completion
pub fn complete_path(token: str) -> Completion needs { std.sys.Fs }
```

`complete_path` splits the token at the last `/`, lists the current directory (`.`) or the
prefix directory, filters entries by `starts_with(base)`, sorts matches, skips dotfiles
unless the typed basename starts with `.`, and appends `/` to directory matches. On Tab:

- one match: replace the word; regular files get a trailing space, directories only `/`;
- multiple matches with a longer common prefix: fill the common prefix;
- multiple matches with no common progress: print the sorted match list on its own line
  and redraw the prompt/line;
- no matches: emit BEL when `bell` is enabled.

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

- The package is currently standalone (not listed in the root `workspace.blood`), so run
  `blood check`/`blood test` from `lineedit/`. To make it a workspace member, add
  `"lineedit"` to root `workspace.blood` members; app must also add `.Tty` to its `caps`
  and a `Dep { name: "lineedit", caps: [.Stdio, .Tty, .Fs, .Env] }` (the same caps the
  package declares). Existing `app/src/main.blood` and `exec/` are untouched.
- `src/main.blood` is only the demo/smoke executable. Because Blood forbids a non-root
  workspace member's `main` from carrying `needs` as a binary entry, build the demo from
  the standalone `lineedit/` package (`blood build lineedit.main -o lineedit-demo`); the
  app entry can depend on the library normally. If the demo is unwanted in the workspace,
  the integrator may drop `src/main.blood` without affecting the library API.

## Terminal sequences handled

- Printable UTF-8 input (decoded scalars, up to 4 bytes, split across reads).
- Enter: `\r` (CR) and `\n` (LF).
- Backspace: `0x7f` (DEL) and `0x08` (BS); deletes one UTF-8 scalar.
- Delete: CSI `3~`.
- Left/Right: CSI `D`/`C`, SS3 `OD`/`OC`; also Ctrl-B/Ctrl-F.
- Up/Down: CSI `A`/`B`, SS3 `OA`/`OB`; also Ctrl-P/Ctrl-N.
- Home/End: CSI `H`/`F`, CSI `1~`/`4~`/`7~`/`8~`, SS3 `OH`/`OF`; also Ctrl-A/Ctrl-E.
- Tab (`0x09`), Ctrl-C (`0x03`), Ctrl-D (`0x04`), Ctrl-U (`0x15`), Ctrl-K (`0x0b`),
  Ctrl-W (`0x17`), Ctrl-L (`0x0c`, clear screen + redraw).

Not handled (documented limitations):

- No Alt/Meta keys or modifier sequences (`ESC [1;5C` etc. are ignored as unknown). A bare
  ESC is held pending until the next byte arrives.
- No bracketed paste, no mouse, no line wrapping/vertical cursor movement; a long line is
  redrawn with `\r` + prompt + text and relies on the terminal wrapping. Cursor movement
  counts Unicode scalars as one column (combining marks and East Asian wide characters can
  misplace the cursor).
- No quote-aware word boundaries, no filename escaping, no `~` expansion in completion,
  no menu/multi-column completion, no hidden-file cycling beyond an explicit leading dot.
- No multiline editing/continuation prompts, no syntax highlighting, no per-entry history
  edit preservation, no history timestamps (extended output uses `: 0:0;`), no duplicate
  suppression.
- Raw mode is full raw (`std.sys.Tty.raw_mode` clears `ICANON`, `ECHO`, `ISIG`, `OPOST`);
  Ctrl-C is therefore a byte handled by the editor, not a signal. On Linux `Tty.Live` uses
  `TCSETSF`, so type-ahead/remainder of a multi-line paste may be flushed on entry/restore.
- The cooked non-TTY fallback has no editing, prompt redraw, history, or completion.
- Custom `Stdio` layers must implement `read_in_max`; the editor reads one byte at a time
  to avoid losing paste bytes between prompts.

## Verification

From the standalone package directory:

```sh
export PATH="$HOME/.blood/toolchains/v0.0.26:$PATH"
export BLOOD_CACHE_DIR=/var/cache/zstd5/zsh-blood-cache
flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3 \
  env BLOOD_JOBS=1 blood check
flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3 \
  env BLOOD_JOBS=1 blood test
flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3 \
  env BLOOD_JOBS=1 blood build lineedit.main -o /tmp/ai-agent/lineedit/lineedit-demo
python3 tests/pty_smoke.py /tmp/ai-agent/lineedit/lineedit-demo
```

Measured results in this worktree (2026-12-31): `blood check` ok; `blood test` 19/19
passed; demo build ok; `pty_smoke.py` prints `PTY SMOKE OK` (raw mode entered, editing,
Up history, Tab completion common/list/file/dir, Ctrl-C interrupt + recovery, Ctrl-D EOF +
termios restoration, history file autosave). Only Linux was exercised.
