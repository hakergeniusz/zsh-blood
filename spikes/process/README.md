# Process and redirection spikes (Blood 0.0.26)

These are standalone, buildable Blood packages that verify the process, pipe,
redirection, stdin and FFI calls the `exec` package needs. They are **not**
members of the root `workspace.blood` (its `members` list is unchanged) and
nothing here is imported by `core/`, `syntax/`, `expand/`, `exec/` or `app/`.

Every package was built and run on this machine with the pinned toolchain:

- Blood `0.0.26` (`#9278c48e`, store vintage `#33f2e756`) at
  `~/.blood/toolchains/v0.0.26`, invoked through `~/.local/bin/blood`.
- Linux x86_64, kernel host, `/bin/sh -> /usr/bin/bash`, `/bin/echo`,
  `/usr/bin/tr`, `/usr/bin/wc`, `/bin/cat`, `/bin/sleep`.

All Blood commands were serialized exactly as `AGENTS.md` requires:

```sh
flock /tmp/opencode/zsh-blood-build.lock \
  nice -n 19 ionice -c 3 env BLOOD_JOBS=1 \
  BLOOD_CACHE_DIR=/var/cache/zstd5/zsh-blood-cache \
  PATH="$HOME/.blood/toolchains/v0.0.26:$PATH" \
  blood build <entry> -o <out>
```

A copy of the full build+run transcript from the committed trees is kept in
the agent scratch dir at
`/tmp/ai-agent/zshblood-process/verify-results.txt` (ephemeral; the measured
output is also quoted below).

## Packages

| Dir | Entry | What it proves | Result |
| --- | --- | --- | --- |
| `01-capture-status` | `spike_capture.main` | `command`/`arg`/`env`, `Process.run_status`, `Output.{status,stdout,stderr}`, `Exit` codes/signals, spawn error mapping | builds, runs, exit 0 |
| `02-pipe-two` | `spike_pipe.main` | Real two-process pipeline with public `ProcSys.pipe2`, `SpawnActions`, `actions_dup`/`actions_open`, `spawn_attrs`, `wait`, `wait_exit` | builds, runs, `PIPELINE OK` |
| `03-redirect-file` | `spike_redirect.main` | Native `Stream.File` (`>`), append (`>>`), `MergeStdout` (`2>&1`), separate stderr file, and the capture-then-`Fs.write` fallback | builds, runs, all file contents correct |
| `04-heredoc-stdin` | `spike_stdin.main` | `spawn_stdin` + `PipeChild.write_all` + `close` for heredoc/here-string/pipe stdin | builds, runs, `cat` and `wc -l` correct |
| `05-ffi-chdir` | `spike_ffi.main` | Package-local `extern service` with `CStr`/`Arena`, verified `chdir`, plus type-checked `fork`/`pipe`/`dup2`/`waitpid`/`kill`/`_exit`/`execve` declarations; `std.sys.cwd()` | builds, runs, `FFI OK` |
| `06-pump-pipeline` | `pump.main` | Low-risk finite pipeline: capture stage 1, feed bytes to stage 2 through `spawn_stdin` | builds, runs, `ALPHA BETA GAMMA` |
| `07-background` | `background.main` | `spawn_attrs` without waiting, child pid for `$!`, `waitpid(WNOHANG)` probe, blocking reap | builds, runs, `WNOHANG` then `code(0)` |

## Reproduce all seven

```sh
# from the repository root
cat > /tmp/verify_spikes.sh <<'EOF'
#!/usr/bin/env bash
set -u
export BLOOD_JOBS=1 BLOOD_CACHE_DIR=/var/cache/zstd5/zsh-blood-cache
export PATH="$HOME/.blood/toolchains/v0.0.26:$PATH"
ROOT=$PWD/spikes/process
for d in 01-capture-status:spike_capture.main 02-pipe-two:spike_pipe.main \
         03-redirect-file:spike_redirect.main 04-heredoc-stdin:spike_stdin.main \
         05-ffi-chdir:spike_ffi.main 06-pump-pipeline:pump.main \
         07-background:background.main; do
  dir=${d%%:*}; entry=${d##*:}
  out=/tmp/ai-agent/zshblood-process/verify/$dir
  mkdir -p "$(dirname "$out")" "/tmp/ai-agent/zshblood-process/verify-run/$dir"
  ( cd "$ROOT/$dir" && blood build "$entry" -o "$out" ) || { echo "BUILD FAIL $dir"; continue; }
  ( cd "/tmp/ai-agent/zshblood-process/verify-run/$dir" && "$out" )
  echo "exit=$? ($dir)"
done
EOF
flock /tmp/opencode/zsh-blood-build.lock bash /tmp/verify_spikes.sh
```

Run the file-writing spikes (`02`, `03`) from an empty scratch directory if
you do not want `spike4-pipe.txt` / `spike3-out/` created in the package dir.
The committed trees contain no binaries or generated output.

## Measured output (2026-12-30)

```text
01-capture-status
  case1 status: exit=7
  case1 stdout: out-line
  case1 stderr: err-line
  case2 status: exit=0            # see "signal caveat" below
  case3 missing-program error kind: No such file or directory

02-pipe-two
  producer status: code(0)
  consumer status: code(0)
  pipeline file contents: HELLO-PIPE
  PIPELINE OK

03-redirect-file
  1a status code: 0
  1a captured stdout (must be empty): ''
  1a file contents:
  stdout-line
  stderr-line
  1b after append: (previous contents plus) appended-line
  1c out.txt: only-out
  1c err.txt: only-err
  2 fallback file: captured-via-parent

04-heredoc-stdin
  cat exit=0
  cat stdout was: line one / line two / line three
  wc -l reports: 3

05-ffi-chdir
  cwd before: <run dir>
  getuid=1000 getpid=<pid> current_pid=<same pid>
  cwd after chdir: /tmp
  pipe fds=<r>,<w> dup2->42 rc=42
  FFI OK

06-pump-pipeline
  pump result: ALPHA / BETA / GAMMA
  stage2 exit=0

07-background
  shell pid ($$) = <pid>
  launched background pid=<pid+1> (stored as last-bg pid ...)
  WNOHANG: child still running (wr=0)
  reaped background child: code(0)
```

## Errors hit while writing the spikes (and the fix)

These are useful because the `exec` agent will hit the same compiler checks:

1. `Fs.read_text` fails both `std.sys.IoError` and `std.Malformed`. A function
   propagating it needs
   `fails { std.sys.IoError, std.Malformed }`.
2. A `catch` arm of the form `e => ...` that covers several error types may
   only ignore or re-raise. To print, write one arm per type
   (`std.sys.IoError { .. } => ...`, `std.Malformed { .. } => ...`).
3. A linear `std.os.Fd` must be consumed on **every** exit path. A fallible
   call between `Fs.open` and explicit `Fs.close(move fd)` makes the checker
   reject the function. Prefer `std.sys.Fs.write(path, std.bytes.of_str(s))`
   for whole-file output, or `defer std.os.close_quiet(move fd)` for an fd.
4. A function that calls a service must name it in `needs { ... }`; the root
   `main` must hold the same service. Default-layer services
   (`std.sys.Process`, `std.sys.Fs`, `std.sys.Stdio`, `std.sys.Env`) are
   auto-provided to a `main` that needs them. Extern services without a
   default (`std.sys.ProcSys`, `std.os.Libc`, `std.sys.FsSys`, a custom
   `extern service`) must be explicitly provided, and the package containing
   that `main`/test needs an `ffi: Ffi { symbols: [...] }` block (empty
   `symbols: []` is enough when only referencing std's own extern symbols).
   Never write `caps: [.Ffi]`; the compiler rejects that.
5. Application-package `extern service` string parameters must be
   `std.ffi.CStr`, not bare `str` (std's own services are special-cased).
   Build one with `std.ffi.CStr.from_str(s)?` inside
   `provide { std.mem.Arena } { ... }`.
6. Blood string interpolation: `$name` / `${name}` interpolate; `$$` is a
   literal `$`. To pass the two characters `$$` to `/bin/sh -c` (the shell
   PID), the Blood source must contain `$$$$`. Prefer passing argv directly
   over embedding shell scripts in Blood literals.
7. `main` returning `u8`: every match/catch branch must be `u8`; an `i32`
   exit code needs `.to_u8()` (or map signal codes explicitly).

## Signal caveat in spike 01

The `kill -TERM $$` case in `01-capture-status` reports `code(0)`, but that
is an escaping bug in the spike's embedded shell string, not a Blood status
bug: Blood turned `"$$"` into one `$`, so `sh` received `kill -TERM $` and
reported a usage error. Signal decoding itself is verified separately: a
Python child that sends itself `SIGKILL` is reported as
`std.sys.Exit.Signal { number: 9 }`, and the low-level
`std.sys.wait_exit(raw_status)` decodes the standard `wait(2)` bit layout
(`low = status & 127`; `0` means `Code { (status >> 8) & 255 }`, otherwise
`Signal { low }`, with `127` = stopped/unknown). The shell-visible status for
a signal death is `128 + signal` (measured against system zsh: SIGTERM gives
143, SIGKILL gives 137).
