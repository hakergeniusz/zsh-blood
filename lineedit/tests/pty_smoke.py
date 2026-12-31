#!/usr/bin/env python3
"""PTY integration smoke test for the lineedit demo binary.

Build the demo first:
  (cd lineedit && blood build lineedit.main -o /tmp/ai-agent/lineedit/lineedit-demo)

Run:
  python3 lineedit/tests/pty_smoke.py /tmp/ai-agent/lineedit/lineedit-demo
"""

import os
import pty
import select
import subprocess
import sys
import tempfile
import termios
import time


class PtySession:
    def __init__(self, binary, cwd, env):
        self.master, self.slave = pty.openpty()
        self.buf = b""
        self.proc = subprocess.Popen(
            [binary],
            stdin=self.slave,
            stdout=self.slave,
            stderr=self.slave,
            cwd=cwd,
            env=env,
            close_fds=True,
        )
        self.initial_termios = termios.tcgetattr(self.slave)

    def read_until(self, needle, timeout=5.0):
        deadline = time.time() + timeout
        while needle not in self.buf:
            remaining = deadline - time.time()
            if remaining <= 0:
                raise AssertionError(
                    f"timeout waiting for {needle!r}; output={self.buf[-400:]!r}"
                )
            ready, _, _ = select.select([self.master], [], [], min(remaining, 0.1))
            if not ready:
                if self.proc.poll() is not None:
                    # Drain anything left after exit.
                    try:
                        chunk = os.read(self.master, 4096)
                        if chunk:
                            self.buf += chunk
                            continue
                    except OSError:
                        pass
                    if needle not in self.buf:
                        raise AssertionError(
                            f"child exited {self.proc.returncode}; waiting for {needle!r}; "
                            f"output={self.buf[-400:]!r}"
                        )
                continue
            try:
                chunk = os.read(self.master, 4096)
            except OSError:
                continue
            if not chunk:
                self.proc.poll()
                continue
            self.buf += chunk

    def send(self, data):
        os.write(self.master, data)

    def clear_buffer(self):
        self.buf = b""

    def termios_now(self):
        return termios.tcgetattr(self.slave)

    def close(self):
        try:
            os.close(self.master)
        except OSError:
            pass
        try:
            os.close(self.slave)
        except OSError:
            pass


def mode_is_raw(attr):
    lflag = attr[3]
    oflag = attr[1]
    return (lflag & (termios.ICANON | termios.ECHO | termios.ISIG)) == 0 and (
        oflag & termios.OPOST
    ) == 0


def mode_is_cooked_like(original, now):
    # The bits lineedit must restore: line buffering, echo, signals, output post-processing.
    lmask = termios.ICANON | termios.ECHO | termios.ISIG
    return (now[3] & lmask) == (original[3] & lmask) and (
        now[1] & termios.OPOST
    ) == (original[1] & termios.OPOST)


def main():
    if len(sys.argv) != 2:
        print("usage: pty_smoke.py BINARY", file=sys.stderr)
        return 2
    binary = os.path.abspath(sys.argv[1])
    if not os.access(binary, os.X_OK):
        print(f"binary not executable: {binary}", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory(prefix="lineedit-pty-") as tmp:
        for name, body in (("alpha", "a"), ("alpine", "b"), ("beta", "c")):
            with open(os.path.join(tmp, name), "w") as f:
                f.write(body)
        os.mkdir(os.path.join(tmp, "sub"))
        hist = os.path.join(tmp, "hist")
        env = dict(os.environ)
        env["LINEDIT_HISTORY"] = hist

        s = PtySession(binary, tmp, env)
        try:
            s.read_until(b"$ ")
            assert mode_is_raw(s.termios_now()), "terminal did not enter raw mode"
            print("PASS raw mode entered while reading")

            # Editing: type abc, Left, Backspace, X, Enter => aXc.
            s.send(b"abc\x1b[D\x7fX\r")
            s.read_until(b"LINE:aXc\r\n")
            s.read_until(b"$ ")
            print("PASS arrows/backspace editing")

            # History: Up recalls aXc; Enter submits it.
            s.clear_buffer()
            s.send(b"\x1b[A\r")
            s.read_until(b"LINE:aXc\r\n")
            s.read_until(b"$ ")
            print("PASS in-memory history Up")

            # Completion: common prefix, then ambiguous list.
            s.clear_buffer()
            s.send(b"al\t")
            s.read_until(b"alp")
            s.send(b"\t")
            s.read_until(b"alpha  alpine")
            s.read_until(b"$ ")
            # Clear the line and complete a unique file (adds a space).
            s.send(b"\x15be\t\r")
            s.read_until(b"LINE:beta \r\n")
            s.read_until(b"$ ")
            # Unique directory completion gets a trailing slash, no space.
            s.clear_buffer()
            s.send(b"su\t\r")
            s.read_until(b"LINE:sub/\r\n")
            s.read_until(b"$ ")
            print("PASS Tab completion (common prefix, list, file, directory)")

            # Ctrl-C cancels the line, returns status 130-ish marker and keeps going.
            s.clear_buffer()
            s.send(b"abc\x03")
            s.read_until(b"INTERRUPT\r\n")
            s.read_until(b"$ ")
            assert mode_is_raw(s.termios_now()), "raw mode lost after Ctrl-C"
            print("PASS Ctrl-C interrupt and prompt recovery")

            # Ctrl-D on empty line exits cleanly and restores termios.
            s.send(b"\x04")
            s.read_until(b"EOF\r\n")
            rc = s.proc.wait(timeout=5)
            assert rc == 0, f"demo exited {rc}"
            assert mode_is_cooked_like(
                s.initial_termios, s.termios_now()
            ), "termios flags not restored after exit"
            print("PASS Ctrl-D EOF and terminal mode restored")

            with open(hist, "r", encoding="utf-8") as f:
                saved = f.read()
            assert ": 0:0;aXc\n" in saved, f"history missing aXc: {saved!r}"
            assert ": 0:0;beta \n" in saved, f"history missing beta: {saved!r}"
            print("PASS history file autosave with extended format")
        finally:
            if s.proc.poll() is None:
                s.proc.kill()
                s.proc.wait()
            s.close()
    print("PTY SMOKE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
