#!/usr/bin/env python3
"""PTY smoke test for interactive job control (jobs/fg/bg/disown/job states).

Usage:
  python3 app/tests/pty_job_control.py [out/zsh-blood]
"""

import os
import pty
import re
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROMPT = b"JOBS> "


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

    def read_until(self, needle, timeout=6.0):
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
                            chunk = chunk.replace(b"\x1b[?2004h", b"").replace(b"\x1b[?2004l", b"")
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
                # The line editor toggles bracketed paste around each prompt;
                # strip those markers so prompt matching stays mode-agnostic.
                chunk = chunk.replace(b"\x1b[?2004h", b"").replace(b"\x1b[?2004l", b"")
                self.buf += chunk

    def send(self, data):
        os.write(self.master, data)

    def clear(self):
        self.buf = b""

    def consume_until(self, needle):
        idx = self.buf.find(needle)
        if idx >= 0:
            self.buf = self.buf[idx + len(needle):]

    def command(self, data, expect):
        self.clear()
        self.send(data)
        captured = b""
        if expect:
            self.read_until(expect)
            captured = self.buf
            self.consume_until(expect)
        self.read_until(b"\r\n" + PROMPT)
        if expect:
            return captured
        return self.buf

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass


def run_gate(binary):
    with tempfile.TemporaryDirectory(prefix="zshblood-jobs-pty-") as tmp:
        home = os.path.join(tmp, "home")
        work = os.path.join(tmp, "work")
        os.mkdir(home)
        os.mkdir(work)
        env = {
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "HOME": home,
            "ZDOTDIR": home,
            "PS1": "JOBS> ",
            "TERM": "xterm",
        }
        s = PtySession([binary, "-f"], work, env)
        try:
            s.read_until(PROMPT)

            s.command(b"sleep 5 &\r", b"")  # prompt returns after background start
            s.command(b"jobs\r", b"[1]  + running    sleep 5")
            print("PASS interactive background job listed by jobs")

            s.command(b"print -- ${jobstates[1]}\r", b"running:+:")
            st = s.command(b"jobs -l\r", b"running    sleep 5")
            m = re.search(rb"\[1\]  \+ (\d+) running    sleep 5", st)
            assert m, f"missing pid in jobs -l output: {st!r}"
            pid = m.group(1)
            s.command(b"print $!\r", pid)
            s.command(b"jobs -p\r", pid)
            print("PASS $!, jobs -l and jobs -p agree on the job pid")

            s.command(b"kill -STOP %1\r", b"")
            s.command(b"sleep 0.1\r", b"")
            s.command(b"jobs\r", b"suspended (signal)  sleep 5")
            s.command(b"print -- ${jobstates[1]}\r", b"suspended:+:")
            s.command(b"print -- ${jobstates[1]}\r", b"suspended (signal)")
            print("PASS SIGSTOP marks the job suspended in jobs and $jobstates")

            s.command(b"bg %1\r", b"")
            s.command(b"jobs\r", b"running    sleep 5")
            print("PASS bg resumes a stopped job")

            s.command(b"kill %1\r", b"")
            s.command(b"wait %1\r", b"")
            s.command(b"echo W=$?\r", b"W=143")
            tail = s.command(b"jobs\r", b"")
            assert b"[1]" not in tail, tail
            print("PASS kill %job and wait return the signal status")

            s.command(b"(sleep 0.2; echo FGDONE) &\r", b"")
            s.clear()
            s.send(b"fg %1\r")
            s.read_until(b"FGDONE", timeout=6.0)
            s.consume_until(b"FGDONE")
            s.read_until(b"\r\n" + PROMPT)
            s.command(b"echo FG=$?\r", b"FG=0")
            tail = s.command(b"jobs\r", b"")
            assert b"[1]" not in tail, tail
            print("PASS fg waits for the foreground job and reports status")

            s.command(b"sleep 1 &\r", b"")
            s.command(b"dp=$!\r", b"")
            s.command(b"disown %1\r", b"")
            tail = s.command(b"jobs\r", b"")
            assert b"[1]" not in tail, tail
            s.command(b"kill $dp\r", b"")
            print("PASS disown removes the job from the table")

            s.command(b"sleep 0.2 &\r", b"")
            s.command(b"disown -h %1\r", b"")
            s.command(b"jobs\r", b"[1]  + running    sleep 0.2")
            s.command(b"wait %1\r", b"")
            print("PASS disown -h keeps the job in the table")

            s.command(b"sleep 1 &\r", b"")
            s.command(b"sleep 1 &\r", b"")
            s.command(b"disown -a\r", b"")
            tail = s.command(b"jobs\r", b"")
            assert b"[1]" not in tail and b"[2]" not in tail, tail
            s.command(b"kill %1 %2 2>/dev/null\r", b"")
            print("PASS disown -a removes all jobs")

            s.clear()
            s.send(b"exit\r")
            s.proc.wait(timeout=5)
        finally:
            s.close()


def main():
    binary = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "out" / "zsh-blood")
    if not os.path.isabs(binary):
        binary = os.path.abspath(binary)
    run_gate(binary)
    print("pty_job_control: OK")


if __name__ == "__main__":
    main()
