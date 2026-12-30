# Process execution, pipelines and redirection on Blood 0.0.26

Status: **research and verified spikes only**. This document does not change
`exec/src/` or any existing manifest. Every API call shown in the spike
sections was compiled and run with Blood `0.0.26`; build/run evidence is in
[`spikes/process/README.md`](../spikes/process/README.md). The architecture
section is a recommended design for the execution agent; its code sketches
are proposals, not compiled code.

Reference std sources read for this note (Blood checkout at
`/home/hakergeniusz/Projects/blood`, same `0.0.26` vintage):

- `std/sys.blood` - `Command`, `Stream`, `SpawnOptions`, `Exit`, `Output`,
  `Process` service.
- `std/sys/process.blood` - `ProcSys` extern service (`posix_spawnp`,
  `waitpid`, `waitid`, `pipe`, signals), batch runners.
- `std/sys/process/spawn.blood` - spawn/action/pipe internals, `run_bytes`.
- `std/sys/process/capture.blood` and `capture/*.blood` - `spawn_stdin`,
  `spawn_io`, `PipeChild`, `IoChild`, `wait_exit`.
- `std/sys/process/linux_chdir.blood` - the private `fork`/`chdir`/`execve`
  fallback and its FFI shapes.
- `std/sys/fs.blood`, `std/sys/fs/os.blood`, `std/sys/fs/stat.blood` -
  `Fs`, `OpenHow`, `O_*`, `cwd`, `FsSys`.
- `std/os.blood`, `std/os/fd.blood` - `Libc`, `Fd`, `close_quiet`.
- `docs/guide/ffi.md`, `docs/guide/packages.md` - FFI and manifest rules.

---

## 1. Build and manifest rules that actually matter

Toolchain and serialization (same as `AGENTS.md`):

```sh
export PATH="$HOME/.blood/toolchains/v0.0.26:$PATH"
export BLOOD_CACHE_DIR=/var/cache/zstd5/zsh-blood-cache
flock /tmp/opencode/zsh-blood-build.lock \
  nice -n 19 ionice -c 3 env BLOOD_JOBS=1 blood check
```

Measured package/service rules (verified with a throwaway two-member
workspace and the seven spikes):

1. A library package with `caps: []` (the current `exec/package.blood`) may
   declare functions with `needs { std.sys.Process, std.sys.Fs, ... }` and
   call those services. `caps` bounds what the package itself may `provide`
   and what its `main`s may need; it does **not** block caller-passed
   `needs`. The library does not need an `ffi` block to *name* std services.
2. Default-layer services (`std.sys.Process` -> `SystemProcess`,
   `std.sys.Fs` -> `SystemFs`, `std.sys.Stdio` -> `SystemStdio`,
   `std.sys.Env`) are auto-provided to a root `main` that lists them in
   `needs`. The current `app/src/main.blood` already does this.
3. Extern services with no default layer - `std.sys.ProcSys`,
   `std.os.Libc`, `std.sys.FsSys`, and any package-local
   `extern service` - must be explicitly provided:
   `provide { std.sys.ProcSys, std.os.Libc } { ... }`.
4. The package containing the `main`/test that performs that `provide` must
   declare an FFI block. An empty symbol list is enough when only std's own
   extern services are provided:

   ```blood
   Package {
       name: "app"
       entry: "app.main"
       caps: [.Env, .Fs, .Process, .Stdio]
       ffi: Ffi { symbols: [] }
       deps: [Dep { name: "core" }, Dep { name: "syntax" },
              Dep { name: "expand" }, Dep { name: "exec" }]
   }
   ```

   This one-line `ffi` addition to `app/package.blood` is an integrator
   change, not made by this research task. The compiler explicitly rejects
   `caps: [.Ffi]`; the FFI capability is the `ffi {}` block.
5. If the `exec` package itself declares a custom `extern service` (for
   example a `chdir` binding), then `exec/package.blood` needs its own
   `ffi: Ffi { symbols: ["chdir", ...] }` and the root dependency must grant
   FFI: `Dep { name: "exec", allow_ffi: true }` (plus a root `Grant` only for
   transitive/fetched deps; `exec` is a workspace member). Prefer putting a
   tiny custom FFI service behind one leaf module and keeping the rest of
   `exec` on public std APIs.
6. Application-package `extern service` parameters of type string must be
   `std.ffi.CStr`, not bare `str`. Build one with
   `std.ffi.CStr.from_str(s)?` inside `provide { std.mem.Arena } { ... }`.
   std's own services (`ProcSys`, `Libc`) are special-cased and accept
   `str`/`Vec<str>` directly.
7. Struct fields in std that carry no visibility modifier are readable and
   writable from application packages ("with neither `pub` nor `priv`, it is
   public for now", `docs/guide/language.md`). This was verified for
   `Command.{program,args,cwd,env,stdout,stderr}`, `Output.{status,stdout,
   stderr}`, `SpawnPid.value`, `SpawnStatus.value`, and `PipePair.{read,
   write}`. `priv` fields/functions are package-private to std and cannot be
   used (for example `started_child_in`, `spawn_child`, `raw_of`).

---

## 2. High-level command API (verified)

### 2.1 Building and running

```blood
let cmd = std.sys.command("/bin/sh")          // program; stdout/stderr = Capture
std.sys.arg(mut cmd, "-c")                    // free fn, mut cmd first
std.sys.arg(mut cmd, "echo hi")
std.sys.in_dir(mut cmd, "/some/dir")          // sets cmd.cwd (child only)
cmd.env = Option.Some(["PATH=/usr/bin:/bin"]) // None (default) inherits host env
std.sys.timeout(mut cmd, 30_000_000_000u64)   // optional kill budget, ns

let out: std.sys.Output = std.sys.Process.run_status(cmd)?
// out.status : std.sys.Exit
// out.stdout : str (lossy UTF-8)
// out.stderr : str
// out.timed_out : bool, out.elapsed_ms : u64
```

- `std.sys.Process.run_status(cmd) -> Output fails { std.sys.IoError }` is
  the workhorse. It does **not** fail on non-zero exit or signal death; that
  is data in `Output.status`. Only spawn/IO problems fail.
- `std.sys.Process.run(cmd)` additionally fails
  `std.sys.Nonzero { output }` when the status is not exit 0.
- `std.sys.run_bytes(cmd, limit) -> BytesOutput` returns raw
  `Vec<u8>` stdout/stderr plus `truncated`, `spawn`, and the same `status`.
  Use this if the shell must preserve non-UTF-8 bytes.
- `std.sys.Process` also has `pid() -> u32`,
  `kill(pid: u64, sig: i32) fails { std.os.Errno }`,
  `ignore_sigpipe()`, and `exit(code: u8)` (kills the current process; do
  not use for a builtin `exit` inside a subshell).

### 2.2 Exit status mapping

```blood
pub fn shell_wait_status(e: std.sys.Exit) -> i32 {
    match e {
        std.sys.Exit.Code { code } => code.to_i32(),
        std.sys.Exit.Signal { number } => 128 + number.to_i32(),
        std.sys.Exit.Unknown => 1,
    }
}
```

Measured against system zsh 5.9.3: `kill -TERM $$` gives shell status 143
(128+15), SIGKILL gives 137. `std.sys.wait_exit(raw: i32) -> Exit` is public
and decodes raw `waitpid` status (`low = bits & 127`; `low == 0` ->
`Code { (bits >> 8) & 255 }`; `low != 127` -> `Signal { low }`; 127 ->
`Unknown`).

Spawn error mapping (measured): a missing program fails with
`IoKind.NotFound`; map to zsh's `127`. `EACCES`/`ENOEXEC` map to `126`
("permission denied" / "exec format"). Other spawn errors map to `1`.
The spike printed `IoError.kind` via interpolation as
`No such file or directory`; match the `IoKind` enum rather than the message.

### 2.3 stdin is `/dev/null` for `run_status`

`run_status`/`run_bytes` always spawn with `SpawnStdin.Null`
(`posix_spawn ... open("/dev/null", O_RDONLY)` on fd 0; see
`spawn.blood` `started_child_in(..., SpawnStdin.Null, ...)`). `Command` has
no stdin field. To feed a child stdin you must use one of:

- `std.sys.spawn_stdin(cmd) -> PipeChild` (stdout/stderr still captured),
  then `child.write_all(bytes)?`, then `child.close()? -> Output`.
  Verified in `04-heredoc-stdin` and `06-pump-pipeline`.
- `std.sys.spawn_io(cmd, SpawnOptions.piped()) -> IoChild` for full-duplex
  streaming; methods include `write_all`, `write_some`, `close_stdin`,
  `read_stdout_some/within`, `read_stderr_some/within`,
  `wait_within`, `wait`, `close`, `close_exit`, `abort`, `detach`, `pid`.
- Low-level file actions (`actions_open(fd0, path, O_RDONLY, 0)`) for
  `< file`, or a pipe dup for pipeline input (section 4).

`PipeChild` is linear: every handle must be consumed by `close(move c)`,
`close_exit(move c)`, or `abort(move c)`. The verified write pattern is:

```blood
let child = std.sys.spawn_stdin(cmd)?;
let werr: Option<std.sys.IoError> = try { child.write_all(body)?; Option.None }
    catch { e => Option.Some(e) };
if werr is Option.Some(_) { child.abort(); /* return error */ }
let out = child.close()?;
```

`write_all` accepts a `str` directly (it coerces to `[u8]`).

### 2.4 Output redirection on `Command`

`Command.stdout` / `Command.stderr` are `std.sys.Stream`:

```blood
pub enum std.sys.Stream {
    Capture,                                  // default; parent drains a pipe
    Null,                                     // /dev/null
    File { path: str, append: bool = false }, // > file  or  >> file
    Inherit,                                  // share shell's fd 1/2
    MergeStdout,                              // stderr -> current stdout (2>&1)
}
```

Verified in `03-redirect-file`:

```blood
c.stdout = std.sys.Stream.File { path: "out.txt", append: false }; // >
c.stderr = std.sys.Stream.MergeStdout;                              // 2>&1
// append: File { path, append: true }
// separate files: stdout = File{...}, stderr = File{...}
```

Semantics worth knowing (read from `spawn.blood`, not guessed):

- A `Stream.File` is opened **in the parent process** before spawn with
  `open(path, O_WRONLY|O_CREAT|O_CLOEXEC|(O_APPEND if append), 0644)`,
  relocated above stdio, then duplicated onto the child fd with a spawn
  action. A non-append regular file is truncated only after setup succeeds.
- Because the parent opens the path, **relative `Stream.File` paths resolve
  against the Blood shell process's real `getcwd`, not `Command.cwd`**. The
  child `chdir` action is added after the file actions. Keep the process
  cwd in sync with the shell's `cd` (section 7), or absolutize every
  redirection target against `Env.cwd`.
- `MergeStdout` is only valid on `stderr`; setting it on `stdout` fails
  `IoKind.Invalid`.
- One `Command` carries exactly one stdout stream and one stderr stream.
  It cannot represent an ordered redirection list such as
  `> a > b`, `2>&1 > f`, or `> f 2>&1` with repeated/order-sensitive fds.
  Those need either parent-side routing (section 5.2) or ordered spawn
  actions (section 5.3).

### 2.5 Whole-file output without a child

For the shell-level fallback that writes captured bytes to a file:

```blood
std.sys.Fs.write(path, std.bytes.of_str(text))?;   // fails IoError
let txt = std.sys.Fs.read_text(path)?;              // fails IoError, Malformed
```

`Fs.write` replaces the file atomically and owns its descriptor internally,
avoiding the linear-fd exit-path check. For streaming writes use
`Fs.open(path, OpenHow.Truncate | Append | ...)? -> Fd`,
`Fs.write_all(fd, bytes)?`, and `Fs.close(move fd)?`; on error paths use
`defer std.os.close_quiet(move fd)`. `OpenHow` variants: `Read`,
`WriteOnly`, `ReadWrite`, `ReadWriteCreate`, `Truncate`
(`O_WRONLY|O_CREAT|O_TRUNC`), `Append`
(`O_WRONLY|O_CREAT|O_APPEND`), `CreateNew` (`O_EXCL`), and `*NoFollow`
variants.

---

## 3. Environment, cwd and pid

- Host environment enumeration:
  `std.sys.Env.vars() -> Vec<(str, str)> needs { std.sys.Env }` (UTF-8
  entries only), or `std.sys.Env.snapshot() -> EnvMap` for lossless bytes.
  The app should seed the shell with
  `core.Env.import_environment(env, std.sys.Env.vars())` so `PATH`, `HOME`,
  `TZ`, `LC_ALL` and the oracle's fixed environment are present.
- `core.Env.export_env(env) -> Vec<str>` produces `NAME=value` for exported
  scalar variables only (arrays are intentionally excluded, matching zsh).
  Pass this as `Command.env = Option.Some(env.export_env())` so shell
  `export FOO=...` reaches children. If the app does not seed the host
  environment, prefer `Command.env = None` for the first wedge so children
  still inherit `PATH`; but then shell exports do not propagate. Seeding +
  explicit `envp` is the correct design.
- Shell/process pid: `std.sys.Process.pid() -> u32` or
  `std.os.current_pid() -> u32` (both verified). Set `core.Env.pid` once at
  startup for `$$`.
- Current directory: `std.sys.cwd() -> str needs { std.sys.FsSys }`
  (verified in `05-ffi-chdir`; it grows a buffer and retries `ERANGE`).
  `core.Env.cwd` should be initialized from it. There is **no public
  `chdir` wrapper**; see section 4.3.

---

## 4. Low-level spawn, pipes, wait and missing calls

### 4.1 The public `std.sys.ProcSys` service

`std/sys/process.blood` declares `pub shareable extern service
std.sys.ProcSys`. The exec agent may call these directly (with the section 1
ffi/provide setup). Verified signatures (copied from source):

```blood
fn wait(pid: i32, mut status: SpawnStatus, options: i32) -> i32
    fails { std.os.Errno } = "waitpid";
fn waitid(idtype: i32, id: u32, mut info: WaitSigInfo, options: i32) -> i32
    fails { std.os.Errno } = "waitid";

fn actions_init(mut a: SpawnActions) -> i32 = "posix_spawn_file_actions_init";
fn actions_destroy(mut a: SpawnActions) -> i32;
fn actions_open(mut a: SpawnActions, fd: i32, path: str,
                flags: i32, mode: u16) -> i32
    = "posix_spawn_file_actions_addopen";
fn actions_dup(mut a: SpawnActions, from: i32, to: i32) -> i32
    = "posix_spawn_file_actions_adddup2";
// macOS only: actions_dir(mut a, path) -> i32 = "..._addchdir_np";

fn pipe(mut fds: PipePair) -> i32 fails { std.os.Errno } = "pipe";
fn pipe2(mut fds: PipePair, flags: i32) -> i32 fails { std.os.Errno } = "pipe2"; // linux

fn spawn_attrs(mut pid: SpawnPid, path: str,
               actions: Option<SpawnActions>, attrs: Option<SpawnAttrs>,
               argv: Vec<str>, envp: Vec<str>) -> i32
    fails { std.os.Errno } = "posix_spawnp";   // PATH search when no '/'

fn execve(path: str, argv: Vec<str>, envp: Vec<str>) -> i32
    fails { std.os.Errno } = "execve";
fn kill(pid: i32, sig: i32) -> i32 = "kill";
fn send_signal(pid: i32, sig: i32) -> i32 fails { std.os.Errno } = "kill";
fn signal(sig: i32, handler: u64) -> u64 = "signal";
fn sigmask(how: i32, mut set: SigSet, mut old: SigSet) -> i32 = "sigprocmask";
fn _exit(status: i32) = "_exit";
```

Supporting public items: `SpawnActions { words: [u64; 12] }`,
`SpawnAttrs { words: [u64; 48] }`, `SpawnPid { value: i32 }`,
`SpawnStatus { value: i32 }`, `PipePair { read: i32, write: i32 }`,
`SigSet { words: [u64; 16] }`, constants `WNOHANG = 1`, `WEXITED = 4`,
`WNOWAIT` (Linux 16777216 / Darwin 32), `P_PID = 1`, `SIGKILL = 9`,
`SIGPIPE = 13`, `SIG_IGN = 1`, `O_CLOEXEC` in `std.os`, and
`std.sys.close_raw(fd: i32)` (needs `std.os.Libc`).

`spawn_attrs` returns the POSIX result convention used by std: the binding
fails on a negative return, while `posix_spawnp` returns a positive errno.
The verified call pattern is:

```blood
let rc: i32 = try {
    std.sys.ProcSys.spawn_attrs(mut pid, prog, Option.Some(actions),
                                Option.None, argv, envp)?
} catch { std.os.Errno { code } => code };
if rc != 0 { fail std.os.Errno { code: rc } }
```

`argv[0]` must be the program name (std pushes `cmd.program` then
`cmd.args`). `envp` is a full `KEY=VALUE` vector; there is no "inherit"
option at this layer, so build it from `core.Env.export_env()` (seeded from
the host) or pass an explicit minimal vector in spikes.

### 4.2 Verified real pipeline skeleton

`02-pipe-two/src/main.blood` is the compilable reference for:

1. `ProcSys.pipe2(mut pair, std.os.O_CLOEXEC)` (Linux; raw ends close on
   exec while `dup2`'d stdio ends survive).
2. Per stage: `SpawnActions` zeroed, `actions_init`, optional
   `actions_open(fd0, "/dev/null", O_RDONLY, 0)`,
   `actions_dup(pair.read, 0)` / `actions_dup(pair.write, 1)`,
   `actions_open(fd1, file, O_WRONLY|O_CREAT|O_TRUNC, 0o644)`.
3. `spawn_attrs` for each stage.
4. Parent `close_raw(pair.read)` + `close_raw(pair.write)` so EOF and the
   writer count are correct.
5. `ProcSys.wait(pid, mut status, 0)` and `std.sys.wait_exit(status.value)`.

This is the foundation for faithful ordered redirection and real streaming
pipelines. It currently runs with the shell's own cwd (no per-child cwd
action); keep the process cwd correct via section 7.

### 4.3 What is missing and the verified FFI template

Availability matrix for the calls a shell wants:

| Call | Public Blood API in 0.0.26 |
| --- | --- |
| `posix_spawn`/`posix_spawnp` | Yes: `ProcSys.spawn_attrs` (high-level `Process.run_status` wraps it) |
| `pipe`/`pipe2` | Yes: `ProcSys.pipe` / Linux `ProcSys.pipe2` |
| `dup2` in child | Yes as spawn action: `ProcSys.actions_dup`; raw `dup2` no public wrapper |
| `open`/`close`/`read`/`write` | Yes: `std.os.open`, `Fd`, `Fd.read/write`, `std.os.close`, `close_raw` |
| `waitpid`/`waitid` | Yes: `ProcSys.wait` / `waitid` + `wait_exit` / `peek_child_exit` |
| `kill`/`signal`/`sigaction` | Yes: `Process.kill`, `ProcSys.kill/send_signal/signal`, platform `*_sigaction` |
| `execve` | Yes: `ProcSys.execve` (intended post-fork; not a normal shell entry) |
| `getcwd` | Yes: `std.sys.cwd()` (needs `FsSys`) |
| `chdir`/`fchdir` | **No public wrapper** (only private `LinuxForkSys.chdir` in std) |
| `fork` | **No public wrapper** (only private `LinuxForkSys.fork`, test `TrapChild.fork`) |
| `setsid`/`setpgid` | No public wrapper (private `LinuxForkSys`); spawn attrs expose `SPAWN_SETSID`/`SPAWN_SETPGROUP` constants and `attrs_*` |

The following package-local service was compiled and run in
`05-ffi-chdir`. It both binds the missing `chdir` and type-checks the rest of
the fork/exec family (declarations mirror std's proven
`LinuxForkSys`; only `chdir`, `pipe`, `dup2`, `close`, `getpid`, `getuid`
were actually called):

```blood
@derive(Copy)
@repr(transparent)
struct FPtr { priv addr: u64 }

extern service ZshFfi {
    fn chdir(path: std.ffi.CStr) -> i32 fails { std.os.Errno } = "chdir";
    fn getuid() -> u32 = "getuid";
    fn getpid() -> i32 = "getpid";
    fn fork() -> i32 = "fork";
    fn pipe(mut fds: std.sys.PipePair) -> i32 fails { std.os.Errno } = "pipe";
    fn dup2(oldfd: i32, newfd: i32) -> i32 = "dup2";
    fn close(fd: i32) -> i32 = "close";
    fn waitpid(pid: i32, mut status: std.sys.SpawnStatus, options: i32) -> i32 = "waitpid";
    fn kill(pid: i32, sig: i32) -> i32 = "kill";
    fn exit_now(code: i32) = "_exit";
    fn execve(path: FPtr, argv: FPtr, envp: FPtr) -> i32 = "execve";
}
```

Manifest for that package:

```blood
ffi: Ffi { symbols: ["chdir", "getuid", "getpid", "fork", "pipe",
                     "dup2", "waitpid", "_exit", "kill", "execve", "close"] }
```

Call `chdir` with an Arena-scoped `CStr`:

```blood
fn shell_chdir(path: str) needs { ZshFfi, std.mem.Arena }
    fails { std.os.Errno, std.Malformed } {
    let c = std.ffi.CStr.from_str(path)?;
    let _ = ZshFfi.chdir(c)?;
}
// provide { ZshFfi, std.mem.Arena } { shell_chdir(path)? }
```

**Fork safety warning.** The Blood runtime is multithreaded (task pool,
signal handling, arena/GC). Between a raw `fork()` and `execve()` the child
may only use async-signal-safe syscalls over memory built before the fork;
do not allocate Blood strings/Vec, touch `std` services, lock allocators, or
run Blood destructors in the child. std's own Linux cwd fallback
(`linux_chdir.blood`) builds NUL-terminated buffers and pointer tables
before `fork`, reports child errno back through a close-on-exec pipe, and
calls only raw syscalls in the child. For v0.1 **do not implement subshells
with fork**; use in-process state snapshots (section 6). Use
`posix_spawn`/`spawn_attrs` for all external commands.

---

## 5. Mapping zsh semantics to the engine

All zsh facts below were measured against `/usr/bin/zsh` 5.9.3 on this host
on 2026-12-30, not memory.

### 5.1 Exit status and control operators

- Simple command status: child exit code, or `128+signal`.
- `! pipeline` (`Command.Pipeline.negated`): zsh logically negates the
  pipeline status: status 0 becomes 1, non-zero becomes 0. Apply after the
  pipeline status is known.
- `&&` / `||` (`Command.AndOr`): short-circuit on zero / non-zero. The
  parser's `rest: Vec<(bool, Command)>` bool meaning should be confirmed
  with the syntax branch; execute left-to-right and update `Env.status`
  after each command.
- `;` / newline: unconditional sequencing. `&`: asynchronous (section 6.4).
- `$?` reads `Env.status`; the exec engine must set it after every command,
  including redirection/open failures (zsh sets status 1 for a redirection
  failure and does **not** execute the command; measured with
  `echo hi > /no/such/dir/f`: no `hi`, status 1).

### 5.2 Redirections

The AST already models these (`core/src/ast.blood`):

`Redirect { fd: i32, kind: RedirectKind, target: Word, heredoc: str }`,
with kinds `Read <`, `Write >`, `Append >>`, `Clobber >|`, `DupIn <&`,
`DupOut >&`, `Both &>`, `BothAppend &>>`, `HereDoc <<`,
`HereDocStrip <<-`, `HereString <<<`.

Default fds (the parser currently leaves the explicit `fd`; the exec agent
should treat a sentinel such as `fd < 0` as the kind default because the AST
uses plain `i32` with no `Option`):

- input-ish kinds (`Read`, `DupIn`, `HereDoc*`, `HereString`) default fd 0.
- output-ish kinds (`Write`, `Append`, `Clobber`, `DupOut`, `Both*`)
  default fd 1, except `Both*` which also redirects fd 2.

Ordering rules (POSIX/zsh, measured):

1. Redirections on one simple command are processed **left to right**,
   before the command runs. Each open/dup updates the child fd table.
2. `N>&M` / `N<&M` duplicates the current descriptor `M` onto `N`
   (`dup2`). `N>&-` closes `N`.
3. `2>&1` copies the *current* target of fd 1 onto fd 2 at that moment.
   Measured with a stderr-writing command:
   - `ls /no/such 2>&1 >f`: the error went to the shell's original stdout
     (captured outer stdout), and `f` was empty, because `2>&1` ran while
     fd1 still pointed at the terminal/pipe, then `>f` moved only fd1.
   - `ls /no/such >f 2>&1`: both streams landed in `f`.
4. `>` truncates an existing regular file; `>>` opens with `O_APPEND`;
   `>|`/`>!` clobber even when `noclobber` is set (v0.1 can treat
   `Clobber` like `Write` and note `CLOBBER`/`NOCLOBBER` is not in the
   current option list).
5. Here-doc: the body is already stored in `Redirect.heredoc` by the parser;
   no temp file is required. Feed it to the command's stdin via
   `spawn_stdin` (section 2.3). `<<-` strips leading TABs from body lines
   and the delimiter (measured). Here-string `<<<word` supplies
   `word + "\n"` as stdin (measured: `cat <<< hello` prints `hello`).
6. Input file `< f`: either read the file in the parent and feed it through
   the stdin pipe (simple, buffers), or add
   `actions_open(0, f, O_RDONLY, 0)` in the low-level backend.
7. `|&` is syntax sugar for `2>&1 |` (measured: in
   `f() { echo out; echo err >&2; }; f |& cat`, both lines reach `cat`):
   when building a pipeline stage for `PipeAmp`, insert the equivalent of a
   `dup2(1, 2)` action before the pipe stdout action. The lexer/parser
   already have `PipeAmp`/`TokenKind.PipeAmp`.

**zsh MULTIOS (important for A04).** Measured on this host with default
options:

- `echo multi >a >b` wrote `multi` to **both** `a` and `b`.
- `echo x >a | cat` printed `x` through the pipe **and** wrote `x` to `a`.

zsh's default `MULTIOS` behavior fans repeated redirections of the same
descriptor (and a file plus a pipe) out to all targets, like an implicit
`tee`. A/B measurement on this host: default `echo y >a >b` leaves both `a`
and `b` containing `y`; `setopt no_multios; echo x >a >b` leaves `a` empty
and `b` containing `x` (last target wins). (`setopt` with no arguments does
not necessarily list default-on options, so trust the behavior test.) This
is not POSIX and not what the single-`Stream` API models. The locked A04
corpus may contain such cases. Recommended v0.1 handling:

- Detect multiple output targets for one fd and either (a) implement a
  parent-side fan-out sink that writes the captured buffer to every target
  (correct for finite simple commands), or (b) mark the specific MULTIOS
  cases as a documented exclusion in `docs/parity.md` if they are not in the
  mandatory A04 subset. Do not silently implement last-one-wins; that
  diverges from measured zsh.

### 5.3 Two redirection backends

**Backend A - captured output plus parent routing (recommended for v0.1).**

For one external command:

1. Resolve argv and envp; build `Command`.
2. Decide stdin bytes:
   - heredoc/herestring: the concatenated heredoc body / expanded word +
     newline.
   - `< file`: `Fs.read(file)` bytes.
   - pipeline predecessor output (pump model): predecessor's captured
     stdout.
   - none: use `run_status` (child gets `/dev/null`).
   If stdin bytes exist, use `spawn_stdin` and write them; otherwise
   `run_status`.
3. Keep stdout/stderr as `Capture` unless the redirection list is exactly
   one output target per stream expressible by `Stream` (then set
   `File`/`MergeStdout` directly and skip parent routing).
4. After the child exits, replay the redirection list against a small
   abstract fd table to decide where the two captured buffers go:
   - initial destinations: fd1 = "shell stdout", fd2 = "shell stderr".
   - `> f` / `>> f`: fd1 = new file sink (truncate/append).
   - `2> f`: fd2 = new file sink.
   - `2>&1`: fd2 = current destination id of fd1 (alias).
   - `>&-`: closed (discard that buffer).
   - `&>` / `&>>`: both fd1 and fd2 = same file sink.
   At the end, write the captured stdout buffer to the final destination of
   fd1 and stderr buffer to the final destination of fd2. Distinct
   destinations preserve the common cases, including `2>&1 >f` (stderr to
   shell stdout, stdout to file).
5. Limitation: when fd1 and fd2 end aliased to the **same file**
   (`>f 2>&1`, `&>f`), writing the whole stdout buffer then the whole stderr
   buffer does not preserve chronological interleaving. For byte-exact
   interleaving use Backend B for that command. Most A04 file-content cases
   check each stream separately or only one stream; route same-file merges
   through Backend B when ordering is asserted.

For **builtins**, there is no child and no real fd redirection from
`Command`. The builtin implementations do not exist yet (only
`is_builtin` in `builtins.blood`); design them to write into a caller
provided sink, for example
`fn echo_builtin(args, env, mut out: Vec<u8>) -> i32`, so the exec engine
can apply the same destination router (file writes, captured buffer for
`$(...)`, or `Stdio.write_out` for the terminal). Do not have builtins call
`Stdio` directly if their output may be redirected or captured.

**Backend B - ordered spawn actions (faithful, for pipelines and tricky
redirs).**

Use `ProcSys` as in `02-pipe-two`: build the full ordered action list per
stage from the AST redirections (`actions_open` for files, `actions_dup` for
`N>&M` and pipe ends, `/dev/null` for closes), create one `pipe2` per `|`,
spawn all stages, close parent ends, wait all. Because the kernel performs
the actions in list order in the child, this exactly matches zsh
redirection ordering and merges streams at the fd level (correct
interleaving and `|&`). For the shell's own stdout, add no action on the
last stage's fd1 to inherit it; for command substitution, point the last
stage at a capture pipe or a temp file and drain/read it.

### 5.4 Pipelines

Measured zsh defaults on this host:

- `pipefail` is **off**; pipeline status is the **last** command's status.
  `false | true` gives `$? = 0`; `true | false` gives `1`.
- `$pipestatus` is an array of every stage status: measured
  `false | true` -> `pipestatus=(1 0)`, `true | false` -> `(0 1)`. Store
  all stage statuses in the exec state for the zsh `$pipestatus` parameter
  (the current `core.Env` has no pipestatus field; add one in the exec
  layer's extended state or request a `Vec<i32>` field on `Env`).
- zsh runs the **last** pipeline stage in the current shell context by
  default: measured `echo hello | read -r x; echo "x=[$x]"` prints
  `x=[hello]`. There is no bash-style `lastpipe` option in zsh (`[[ -o
  lastpipe ]]` reports no such option). Consequence: a last-stage builtin
  such as `read`, `while`, or `export` can mutate the real shell state.
  The capture-pump model handles this naturally for finite data: capture the
  predecessor, then execute the last stage as a builtin in the current
  `Env` with its stdin set to the captured bytes. For external last stages
  use either the pump or Backend B.
- `pipe_fail`/`pipefail` can be supported as an option later: when on, the
  pipeline status is the rightmost non-zero stage status (measured:
  `setopt pipe_fail; false | true` -> 1). It is not in the current
  `known_option_names()` list; adding it is an expand/core option change.

Recommended v0.1 pipeline implementation, in order of risk:

1. **Finite pump (verified `06-pump-pipeline`):** for a two-stage
   `a | b` where `a` is external and produces finite output, run `a`
   captured, then run `b` with `spawn_stdin` writing `a`'s stdout. For
   `a | b | c`, iterate: capture each external stage and feed the next.
   This is deadlock-free and simple, and it lets a final builtin run
   in-process. It buffers all intermediate data, so it is wrong for
   unbounded producers (`yes | head`) and memory-heavy for large streams.
2. **Native pipe (verified `02`):** use Backend B for unbounded/streaming
   pipelines, `|&`, and redirection-order cases. The kernel pipe provides
   backpressure; `SIGPIPE` terminates an over-producing writer when the
   reader exits, matching shells.
3. Do not attempt a user-space thread pump in v0.1; Blood tasks add
   complexity and the two backends above cover the locked corpus.

### 5.5 Subshells and groups

- `Command::Subshell(body)` (`( ... )`) needs isolation of cwd, variables,
  options, functions and positional parameters, plus its own redirection
  sink. v0.1 recommendation: execute `body` in-process against a snapshot of
  `Env` and a captured output sink, then discard the snapshot. The current
  `core.Env` is not `Clone`; the exec agent should either add a controlled
  clone/snapshot helper in `core` (coordinate with the core owner;
  `Map`/`Vec` fields are cloneable) or reconstruct an `Env` and copy the
  scalar/array/assoc maps. Do not call `Process.exit` for `exit` inside the
  subshell: model control flow with an outcome enum such as
  `ExecOutcome { status, exited: Option<u8>, returned: ... }` so `exit n`
  unwinds only the subshell and the parent continues with `n`.
- `Command::Group(body)` (`{ ...; }`) shares the parent `Env`; execute the
  same body without snapshot/restore.
- Redirections attached to a subshell/group apply to the whole compound:
  capture the compound's stdout/stderr through the same sink router
  (section 5.2) instead of per-command fds.
- A true forked subshell is possible with the section 4.3 FFI but is
  explicitly deferred: the child would have to continue running Blood
  bytecode after `fork`, which is unsafe with the runtime's threads and
  allocator. In-process snapshots are the bounded v0.1 choice; note the
  limitation (background jobs and `$$` inside `( )` share the shell pid,
  whereas zsh gives a subshell its own pid) in `docs/parity.md` if a corpus
  case observes `$$` in a subshell.

### 5.6 Background `&`

Minimal verified mechanics in `07-background`:

1. Spawn with `spawn_attrs` and file actions for the command's redirections
   (or `/dev/null` for detached stdio); do not call `wait`.
2. Store `pid.value` in `Env.last_bg_pid` (`$!`) and a small job record
   `{ pid, command, status: Option<Exit> }`.
3. An async list `cmd &` sets the list status to 0 immediately (zsh `$?`
   after launching a background job is 0).
4. Reap with `ProcSys.wait(pid, mut st, WNOHANG)` at safe points (after each
   foreground command in a script, or before reporting): `0` means still
   running; the pid means reaped, then decode with `wait_exit`. Reap
   blocking only when the shell needs the job (for example `wait` builtin,
   deferred).
5. For v0.1 non-interactive oracle scripts, background cases are likely
   minimal; if job-control output (`[1] pid`, `Done`, SIGCHLD) is in the
   locked slice, implement the job table and status printing; otherwise
   record background as a documented partial. Do not enable terminal job
   control (`tcsetpgrp`, process groups) in the non-interactive wedge.

### 5.7 SIGPIPE

Blood's startup default for `SIGPIPE` is `SIG_DFL` (per
`std/sys/host.blood` docs), and the high-level `spawn_io` path resets
`SIGPIPE` to default in children (`reset_sigpipe: true` in
`SpawnOptions.piped()`). For the shell process itself, call
`std.sys.Process.ignore_sigpipe()` once during app startup so a write to a
closed output stream returns `EPIPE` instead of killing the shell; map a
broken-pipe command result to 141 if it surfaces as a signal. With the
capture-pump model there are no long-lived parent-to-child pipes between
pipeline stages, so this mainly concerns the shell's final stdout and the
native backend.

---

## 6. Suggested exec module shape (proposal)

The current `exec/src/exec.blood` is an 8-line stub:

```blood
pub fn run_script(env: core.Env, script: core.Script) -> i32
    needs { std.sys.Env, std.sys.Fs, std.sys.Process, std.sys.Stdio }
```

and `builtins.blood` only contains `is_builtin`. The app calls it once at
`app/src/main.blood:259` as `exec.run_script(env, script)`. Two interface
issues to raise with the integrator:

1. `env` is passed by value and the function returns only `i32`, so
   mutations the engine makes to `Env` (status, cwd, `$!`, assignments) do
   not flow back to `app`. That is acceptable for one-shot `-c` because the
   final status is the return value, but a reusable engine should take
   `mut env: core.Env` and/or return a result struct. Keep the single app
   call site and `docs/architecture.md` in sync if the signature changes.
2. The app currently creates a fresh `Env` without importing host
   environment, pid or cwd (`main.blood` `execute_source`). Add the
   section 3 seeding there (app owner) so child `envp` and `$$`/`pwd` are
   correct.

A low-risk internal decomposition for the exec agent:

```text
exec/src/
  exec.blood        run_script: iterate Script.commands, sequence List/AndOr,
                    maintain ExecCtx { env, jobs, pipestatus, ... }
  command.blood     resolve argv (expanded words), envp, cwd; classify
                    builtin vs external; map IoError/Exit -> i32
  redir.blood       RedirPlan: replay Redirect list -> fd table / sinks;
                    build Stream or SpawnActions; heredoc/stdin bytes
  process.blood     run_captured (run_status/spawn_stdin), run_pump,
                    run_native_pipeline (ProcSys), run_background,
                    wait/reap helpers, shell_status
  builtins.blood    is_builtin + implementations writing to a sink Vec<u8>
  control.blood     ExecOutcome (next/return/exit) for break/continue/return/exit
```

Minimal `RedirPlan` output for Backend A:

```blood
enum Sink { InheritOut, InheritErr, File { path: str, append: bool }, Discard, Buffer }
struct RedirPlan {
    stdin_bytes: Option<Vec<u8>>,   // heredoc/herestring/file/pump input
    stdin_file: Option<str>,        // or low-level open path
    out_sink: Sink,
    err_sink: Sink,
    merge_err_to_out: bool,         // 2>&1 ordering captured in the table
    native_required: bool,          // same-file merge / >a >b / order-sensitive
}
```

The engine loop for one `Command.Simple`:

1. Expand assigns and words (expand package) into argv; apply prefix
   assignments to a temporary child environment (zsh: assignments before a
   special builtin persist; before an external command they apply only to
   that command's environment - coordinate with expand/core semantics).
2. If `is_builtin(name)`: run the builtin with a buffer sink, then route
   the buffer through `RedirPlan`; update `Env.status`.
3. Else external: choose Backend A or B from the plan; spawn; collect
   status; route output; set `Env.status = shell_wait_status(status)`.
4. On spawn `IoError`, print the zsh-style
   `zsh-blood: command not found: name` / permission message to stderr and
   set 127/126; do not panic.

For `Command.Pipeline`, use section 5.4; for `AndOr`/`List`, short-circuit
and sequence; for `If`/`While`/`For`/`Case`, recursively execute bodies
through the same `run_command` entry; for `Function`, store the AST in
`Env.functions` (already supported) and bind positional parameters on call;
for `Subshell`/`Group`, section 5.5.

---

## 7. cwd strategy (pick one)

Option 1 (recommended for v0.1, least path plumbing):

- At startup set `Env.cwd = std.sys.cwd()?` (or physical `pwd`).
- Implement `cd`/`pushd`/`popd` by calling the verified `ZshFfi.chdir`
  binding to actually move the process cwd, then update `Env.cwd`/`PWD`.
- External children inherit the correct cwd; relative `Stream.File` and
  `actions_open` paths resolve correctly; `Command.in_dir` is unnecessary.
- Cost: one custom FFI service + the manifest allowances in section 1.5.
  Process-wide cwd is correct for a shell and the engine runs commands
  sequentially; do not combine `chdir` with concurrent Blood worker tasks.

Option 2 (no custom FFI, public APIs only):

- Never call `chdir`; keep the Blood process cwd at its launch directory.
- Set `Command.cwd = Env.cwd` for every external command (child-only
  chdir via `posix_spawn` actions; on this glibc host std uses the
  `addchdir_np`/fork fallback internally).
- Resolve every redirection target and every `Fs` path against `Env.cwd`
  into an absolute path before opening, because parent-opened
  `Stream.File` paths and `Fs` calls otherwise hit the launch cwd.
- `pwd` prints `Env.cwd`; `cd` only updates `Env.cwd` after validating the
  target with `Fs.stat`/`Fs.resolve`.
- This keeps the exec package free of custom FFI but adds path
  absolutization everywhere and can diverge on symlink/logical `PWD`
  semantics.

Either way, do not rely on `Command.cwd` alone to relocate redirection
files; section 2.4 explains why.

---

## 8. What is verified vs proposed

Verified by compiling and running spikes on Blood 0.0.26 (2026-12-30):

- High-level capture, env, args, exit/signal status and spawn errors.
- `spawn_stdin` string stdin and captured output.
- Native file/append/merge redirection and the `Fs.write` fallback.
- Real two-process pipe with `ProcSys` actions, pipe2, wait and decode.
- Capture-to-stdin pump pipeline.
- Background spawn + `WNOHANG`/blocking reap and pid accessors.
- Custom `extern service`/`CStr`/`Arena` FFI for `chdir`; fork-family
  declarations type-check.
- Library `needs` + root `provide` + `ffi {}` manifest split in a temp
  workspace; root `blood check` on this repository remains green with the
  spike tree present (spikes are not workspace members).

Proposed but not yet implemented or compiled in the real `exec` package:

- The `RedirPlan` router and `exec/` module decomposition.
- In-process subshell snapshots and the `ExecOutcome` control-flow type.
- The job table and `$pipestatus` storage.
- MULTIOS fan-out and exact same-file stream interleaving.
- End-to-end zsh-blood script execution (the current `exec` is still the
  stub returning `2`; these spikes verify the OS substrate, not shell
  parity).

When the exec agent lands code, re-run the relevant spikes as smoke tests
and then use the project oracle (`tools/oracle.py`) and the A04/A06 corpus
as the real correctness gate; a compiling process wrapper is not evidence
of zsh parity.
