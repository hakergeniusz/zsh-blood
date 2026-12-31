#!/usr/bin/env python3
"""PTY + differential tests for interactive `read` and `fc`/history editing.

Usage:
  python3 app/tests/pty_read_fc.py [out/zsh-blood]

The PTY half drives the candidate REPL and checks observable results (variable
values, echo, statuses) instead of raw escape bytes, because zsh-blood's line
editor redraws differently from zsh's. The differential half runs deterministic
non-interactive scripts through both /usr/bin/zsh and the candidate and compares
stdout, stderr and exit status exactly.
"""

import os
import pty
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROMPT = b"P> "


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

    def read_until(self, needle, timeout=8.0):
        deadline = time.time() + timeout
        while needle not in self.buf:
            remaining = deadline - time.time()
            if remaining <= 0:
                raise AssertionError(
                    f"timeout waiting for {needle!r}; output={self.buf[-800:]!r}"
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
                            f"output={self.buf[-800:]!r}"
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
        idx = self.buf.find(needle)
        if idx >= 0:
            self.buf = self.buf[idx + len(needle):]

    def command(self, data, expect, prompt=PROMPT):
        self.clear()
        self.send(data)
        self.read_until(expect)
        if prompt is not None:
            self.consume_until(expect)
            self.read_until(prompt)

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
        "PS1": "P> ",
        "TERM": "xterm",
        "LC_ALL": "C",
        "LANG": "C",
    }


def run_shell(shell, script, cwd, env, stdin=b""):
    return subprocess.run(
        [shell, "-f", script],
        cwd=cwd,
        env=env,
        input=stdin,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=20,
    )


def write_editor(path):
    with open(path, "w", encoding="utf-8") as f:
        f.write("#!/bin/sh\nprintf 'echo EDITED\\n' > \"$1\"\n")
    os.chmod(path, 0o755)


def run_silent(s, cmd):
    """Run a command with no expected stdout and wait for the next prompt."""
    s.clear()
    s.send(cmd)
    s.read_until(b"\x1b[?2004l")
    s.consume_until(b"\x1b[?2004l")
    s.read_until(PROMPT)


def start_read(s, cmd, prompt):
    """Submit a `read` command and wait for its own prompt.

    The command line echo contains the prompt text (it is the argument), so
    wait for the REPL's bracketed-paste-off marker first to know the line was
    submitted, then for the prompt that `read` writes.
    """
    s.clear()
    s.send(cmd)
    s.read_until(b"\x1b[?2004l")
    s.consume_until(b"\x1b[?2004l")
    s.read_until(prompt)
    s.consume_until(prompt)


def read_gate(binary, work, home, env):
    s = PtySession([binary, "-f"], work, env)
    try:
        s.read_until(PROMPT)
        # Plain interactive read: prompt, line editing, IFS splitting.
        start_read(s, b"read 'x?PROMPT: '\r", b"PROMPT: ")
        s.send(b"hello world\r")
        s.read_until(PROMPT)
        s.command(b'echo "X=<$x>"\r', b"X=<hello world>\r\n")

        # Backspace is handled by the line editor before splitting.
        start_read(s, b"read 'b?B: '\r", b"B: ")
        s.send(b"hix\x7f\r")
        s.read_until(PROMPT)
        s.command(b'echo "B=<$b>"\r', b"B=<hi>\r\n")

        # -A splits on the current IFS, preserving read semantics.
        start_read(s, b"IFS=: read -A 'parts?P: '\r", b"P: ")
        s.send(b"a:b:c\r")
        s.read_until(PROMPT)
        s.command(b'print -l $parts\r', b"a\r\nb\r\nc\r\n")

        # -r keeps backslashes.
        start_read(s, b"read -r 'r?R: '\r", b"R: ")
        s.send(b"a\\ b\r")
        s.read_until(PROMPT)
        s.command(b'print -r -- "R=<$r>"\r', b"R=<a\\ b>\r\n")

        # -e keeps zsh's echo semantics: the line is printed and no variable
        # is assigned.
        start_read(s, b"read -e 'e?E: '\r", b"E: ")
        s.send(b"echoed\r")
        s.read_until(b"echoed\r\n")
        s.consume_until(b"echoed\r\n")
        s.read_until(PROMPT)
        s.command(b'echo "E=<$e>"\r', b"E=<>\r\n")

        # -s must not echo the typed secret.
        start_read(s, b"read -s 's?S: '\r", b"S: ")
        s.send(b"secret\r")
        s.read_until(PROMPT)
        assert b"secret" not in s.buf, s.buf
        s.command(b'echo "S=<$s>"\r', b"S=<secret>\r\n")

        # -q reads one key immediately, without Enter.
        start_read(s, b"read -q 'q?Q: '\r", b"Q: ")
        s.send(b"y")
        s.read_until(PROMPT)
        s.command(b'echo "Q=$q st=$?"\r', b"Q=y st=0\r\n")

        # -k reads a fixed number of characters without splitting.
        start_read(s, b"read -k2 'k?K: '\r", b"K: ")
        s.send(b"ab")
        s.read_until(PROMPT)
        s.command(b'echo "K=<$k>"\r', b"K=<ab>\r\n")

        # Ctrl-C aborts the read with status 130 and leaves the REPL alive.
        start_read(s, b"read 'c?C: '\r", b"C: ")
        s.send(b"abc\x03")
        s.read_until(PROMPT)
        s.command(b'echo "st=$?"\r', b"st=130\r\n")

        # Ctrl-D at an empty read prompt is EOF: status 1, empty value.
        start_read(s, b"read 'd?D: '\r", b"D: ")
        s.send(b"\x04")
        s.read_until(PROMPT)
        s.command(b'echo "st=$? D=<$d>"\r', b"st=1 D=<>\r\n")

        # print -z pushes an editor-buffer entry; read -z pops it.
        run_silent(s, b"print -z 'echo fromz'\r")
        run_silent(s, b"read -z z\r")
        s.command(b'echo "Z=<$z>"\r', b"Z=<echo fromz>\r\n")

        # fc -l lists the interactive history with event numbers. Seed two
        # known events with print -s so earlier `read` commands do not shift
        # the selected event.
        run_silent(s, b"print -s 'echo one'\r")
        run_silent(s, b"print -s 'echo two'\r")
        s.clear()
        s.send(b"fc -l -2\r")
        s.read_until(b"print -s 'echo two'")
        s.read_until(b"echo two\r\n")
        s.consume_until(b"echo two\r\n")
        s.read_until(PROMPT)

        # fc -s re-executes an event by prefix, echoes it to stderr, and
        # records the executed command.
        s.clear()
        s.send(b"fc -s 'echo one'\r")
        s.read_until(b"echo one")
        s.read_until(b"one\r\n")
        s.consume_until(b"one\r\n")
        s.read_until(PROMPT)

        # fc -e runs the editor on a temp file and executes the result.
        s.clear()
        s.send(b"fc -e /tmp/zshblood-fc-editor.sh 'echo one'\r")
        s.read_until(b"EDITED\r\n")
        s.consume_until(b"EDITED\r\n")
        s.read_until(PROMPT)

        s.clear()
        s.send(b"exit\r")
        rc = s.proc.wait(timeout=8)
        assert rc == 0, f"expected clean exit, got {rc}"
    finally:
        s.close()


def history_file_gate(binary, work, home, env):
    hist = os.path.join(home, ".zsh_history")
    with open(hist, "w", encoding="utf-8") as f:
        f.write(": 0:0;echo historic\n")
    s = PtySession([binary, "-f"], work, env)
    try:
        s.read_until(PROMPT)
        s.clear()
        s.send(b"fc -l 1 1\r")
        s.read_until(b"echo historic")
        s.consume_until(b"echo historic")
        s.read_until(PROMPT)
        s.clear()
        s.send(b"exit\r")
        s.proc.wait(timeout=8)
    finally:
        s.close()


def differential_gate(binary, work, home, env):
    reference = "/usr/bin/zsh"
    if not os.path.exists(reference):
        print("SKIP differential fc (no /usr/bin/zsh)")
        return
    scripts = {
        "list": """
print -s "echo one"
print -s "echo two"
print -s "echo three"
fc -l
fc -l 2 3
fc -ln 1 2
fc -lr 1 2
""",
        "subst": """
print -s "echo one one"
print -s "echo two"
print -s "echo three"
fc -s one=1 1
""",
        "no-subst": """
print -s "echo two"
print -s "echo three"
print -s "echo four"
fc -s one=1 1
echo "status=$?"
""",
        "editor": """
print -s "echo one"
print -s "echo two"
print -s "echo three"
fc -e /tmp/zshblood-fc-editor.sh 1
echo "status=$?"
""",
        "editor-fail": """
print -s "echo one"
print -s "echo two"
print -s "echo three"
fc -e false 1
echo "status=$?"
""",
        "editor-default": """
print -s "echo one"
print -s "echo two"
print -s "echo three"
FCEDIT=/tmp/zshblood-fc-editor.sh fc 1
echo "status=$?"
""",
    }
    for name, body in scripts.items():
        script = os.path.join(work, f"fc-{name}.zsh")
        with open(script, "w", encoding="utf-8") as f:
            f.write(body)
        cand = run_shell(binary, script, work, env)
        ref = run_shell(reference, script, work, env)
        if cand.returncode != ref.returncode or cand.stdout != ref.stdout or cand.stderr != ref.stderr:
            raise AssertionError(
                f"fc differential mismatch for {name}:\n"
                f"candidate rc={cand.returncode} out={cand.stdout!r} err={cand.stderr!r}\n"
                f"zsh       rc={ref.returncode} out={ref.stdout!r} err={ref.stderr!r}"
            )
        print(f"PASS fc differential: {name}")


def main():
    binary = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "out" / "zsh-blood")
    binary = os.path.abspath(binary)
    if not os.access(binary, os.X_OK):
        print(f"binary not executable: {binary}", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="zshblood-read-fc-") as tmp:
        home = os.path.join(tmp, "home")
        work = os.path.join(tmp, "work")
        os.mkdir(home)
        os.mkdir(work)
        env = repl_env(home)
        write_editor("/tmp/zshblood-fc-editor.sh")
        read_gate(binary, work, home, env)
        print("PASS interactive read (prompt/editing/IFS/-r/-e/-s/-q/-k/Ctrl-C/Ctrl-D)")
        print("PASS interactive fc -l / fc -s / fc -e and print -z/read -z")
        history_file_gate(binary, work, home, env)
        print("PASS fc sees HISTFILE entries loaded at REPL startup")
        differential_gate(binary, work, home, env)
    print("PTY READ/FC OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
