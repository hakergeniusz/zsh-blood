#!/usr/bin/env python3
"""PTY integration smoke test for zsh-blood's lineedit-backed REPL.

Usage:
  python3 app/tests/pty_smoke.py [out/zsh-blood]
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
PROMPT_PREFIX = b"[alice@box "
PROMPT_0 = b"% 0] "
PROMPT_1 = b"% 1] "
PROMPT_130 = b"% 130] "


class PtySession:
    def __init__(self, argv, cwd, env):
        self.master, self.slave = pty.openpty()
        self.initial_termios = termios.tcgetattr(self.slave)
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
                        if chunk:
                            self.buf += chunk
                            continue
                    except OSError:
                        pass
                    if needle not in self.buf:
                        raise AssertionError(
                            f"child exited {self.proc.returncode}; waiting {needle!r}; "
                            f"output={self.buf[-500:]!r}"
                        )
                continue
            try:
                chunk = os.read(self.master, 4096)
            except OSError:
                continue
            if chunk:
                self.buf += chunk

    def send(self, data):
        os.write(self.master, data)

    def clear(self):
        self.buf = b""

    def consume_until(self, needle):
        """Drop buffered data through the first occurrence of *needle*."""
        idx = self.buf.find(needle)
        if idx >= 0:
            self.buf = self.buf[idx + len(needle):]

    def command(self, data, expect, prompt=PROMPT_0):
        """Send input, wait for command marker, then wait for the next prompt."""
        self.clear()
        self.send(data)
        self.read_until(expect)
        if prompt is not None:
            self.consume_until(expect)
            self.read_until(prompt)

    def termios_now(self):
        return termios.tcgetattr(self.slave)

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass


def mode_is_raw(attr):
    lflag = attr[3]
    oflag = attr[1]
    return (lflag & (termios.ICANON | termios.ECHO | termios.ISIG)) == 0 and (
        oflag & termios.OPOST
    ) == 0


def mode_is_cooked_like(original, now):
    lmask = termios.ICANON | termios.ECHO | termios.ISIG
    return (now[3] & lmask) == (original[3] & lmask) and (
        now[1] & termios.OPOST
    ) == (original[1] & termios.OPOST)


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


def pty_gate(binary):
    with tempfile.TemporaryDirectory(prefix="zshblood-repl-pty-") as tmp:
        home = os.path.join(tmp, "home")
        work = os.path.join(tmp, "work")
        os.mkdir(home)
        os.mkdir(work)
        with open(os.path.join(home, ".zshrc"), "w", encoding="utf-8") as f:
            f.write("RCVAR=42\n")
        with open(os.path.join(work, "hello.txt"), "w", encoding="utf-8") as f:
            f.write("CONTENT\n")
        os.mkdir(os.path.join(work, "subdir"))
        env = repl_env(home)

        s = PtySession([binary], work, env)
        try:
            s.read_until(PROMPT_0)
            assert mode_is_raw(s.termios_now()), "terminal did not enter raw mode"
            print("PASS raw mode + prompt")

            # .zshrc loaded by default.
            s.command(b"echo RCVAR=$RCVAR\r", b"RCVAR=42\r\n")
            print("PASS .zshrc sourced")

            # Backspace editing: echo hix<BS> executes echo hi.
            s.command(b"echo hix\x7f\r", b"hi\r\n")
            print("PASS backspace editing")

            # Up-arrow recalls the last history entry (echo hi).
            s.clear()
            s.send(b"\x1b[A")
            s.read_until(b"echo hi")
            s.send(b"\r")
            s.read_until(b"hi\r\n")
            s.consume_until(b"hi\r\n")
            s.read_until(PROMPT_0)
            print("PASS arrow-up history recall")

            # Tab completes a unique filename and adds a trailing space.
            s.clear()
            s.send(b"cat hel\t")
            s.read_until(b"cat hello.txt ")
            s.send(b"\r")
            s.read_until(b"CONTENT\r\n")
            s.consume_until(b"CONTENT\r\n")
            s.read_until(PROMPT_0)
            # Tab completes a unique directory with a trailing slash only.
            s.clear()
            s.send(b"echo su\t")
            s.read_until(b"echo subdir/")
            s.send(b"\x03")
            s.read_until(b"^C\r\n")
            s.consume_until(b"^C\r\n")
            s.read_until(PROMPT_130)
            print("PASS Tab filename/directory completion")

            # Ctrl-C cancels the current line and sets status 130.
            s.command(b"echo nope\x03", b"^C\r\n", prompt=PROMPT_130)
            s.command(b"echo st=$?\r", b"st=130\r\n")
            print("PASS Ctrl-C cancels line (status 130)")

            # Ctrl-C during continuation drops the accumulated buffer.
            s.clear()
            s.send(b"if true\r")
            s.read_until(b"> ")
            s.send(b"\x03")
            s.read_until(b"^C\r\n")
            s.consume_until(b"^C\r\n")
            s.read_until(PROMPT_130)
            s.command(b"echo after\r", b"after\r\n")
            print("PASS Ctrl-C resets continuation")

            # Ctrl-D on an empty line exits with the last command status.
            s.command(b"false\r", b"", prompt=PROMPT_1)
            s.clear()
            s.send(b"\x04")
            rc = s.proc.wait(timeout=5)
            assert rc == 1, f"expected Ctrl-D exit status 1, got {rc}"
            assert mode_is_cooked_like(
                s.initial_termios, s.termios_now()
            ), "termios not restored after exit"
            print("PASS Ctrl-D exits with last status and restores termios")
        finally:
            s.close()

        hist_path = os.path.join(home, ".zsh_history")
        assert os.path.exists(hist_path), "history file not written"
        hist = Path(hist_path).read_text(encoding="utf-8")
        assert ": 0:0;echo RCVAR=$RCVAR\n" in hist, hist
        assert ": 0:0;echo hi\n" in hist, hist
        assert ": 0:0;cat hello.txt \n" in hist, hist
        print("PASS history file persistence")

        # -f / --no-rcs skips .zshenv/.zshrc startup files.
        s2 = PtySession([binary, "-f"], work, env)
        try:
            s2.read_until(PROMPT_0)
            s2.command(b"echo X=$RCVAR\r", b"X=\r\n")
            s2.clear()
            s2.send(b"\x04")
            rc2 = s2.proc.wait(timeout=5)
            assert rc2 == 0, f"expected clean EOF exit 0, got {rc2}"
            print("PASS -f skips startup files")
        finally:
            s2.close()


def non_tty_gate(binary):
    with tempfile.TemporaryDirectory(prefix="zshblood-repl-pipe-") as tmp:
        home = os.path.join(tmp, "home")
        os.mkdir(home)
        env = {
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "HOME": home,
            "ZDOTDIR": home,
        }
        # -i forces the cooked REPL even when stdin is a pipe.
        r = subprocess.run(
            [binary, "-fi"],
            input=b"echo hi\nexit 3\n",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            timeout=10,
        )
        assert r.returncode == 3, (r.returncode, r.stderr)
        assert r.stdout == b"hi\n", r.stdout
        assert b"zsh-blood% " in r.stderr, r.stderr
        print("PASS piped -i REPL (exit 3, default prompt)")

        # Plain non-interactive stdin pipe stays a script (no prompts).
        r2 = subprocess.run(
            [binary],
            input=b"echo pipe\nexit 3\n",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            timeout=10,
        )
        assert r2.returncode == 3 and r2.stdout == b"pipe\n" and r2.stderr == b"", (
            r2.returncode,
            r2.stdout,
            r2.stderr,
        )
        print("PASS non-interactive stdin pipe unchanged")

        # -c and --version keep their original shapes.
        r3 = subprocess.run(
            [binary, "-c", "echo -n cmd"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            timeout=10,
        )
        assert r3.returncode == 0 and r3.stdout == b"cmd", (r3.returncode, r3.stdout)
        r4 = subprocess.run(
            [binary, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            timeout=10,
        )
        assert r4.returncode == 0 and r4.stdout == b"zsh-blood 0.1.0\n", r4.stdout
        print("PASS -c and --version unchanged")


def main():
    binary = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "out" / "zsh-blood")
    binary = os.path.abspath(binary)
    if not os.access(binary, os.X_OK):
        print(f"binary not executable: {binary}", file=sys.stderr)
        return 2
    pty_gate(binary)
    non_tty_gate(binary)
    print("PTY SMOKE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
