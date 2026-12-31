#!/usr/bin/env python3
"""PTY and CLI tests for the compsys-style completion builtin layer.

Covers `compinit`/`compdef`/`compadd`/`compset`, shell completion function
execution through the line editor (`compdef _fn cmd` -> Tab -> `compadd`), the
`_files`/`_directories`/`_commands`/`_arguments` helper builtins, listing and
menu cycling with compsys candidates, and deterministic behaviour compared
against system `/usr/bin/zsh` where zsh exposes the same surface.

Usage:
  python3 app/tests/pty_compsys.py [out/zsh-blood]
"""

import os
import pty
import select
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROMPT_0 = b"% 0] "
ZSHRC_BASE = """compinit
compinit
mytool() { echo TOOLOK }
_mytool() {
  compadd -X tools alpha alpine beta
}
compdef _mytool mytool
fcmd() { echo FILESOK }
_files_cmd() { _files 'a file' }
compdef _files_cmd fcmd
dcmd() { echo DIROK }
_dir_cmd() { _directories 'a dir' }
compdef _dir_cmd dcmd
pcmd() { echo PREOK }
_pre_cmd() {
  if compset -P 'pre:'; then
    compadd -X ctx one two
  else
    compadd -X ctx badstrip
  fi
}
compdef _pre_cmd pcmd
acmd() { echo ARGOK }
_args_cmd() { _arguments '-x[enable x]' '-y[enable y]' ':file:_files' }
compdef _args_cmd acmd
ccmd() { echo CMDOK }
_cmds_cmd() { _commands 'a command' }
compdef _cmds_cmd ccmd
"""


class PtySession:
    def __init__(self, argv, cwd, env):
        self.master, self.slave = pty.openpty()
        self.buf = b""
        self.proc = subprocess.Popen(
            argv,
            stdin=self.slave,
            stdout=self.slave,
            stderr=self.slave,
            cwd=cwd,
            env=env,
            close_fds=True,
        )

    def read_until(self, needle, timeout=5.0):
        deadline = time.time() + timeout
        while needle not in self.buf:
            remaining = deadline - time.time()
            if remaining <= 0:
                raise AssertionError(
                    f"timeout waiting for {needle!r}; output={self.buf[-600:]!r}"
                )
            ready, _, _ = select.select([self.master], [], [], min(remaining, 0.1))
            if not ready:
                if self.proc.poll() is not None:
                    try:
                        chunk = os.read(self.master, 4096)
                    except OSError:
                        chunk = b""
                    if chunk:
                        self.buf += chunk
                        continue
                    if needle not in self.buf:
                        raise AssertionError(
                            f"child exited {self.proc.returncode}; waiting {needle!r}; "
                            f"output={self.buf[-600:]!r}"
                        )
                continue
            try:
                chunk = os.read(self.master, 4096)
            except OSError:
                chunk = b""
            if chunk:
                self.buf += chunk

    def send(self, data):
        os.write(self.master, data)

    def clear(self):
        self.buf = b""

    def consume_until(self, needle):
        idx = self.buf.find(needle)
        if idx >= 0:
            self.buf = self.buf[idx + len(needle):]

    def wait_prompt(self):
        self.read_until(PROMPT_0)
        self.consume_until(PROMPT_0)
        self.clear()

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass


def repl_env(home):
    return {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": home,
        "ZDOTDIR": home,
        "USER": "alice",
        "HOST": "box",
        "PS1": "[%n@%m %~ %# %?] ",
        "TERM": "xterm",
    }


def press_enter(s, output):
    """Clear pending redraw noise, submit the line and wait for the prompt."""
    s.clear()
    s.send(b"\r")
    s.read_until(output)
    s.consume_until(output)
    s.read_until(PROMPT_0)
    s.consume_until(PROMPT_0)
    s.clear()


def make_home(tmp):
    home = os.path.join(tmp, "home")
    work = os.path.join(tmp, "work")
    os.mkdir(home)
    os.mkdir(work)
    with open(os.path.join(home, ".zshrc"), "w", encoding="utf-8") as f:
        f.write(ZSHRC_BASE)
    with open(os.path.join(work, "data1.txt"), "w", encoding="utf-8") as f:
        f.write("ONE\n")
    with open(os.path.join(work, "data2.txt"), "w", encoding="utf-8") as f:
        f.write("TWO\n")
    os.mkdir(os.path.join(work, "sub"))
    return home, work


def case_compdef_compadd(binary):
    with tempfile.TemporaryDirectory(prefix="zshblood-compsys-add-") as tmp:
        home, work = make_home(tmp)
        s = PtySession([binary], work, repl_env(home))
        try:
            s.wait_prompt()

            # Ambiguous compadd candidates: LCP extends, next Tab lists the
            # group, next Tab selects the first menu candidate.
            s.send(b"mytool al\t")
            s.read_until(b"mytool alp")
            s.clear()
            s.send(b"\t")
            s.read_until(b"tools:")
            s.read_until(b"alpha  alpine")
            s.clear()
            s.send(b"\t")
            s.read_until(b"mytool alpha")
            press_enter(s, b"TOOLOK")

            # Unique compadd candidate inserts directly.
            s.send(b"mytool be\t")
            s.read_until(b"mytool beta")
            press_enter(s, b"TOOLOK")
            print("PASS compdef + shell function + compadd (list/menu/unique)")
        finally:
            s.close()


def case_files_directories(binary):
    with tempfile.TemporaryDirectory(prefix="zshblood-compsys-files-") as tmp:
        home, work = make_home(tmp)
        s = PtySession([binary], work, repl_env(home))
        try:
            s.wait_prompt()
            s.send(b"fcmd da\t")
            s.read_until(b"fcmd data")
            s.clear()
            s.send(b"\t")
            s.read_until(b"files:")
            s.read_until(b"data1.txt  data2.txt")
            s.clear()
            s.send(b"\t")
            s.read_until(b"fcmd data1.txt")
            press_enter(s, b"FILESOK")

            s.send(b"dcmd su\t")
            s.read_until(b"dcmd sub/")
            press_enter(s, b"DIROK")
            print("PASS _files and _directories fallback builtins")
        finally:
            s.close()


def case_compset(binary):
    with tempfile.TemporaryDirectory(prefix="zshblood-compsys-set-") as tmp:
        home, work = make_home(tmp)
        s = PtySession([binary], work, repl_env(home))
        try:
            s.wait_prompt()
            # compset -P 'pre:' strips the IPREFIX; compadd adds one/two which
            # the driver matches against the full typed word "pre:" and inserts
            # with the stripped prefix restored.
            s.send(b"pcmd pre:\t")
            s.read_until(b"ctx:")
            s.read_until(b"pre:one  pre:two")
            s.clear()
            s.send(b"\t")
            s.read_until(b"pcmd pre:one")
            press_enter(s, b"PREOK")
            print("PASS compset -P prefix stripping with compadd insertion")
        finally:
            s.close()


def case_commands(binary):
    with tempfile.TemporaryDirectory(prefix="zshblood-compsys-cmds-") as tmp:
        home, work = make_home(tmp)
        bindir = os.path.join(tmp, "bin")
        os.mkdir(bindir)
        tool = os.path.join(bindir, "ztool")
        with open(tool, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\necho CMDTOOL\n")
        os.chmod(tool, 0o755)
        env = repl_env(home)
        env["PATH"] = bindir + ":" + env["PATH"]
        s = PtySession([binary], work, env)
        try:
            s.wait_prompt()
            s.send(b"ccmd zt\t")
            s.read_until(b"ccmd ztool ")
            press_enter(s, b"CMDOK")
            print("PASS _commands fallback builtin from PATH")
        finally:
            s.close()


def case_arguments(binary):
    with tempfile.TemporaryDirectory(prefix="zshblood-compsys-args-") as tmp:
        home, work = make_home(tmp)
        s = PtySession([binary], work, repl_env(home))
        try:
            s.wait_prompt()
            s.send(b"acmd -\t")
            s.read_until(b"options:")
            s.read_until(b"-x  -y")
            s.clear()
            s.send(b"\t")
            s.read_until(b"acmd -x")
            press_enter(s, b"ARGOK")
            print("PASS _arguments option specs through builtin helper")
        finally:
            s.close()


def run_cli(binary, args):
    return subprocess.run(
        [binary] + args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=15,
    )


def last_message(stderr):
    lines = [ln for ln in stderr.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def case_cli_and_zsh_compare(binary):
    # compadd outside a completion function: zsh reports status 1 with
    # "can only be called from completion function".
    ours = run_cli(binary, ["-f", "-c", "compadd foo; echo status=$?"])
    assert ours.stdout.strip() == "status=1", ours
    assert "can only be called from completion function" in ours.stderr, ours.stderr

    zsh = shutil.which("/usr/bin/zsh") or shutil.which("zsh")
    if zsh:
        ref = subprocess.run(
            [zsh, "-f", "-c", "compadd foo; echo status=$?"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=15,
        )
        assert ref.stdout.strip() == ours.stdout.strip(), (ref.stdout, ours.stdout)
        tail = "can only be called from completion function"
        assert tail in last_message(ref.stderr) and tail in last_message(ours.stderr), (
            ref.stderr,
            ours.stderr,
        )

        # compinit is idempotent: two calls both return 0. Real zsh loads
        # compinit via autoload; zsh-blood provides it as a builtin.
        ref2 = subprocess.run(
            [zsh, "-f", "-c", "autoload -Uz compinit; compinit; a=$?; compinit; echo status=$a $?"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=30,
        )
        ours2 = run_cli(binary, ["-f", "-c", "compinit; a=$?; compinit; echo status=$a $?"])
        assert ref2.stdout.strip() == "status=0 0", (ref2.stdout, ref2.stderr)
        assert ours2.stdout.strip() == ref2.stdout.strip(), (ours2.stdout, ours2.stderr)

    # compdef lifecycle (zsh-blood builtin): define, list, delete.
    r = run_cli(binary, ["-f", "-c", "compdef _t mytool; compdef; compdef -d mytool; compdef; echo end=$?"])
    assert r.stdout == "mytool _t\nend=0\n", repr(r.stdout)
    # compinit -d clears definitions and stays initialized.
    r2 = run_cli(binary, ["-f", "-c", "compdef _t mytool; compinit -d; compdef; compdef -d mytool; echo st=$?"])
    assert r2.stdout == "st=1\n", repr(r2.stdout)
    assert "no completion definition for: mytool" in r2.stderr, r2.stderr
    # compset state setters and strip failure status.
    r3 = run_cli(
        binary,
        [
            "-f",
            "-c",
            "compset -P x; echo strip=$?; compset -g grp; compset -d desc; echo set=$?",
        ],
    )
    assert r3.stdout == "strip=1\nset=0\n", repr(r3.stdout)
    print("PASS CLI diagnostics, compinit idempotence and zsh comparison")


def main():
    binary = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "out" / "zsh-blood")
    binary = os.path.abspath(binary)
    if not os.access(binary, os.X_OK):
        print(f"binary not executable: {binary}", file=sys.stderr)
        return 2
    case_compdef_compadd(binary)
    case_files_directories(binary)
    case_compset(binary)
    case_commands(binary)
    case_arguments(binary)
    case_cli_and_zsh_compare(binary)
    print("PTY COMPSYS OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
