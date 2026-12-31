#!/usr/bin/env python3
"""PTY parity test for polished interactive job control against zsh 5.9.3.

Usage:
  python3 app/tests/pty_job_control_polish.py [out/zsh-blood]

Compares deterministic job-notification, jobs-listing, job-spec and
no-job-control output between /usr/bin/zsh and the candidate binary.  The two
shells run the same PTY transcript; job lines are extracted and process ids
are normalised to <PID> before comparison.
"""

import fcntl
import os
import pty
import re
import select
import signal
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROMPT = b"P> "
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
START_RE = re.compile(r"^\[\d+\](?: \d+)+$")
JOB_RE = re.compile(r"^\[\d+\]  [+ -] ")
PID_LINE_RE = re.compile(r"^ {7}\d+ ")
CONT_RE = re.compile(r"^ {7,}[a-z]")
ERR_RE = re.compile(r"^(?:fg|bg|jobs|disown|wait): ")
MARK_RE = re.compile(r"^(?:MON|NOMON|JS=|JT=|JD=|W=|F=|B=|\(pwd : )")


class PtySession:
    def __init__(self, argv, cwd, env):
        self.master, self.slave = pty.openpty()
        self.buf = b""
        self.all = b""
        self.proc = subprocess.Popen(
            argv,
            stdin=self.slave,
            stdout=self.slave,
            stderr=self.slave,
            cwd=cwd,
            env=env,
            close_fds=True,
            preexec_fn=self._preexec,
        )

    def _preexec(self):
        os.setsid()
        fcntl.ioctl(self.slave, termios.TIOCSCTTY, 0)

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
                            self.buf += chunk
                            self.all += chunk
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
                self.all += chunk

    def send(self, data):
        os.write(self.master, data)

    def read_prompt(self, timeout=6.0):
        # The raw line editors redraw "P> " on every keystroke (preceded by
        # CR), so wait for a prompt at a real line boundary: either after the
        # submit newline (candidate) or after zsh's clear-to-eol escape.
        deadline = time.time() + timeout
        done = re.compile(rb"(?:\n|\x1b\[J)(?:\x1b\[[0-9;?]*[A-Za-z])*P> ")
        while not done.search(self.buf):
            remaining = deadline - time.time()
            if remaining <= 0:
                raise AssertionError(
                    f"timeout waiting for prompt; output={self.buf[-800:]!r}"
                )
            ready, _, _ = select.select([self.master], [], [], min(remaining, 0.1))
            if not ready:
                if self.proc.poll() is not None:
                    raise AssertionError(
                        f"child exited {self.proc.returncode}; output={self.buf[-800:]!r}"
                    )
                continue
            try:
                chunk = os.read(self.master, 4096)
            except OSError:
                continue
            if chunk:
                self.buf += chunk
                self.all += chunk

    def command(self, data, wait_prompt=True):
        self.buf = b""
        self.send(data)
        if wait_prompt:
            self.read_prompt()
            seen = self.buf
            self.buf = b""
            return seen
        return b""

    def empty_line(self):
        self.command(b"\r")

    def close(self):
        # Kill any background job processes mentioned in start notifications,
        # then the shell's own process group.  This keeps failures orphan-free.
        try:
            text = self.all.decode("utf-8", "replace")
            for match in re.finditer(r"\[\d+\] ((?:\d+)(?: \d+)*)", text):
                for tok in match.group(1).split():
                    pid = int(tok)
                    if pid > 1:
                        try:
                            os.kill(pid, signal.SIGKILL)
                        except OSError:
                            pass
        except Exception:
            pass
        if self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except OSError:
                try:
                    self.proc.kill()
                except OSError:
                    pass
            try:
                self.proc.wait(timeout=3)
            except Exception:
                pass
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
        "PS1": "P> ",
        "TERM": "xterm",
        "LC_ALL": "C",
    }


def extract_lines(raw):
    text = ANSI_RE.sub("", raw.decode("utf-8", "replace"))
    out = []
    for chunk in re.split(r"[\r\n]+", text):
        if not chunk:
            continue
        line = chunk
        keep = False
        if START_RE.match(line.strip()):
            line = line.strip()
            keep = True
        elif JOB_RE.match(line):
            keep = True
        elif PID_LINE_RE.match(line):
            keep = True
        elif CONT_RE.match(line) and not line.lstrip().startswith("P> "):
            keep = True
        elif ERR_RE.match(line):
            keep = True
        elif MARK_RE.match(line):
            keep = True
        if not keep:
            continue
        line = re.sub(r"\b\d{3,}\b", "<PID>", line)
        # zsh emits trailing command spaces after a pipeline stage's `| `.
        out.append(line)
    return out


def run_pty(binary, steps):
    with tempfile.TemporaryDirectory(prefix="zshblood-job-polish-") as tmp:
        home = os.path.join(tmp, "home")
        os.mkdir(home)
        env = repl_env(home)
        s = PtySession([binary, "-f"], home, env)
        try:
            s.read_until(PROMPT)
            s.buf = b""
            for data in steps:
                s.command(data)
            s.buf = b""
            s.send(b"exit\r")
            try:
                s.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        finally:
            s.close()
        return extract_lines(s.all)


def scenario_notify():
    return [
        b"sleep 0.1 &\r",
        b"sleep 0.3\r",
        b"\r",
        b"sleep 5 &\r",
        b"kill -STOP %1\r",
        b"sleep 0.2\r",
        b"\r",
        b"bg %1\r",
        b"jobs\r",
        b"kill %1\r",
        b"sleep 0.3\r",
        b"\r",
        b"jobs\r",
    ]


def scenario_pipeline():
    return [
        b"sleep 5 | sleep 6 &\r",
        b"jobs\r",
        b"jobs -l\r",
        b"jobs -p\r",
        b"jobs -d\r",
        b"print 'JS='$jobstates[1]\r",
        b"print 'JT='$jobtexts[1]\r",
        b"disown %1\r",
        b"jobs\r",
    ]


def scenario_specs():
    return [
        b"sleep 5 &\r",
        b"sleep 6 &\r",
        b"jobs %+ %- %% %1 '%?sl'\r",
        b"fg %zz\r",
        b"bg %99\r",
        b"wait %99\r",
        b"disown\r",
        b"disown %1\r",
        b"disown\r",
        b"disown\r",
    ]


def scenario_no_monitor():
    return [
        b"unsetopt monitor\r",
        b"[[ -o monitor ]] && echo MON || echo NOMON\r",
        b"sleep 0.2 &\r",
        b"sleep 0.4\r",
        b"\r",
        b"jobs\r",
        b"fg\r",
        b"bg\r",
        b"setopt monitor\r",
        b"[[ -o monitor ]] && echo MON || echo NOMON\r",
    ]


def parity_scenarios(candidate):
    zsh = "/usr/bin/zsh"
    for name, steps in [
        ("notifications", scenario_notify()),
        ("pipeline", scenario_pipeline()),
        ("specs", scenario_specs()),
        ("monitor", scenario_no_monitor()),
    ]:
        expected = run_pty(zsh, steps)
        actual = run_pty(candidate, steps)
        if expected != actual:
            raise AssertionError(
                f"{name} mismatch:\n  zsh:     {expected!r}\n  candidate: {actual!r}"
            )
        print(f"PASS {name} parity ({len(actual)} job lines)")


def noninteractive_parity(candidate):
    home = tempfile.mkdtemp(prefix="zshblood-job-ni-")
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "LC_ALL": "C"}
    commands = [
        "sleep 0.1 & wait; fg",
        "sleep 0.1 & wait; bg",
        "setopt monitor; echo ok",
        "setopt -o monitor",
        "unsetopt monitor; echo ok",
        "sleep 0.1 & wait; jobs -l",
    ]
    for cmd in commands:
        a = subprocess.run(
            ["/usr/bin/zsh", "-f", "-c", cmd],
            env=env,
            capture_output=True,
            timeout=10,
        )
        b = subprocess.run(
            [candidate, "-f", "-c", cmd],
            env=env,
            capture_output=True,
            timeout=10,
        )
        if (a.returncode, a.stdout, a.stderr) != (b.returncode, b.stdout, b.stderr):
            raise AssertionError(
                f"non-interactive mismatch for {cmd!r}:\n"
                f"  zsh: {(a.returncode, a.stdout, a.stderr)!r}\n"
                f"  candidate: {(b.returncode, b.stdout, b.stderr)!r}"
            )
    print(f"PASS non-interactive monitor/error parity ({len(commands)} commands)")


def jobs_n_extension(candidate):
    with tempfile.TemporaryDirectory(prefix="zshblood-job-n-") as tmp:
        home = os.path.join(tmp, "home")
        os.mkdir(home)
        s = PtySession([candidate, "-f"], home, repl_env(home))
        try:
            s.read_until(PROMPT)
            s.buf = b""
            s.command(b"sleep 5 &\r")
            first = s.command(b"jobs -n\r")
            second = s.command(b"jobs -n\r")
            assert b"[1]" in first, first
            assert b"[1]" not in second, second
            s.command(b"kill %1\r")
            s.send(b"exit\r")
            try:
                s.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
        finally:
            s.close()
    print("PASS jobs -n extension")


def main():
    candidate = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "out" / "zsh-blood")
    if not os.path.isabs(candidate):
        candidate = os.path.abspath(candidate)
    if not os.access(candidate, os.X_OK):
        print(f"binary not executable: {candidate}", file=sys.stderr)
        return 2
    parity_scenarios(candidate)
    noninteractive_parity(candidate)
    jobs_n_extension(candidate)
    print("PTY JOB CONTROL POLISH OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
