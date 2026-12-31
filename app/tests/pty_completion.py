#!/usr/bin/env python3
"""PTY integration tests for completion-package Tab completion in zsh-blood.

Usage:
  python3 app/tests/pty_completion.py [out/zsh-blood]
"""

import os
import pty
import select
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROMPT_0 = b"% 0] "
PROMPT_130 = b"% 130] "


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
                    f"timeout waiting for {needle!r}; output={self.buf[-500:]!r}"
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
                            f"output={self.buf[-500:]!r}"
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

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass


def repl_env(home, path_prefix=None):
    path = os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin")
    if path_prefix:
        path = f"{path_prefix}:{path}"
    return {
        "PATH": path,
        "HOME": home,
        "ZDOTDIR": home,
        "USER": "alice",
        "HOST": "box",
        "PS1": "[%n@%m %~ %# %?] ",
        "TERM": "xterm",
    }


def wait_start(s):
    s.read_until(PROMPT_0)
    s.consume_until(PROMPT_0)


def case_spaced_filename(binary):
    with tempfile.TemporaryDirectory(prefix="zshblood-comp-space-") as tmp:
        home = os.path.join(tmp, "home")
        work = os.path.join(tmp, "work")
        os.mkdir(home)
        os.mkdir(work)
        with open(os.path.join(work, "hello world.txt"), "w", encoding="utf-8") as f:
            f.write("SPACED\n")
        with open(os.path.join(work, ".hidden"), "w", encoding="utf-8") as f:
            f.write("HIDDEN\n")
        s = PtySession([binary], work, repl_env(home))
        try:
            wait_start(s)
            s.clear()
            s.send(b"cat hel\t")
            s.read_until(b"cat hello\\ world.txt ")
            s.send(b"\r")
            s.read_until(b"SPACED")
            s.consume_until(b"SPACED")
            s.read_until(PROMPT_0)
            s.consume_until(PROMPT_0)

            s.clear()
            s.send(b"cat .h\t")
            s.read_until(b"cat .hidden ")
            s.send(b"\r")
            s.read_until(b"HIDDEN")
            s.consume_until(b"HIDDEN")
            s.read_until(PROMPT_0)
            print("PASS quoted filename with space + hidden dotfile")
        finally:
            s.close()


def case_tilde_path(binary):
    with tempfile.TemporaryDirectory(prefix="zshblood-comp-tilde-") as tmp:
        home = os.path.join(tmp, "home")
        work = os.path.join(tmp, "work")
        os.mkdir(home)
        os.mkdir(work)
        with open(os.path.join(home, "note.txt"), "w", encoding="utf-8") as f:
            f.write("TILDEFILE\n")
        s = PtySession([binary], work, repl_env(home))
        try:
            wait_start(s)
            s.clear()
            s.send(b"cat ~/no\t")
            s.read_until(b"cat ~/note.txt ")
            s.send(b"\r")
            s.read_until(b"TILDEFILE")
            s.consume_until(b"TILDEFILE")
            s.read_until(PROMPT_0)
            print("PASS tilde path completion via HOME")
        finally:
            s.close()


def case_commands(binary):
    with tempfile.TemporaryDirectory(prefix="zshblood-comp-cmd-") as tmp:
        home = os.path.join(tmp, "home")
        work = os.path.join(tmp, "work")
        bindir = os.path.join(tmp, "bin")
        os.mkdir(home)
        os.mkdir(work)
        os.mkdir(bindir)
        tool = os.path.join(bindir, "zshtool")
        with open(tool, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\necho CMDOK\n")
        os.chmod(tool, 0o755)
        s = PtySession([binary], work, repl_env(home, bindir))
        try:
            wait_start(s)
            s.clear()
            s.send(b"zsht\t")
            s.read_until(b"zshtool ")
            s.send(b"\r")
            s.read_until(b"CMDOK")
            s.consume_until(b"CMDOK")
            s.read_until(PROMPT_0)
            s.consume_until(PROMPT_0)

            # Tab on an empty command line lists PATH commands.
            s.clear()
            s.send(b"\t")
            s.read_until(b"commands:")
            s.read_until(b"zshtool")
            assert b"echo" in s.buf, s.buf[-500:]
            s.send(b"\x03")
            s.read_until(b"^C")
            s.consume_until(b"^C")
            s.read_until(PROMPT_130)
            print("PASS command-name completion and empty-line command listing")
        finally:
            s.close()


def case_menu_cycle(binary):
    with tempfile.TemporaryDirectory(prefix="zshblood-comp-menu-") as tmp:
        home = os.path.join(tmp, "home")
        work = os.path.join(tmp, "work")
        os.mkdir(home)
        os.mkdir(work)
        with open(os.path.join(work, "alpha.txt"), "w", encoding="utf-8") as f:
            f.write("ALPHA\n")
        with open(os.path.join(work, "alpine.txt"), "w", encoding="utf-8") as f:
            f.write("ALPINE\n")
        s = PtySession([binary], work, repl_env(home))
        try:
            wait_start(s)
            s.clear()
            s.send(b"cat alp\t")
            s.read_until(b"files:")
            s.read_until(b"alpha.txt  alpine.txt")
            # Listing must not corrupt the raw line: it is still "cat alp".
            s.read_until(b"cat alp")
            assert b"cat alpha.txt" not in s.buf

            s.clear()
            s.send(b"\t")
            s.read_until(b"cat alpha.txt")
            s.clear()
            s.send(b"\t")
            s.read_until(b"cat alpine.txt")
            s.clear()
            s.send(b"\t")
            s.read_until(b"cat alpha.txt")
            s.send(b"\r")
            s.read_until(b"ALPHA")
            s.consume_until(b"ALPHA")
            s.read_until(PROMPT_0)
            print("PASS ambiguous listing + repeated Tab menu cycling")
        finally:
            s.close()


def main():
    binary = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "out" / "zsh-blood")
    binary = os.path.abspath(binary)
    if not os.access(binary, os.X_OK):
        print(f"binary not executable: {binary}", file=sys.stderr)
        return 2
    case_spaced_filename(binary)
    case_tilde_path(binary)
    case_commands(binary)
    case_menu_cycle(binary)
    print("PTY COMPLETION OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
