#!/usr/bin/env python3
"""Interactive integration matrix for zsh-blood's REPL, lineedit v2 and startup.

Complements app/tests/pty_smoke.py and app/tests/pty_job_control.py with
deterministic PTY coverage of ZLE-style editing, history expansion, prompt
expansion, continuation handling, and startup file flow.

Usage:
  python3 app/tests/pty_interactive.py [out/zsh-blood]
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
REF_SHELL = "/usr/bin/zsh"
PASTE_ON = b"\x1b[?2004h"
PASTE_OFF = b"\x1b[?2004l"
DEFAULT_TIMEOUT = 6.0


class PtySession:
    """Deterministic raw-PTY driver with strict timeouts and full cleanup."""

    def __init__(self, argv, cwd, env, timeout=DEFAULT_TIMEOUT):
        self.timeout = timeout
        self.master, self.slave = pty.openpty()
        self.initial_termios = termios.tcgetattr(self.slave)
        self.buf = b""
        self.raw_buf = b""
        self.proc = subprocess.Popen(
            argv,
            stdin=self.slave,
            stdout=self.slave,
            stderr=self.slave,
            cwd=cwd,
            env=env,
            close_fds=True,
        )
        self.closed = False

    def _pump(self, wait):
        ready, _, _ = select.select([self.master], [], [], wait)
        if not ready:
            return False
        try:
            chunk = os.read(self.master, 8192)
        except OSError:
            return False
        if not chunk:
            return False
        self.raw_buf = (self.raw_buf + chunk)[-131072:]
        # Bracketed-paste toggles surround every read_line call; stripping them
        # keeps prompt matching independent of terminal capability emission.
        chunk = chunk.replace(PASTE_ON, b"").replace(PASTE_OFF, b"")
        self.buf = (self.buf + chunk)[-131072:]
        return True

    def read_until(self, needle, timeout=None):
        limit = self.timeout if timeout is None else timeout
        deadline = time.monotonic() + limit
        while needle not in self.buf:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError(
                    f"timeout {limit}s waiting for {needle!r}; output={self.buf[-700:]!r}"
                )
            self._pump(min(remaining, 0.05))
            if needle not in self.buf and self.proc.poll() is not None:
                # Child may have exited with buffered output still in the PTY.
                drained = False
                for _ in range(8):
                    if not self._pump(0.01):
                        break
                    drained = True
                if needle not in self.buf:
                    raise AssertionError(
                        f"child exited {self.proc.returncode}; waiting {needle!r}; "
                        f"output={self.buf[-700:]!r}"
                    )
                if drained:
                    continue
        return self.buf

    def settle(self, quiet=0.25):
        """Read everything available for `quiet` seconds (no output expected)."""
        deadline = time.monotonic() + quiet
        while time.monotonic() < deadline:
            self._pump(min(0.03, deadline - time.monotonic()))

    def assert_absent(self, needle, quiet=0.25):
        self.settle(quiet)
        assert needle not in self.buf, f"unexpected {needle!r} in {self.buf[-700:]!r}"

    def send(self, data):
        os.write(self.master, data)

    def clear(self):
        self.buf = b""

    def consume_until(self, needle):
        idx = self.buf.find(needle)
        if idx < 0:
            raise AssertionError(f"consume_until: {needle!r} not in {self.buf[-700:]!r}")
        self.buf = self.buf[idx + len(needle):]

    def edit(self, keys, expected, prompt=None):
        """Send keystrokes, wait for the executed output line and next prompt."""
        self.clear()
        self.send(keys)
        self.read_until(expected)
        captured = self.buf
        self.consume_until(expected)
        if prompt is not None:
            self.read_until(prompt)
        return captured

    def command(self, line, expected, prompt=None):
        return self.edit(line + b"\r", expected, prompt)

    def sync_command(self, line, prompt):
        """Send a silent command and wait for the newline + fresh prompt."""
        self.clear()
        self.send(line + b"\r")
        self.read_until(b"\r\n" + prompt)
        self.clear()

    def termios_now(self):
        return termios.tcgetattr(self.slave)

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.proc.poll() is None:
            self.proc.kill()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass


def termios_cooked_like(original, now):
    lmask = termios.ICANON | termios.ECHO | termios.ISIG
    return (now[3] & lmask) == (original[3] & lmask) and (
        now[1] & termios.OPOST
    ) == (original[1] & termios.OPOST)


def base_env(home, **extra):
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": home,
        "ZDOTDIR": home,
        "USER": "alice",
        "HOST": "box",
        "PS1": "ZBT> ",
        "TERM": "xterm",
        "LC_ALL": "C.UTF-8",
        "LANG": "C.UTF-8",
        "TZ": "UTC",
    }
    env.update(extra)
    return env


def make_dirs(tmp, *names):
    paths = []
    for name in names:
        p = os.path.join(tmp, name)
        os.makedirs(p, exist_ok=True)
        paths.append(p)
    return paths


def write_file(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def read_file(path):
    if not os.path.exists(path):
        return ""
    return Path(path).read_text(encoding="utf-8")


def lineedit_gate(binary):
    """REPL + lineedit v2 integration through app.main on a real PTY."""
    with tempfile.TemporaryDirectory(prefix="zshblood-inter-lineedit-") as tmp:
        home, work = make_dirs(tmp, "home", "work")
        write_file(os.path.join(work, "alpha.txt"), "A\n")
        write_file(os.path.join(work, "alpine.txt"), "B\n")
        write_file(os.path.join(work, "zbtfile.txt"), "ZBT_FILE_CONTENT\n")
        os.mkdir(os.path.join(work, "subdir"))
        s = PtySession([binary, "-f"], work, base_env(home))
        try:
            s.read_until(b"ZBT> ")
            s.settle(0.15)
            assert PASTE_ON in s.raw_buf, s.raw_buf[-400:]
            print("PASS REPL enters raw mode with bracketed paste on")

            # Alt-b / Alt-f word movement.
            s.edit(b"echo ZBT_W1 one two\x1bbX\r", b"\r\nZBT_W1 one Xtwo\r\n", b"ZBT> ")
            s.edit(b"echo ZBT_W2 one two\x1bb\x1bfY\r", b"\r\nZBT_W2 one twoY\r\n", b"ZBT> ")
            s.edit(
                b"echo ZBT_W3 one two\x1b[1;3DZ\r",
                b"\r\nZBT_W3 one Ztwo\r\n",
                b"ZBT> ",
            )
            print("PASS Alt-b/Alt-f and Alt-Left word movement")

            # Alt-Backspace kills a word backward; Ctrl-Y yanks it back.
            s.edit(b"echo ZBT_K1 one two\x1b\x7fX\r", b"\r\nZBT_K1 one X\r\n", b"ZBT> ")
            s.edit(
                b"echo ZBT_K2 one two\x1b\x7f\x19\r",
                b"\r\nZBT_K2 one two\r\n",
                b"ZBT> ",
            )
            # Alt-d kills a word forward; Ctrl-Y yanks it back.
            s.edit(
                b"echo ZBT_K3 one two\x1bb\x1bdX\r",
                b"\r\nZBT_K3 one X\r\n",
                b"ZBT> ",
            )
            s.edit(
                b"echo ZBT_K4 one two\x1bb\x1bd\x19\r",
                b"\r\nZBT_K4 one two\r\n",
                b"ZBT> ",
            )
            print("PASS Alt-Backspace / Alt-d kill word and Ctrl-Y yank")

            # Ctrl-T transposes the two characters before the cursor.
            s.edit(b"echo ZBT_T1 ab\x14\r", b"\r\nZBT_T1 ba\r\n", b"ZBT> ")
            s.edit(b"echo ZBT_T2 xy\x14\r", b"\r\nZBT_T2 yx\r\n", b"ZBT> ")
            print("PASS Ctrl-T transpose")

            # Ctrl-R reverse incremental search: accept and cancel (Ctrl-G, Esc).
            s.command(b"echo ZBT_SEARCH_NEEDLE\r", b"\r\nZBT_SEARCH_NEEDLE\r\n", b"ZBT> ")
            cap = s.edit(
                b"\x12ZBT_SEARCH_NEEDLE\r",
                b"\r\nZBT_SEARCH_NEEDLE\r\n",
                b"ZBT> ",
            )
            assert b"(reverse-i-search)" in cap, cap[-400:]
            cap = s.edit(
                b"echo ZBT_DRAFT_G\x12ZBT_SEARCH_NEEDLE\x07\r",
                b"\r\nZBT_DRAFT_G\r\n",
                b"ZBT> ",
            )
            assert b"(reverse-i-search)" in cap, cap[-400:]
            s.edit(
                b"echo ZBT_DRAFT_ESC\x12ZBT_SEARCH_NEEDLE\x1b\r",
                b"\r\nZBT_DRAFT_ESC\r\n",
                b"ZBT> ",
            )
            s.edit(
                b"echo ZBT_DRAFT_C\x12ZBT_SEARCH_NEEDLE\x03\r",
                b"\r\nZBT_DRAFT_C\r\n",
                b"ZBT> ",
            )
            print("PASS Ctrl-R reverse incremental search accept and cancel")

            # Bracketed paste inserts literally: no early execution, no key
            # interpretation (embedded CR / ETX bytes stay in the line).
            s.clear()
            s.send(b"\x1b[200~echo ZBT_PASTE_NOW\x1b[201~")
            s.read_until(b"echo ZBT_PASTE_NOW")
            s.assert_absent(b"\r\nZBT_PASTE_NOW\r\n")
            s.send(b"\r")
            s.read_until(b"\r\nZBT_PASTE_NOW\r\n")
            s.consume_until(b"\r\nZBT_PASTE_NOW\r\n")
            s.read_until(b"ZBT> ")
            s.clear()
            s.send(b"\x1b[200~echo ZBT_PASTE_LIT\x03echo ZBT_PASTE_TAIL\r\x1b[201~")
            s.read_until(b"echo ZBT_PASTE_LIT")
            s.assert_absent(b"^C\r\n")
            s.send(b"\r")
            s.read_until(b"\r\nZBT_PASTE_LIT\x03echo ZBT_PASTE_TAIL")
            s.consume_until(b"\r\nZBT_PASTE_LIT\x03echo ZBT_PASTE_TAIL")
            s.read_until(b"ZBT> ")
            print("PASS bracketed paste literal insertion (no execute, no key decode)")

            # Insert toggles overwrite mode (CSI 2~); a second toggle restores insert.
            s.edit(
                b"echo ZBT_O1 abc\x1b[2~\x1b[D\x1b[D\x1b[DX\r",
                b"\r\nZBT_O1 Xbc\r\n",
                b"ZBT> ",
            )
            s.edit(
                b"echo ZBT_O2 abc\x1b[2~\x1b[2~\x1b[D\x1b[D\x1b[DX\r",
                b"\r\nZBT_O2 Xabc\r\n",
                b"ZBT> ",
            )
            print("PASS Insert/overwrite mode toggle")

            # Unicode wide and combining characters: scalar cursor movement
            # with display-cell redraw (lineedit documents scalar-level editing).
            cap = s.edit(
                "echo ZBT_U1 a日本b\x1b[D\x1b[DX\r".encode("utf-8"),
                "\r\nZBT_U1 a日X本b\r\n".encode("utf-8"),
                b"ZBT> ",
            )
            assert b"\x1b[K" in cap and b"\x1b[3D" in cap, cap[-400:]
            s.edit(
                "echo ZBT_U2 e\u0301x\x1b[DY\r".encode("utf-8"),
                "\r\nZBT_U2 e\u0301Yx\r\n".encode("utf-8"),
                b"ZBT> ",
            )
            # A long wide line triggers horizontal scroll redraw without corruption.
            long_tail = "日本" * 40
            s.edit(
                f"echo ZBT_U3 {long_tail}\r".encode("utf-8"),
                f"\r\nZBT_U3 {long_tail}\r\n".encode("utf-8"),
                b"ZBT> ",
            )
            print("PASS Unicode wide/combining editing and redraw")

            # Tab completion baseline preserved (unique file, directory, list).
            s.edit(b"cat zbtf\t\r", b"\r\nZBT_FILE_CONTENT\r\n", b"ZBT> ")
            cap = s.edit(b"echo sub\t\r", b"\r\nsubdir/\r\n", b"ZBT> ")
            assert b"echo subdir/" in cap, cap[-400:]
            cap = s.edit(b"echo alp\t", b"", None)
            # Ambiguous prefix lists both matches then redraws the prompt/line.
            s.read_until(b"alpha.txt  alpine.txt")
            s.assert_absent(b"\r\nalpha.txt  alpine.txt\r\n", 0.1)
            s.send(b"\x15")  # Ctrl-U clears the line for subsequent cases
            s.read_until(b"ZBT> ")
            print("PASS Tab completion baseline (file, directory, ambiguous list)")

            # Ctrl-C cancels the line; continuation buffer is reset too.
            s.edit(b"echo ZBT_SKIP\x03", b"^C\r\n", b"ZBT> ")
            s.command(b"echo ZBT_AFTER_C\r", b"\r\nZBT_AFTER_C\r\n", b"ZBT> ")
            s.clear()
            s.send(b"if true\r")
            s.read_until(b"\r\n> ")
            s.send(b"\x03")
            s.read_until(b"^C\r\n")
            s.consume_until(b"^C\r\n")
            s.read_until(b"ZBT> ")
            s.command(b"echo ZBT_AFTER_CONT\r", b"\r\nZBT_AFTER_CONT\r\n", b"ZBT> ")
            print("PASS Ctrl-C cancels line and resets continuation")

            # Ctrl-D on a non-empty line deletes forward; on empty exits with status.
            s.sync_command(b"false", b"ZBT> ")
            s.edit(
                b"echo ZBT_D1 ax\x1b[D\x1b[D\x04Z\r",
                b"\r\nZBT_D1 Zx\r\n",
                b"ZBT> ",
            )
            s.sync_command(b"false", b"ZBT> ")
            s.clear()
            s.send(b"\x04")
            rc = s.proc.wait(timeout=5)
            assert rc == 1, f"expected Ctrl-D exit status 1, got {rc}"
            assert PASTE_OFF in s.raw_buf, "bracketed paste not disabled at exit"
            assert termios_cooked_like(
                s.initial_termios, s.termios_now()
            ), "termios not restored on Ctrl-D exit"
            print("PASS Ctrl-D forward-delete on non-empty line and EOF exit/restore")
        finally:
            s.close()

        # History file persisted by the interactive editor.
        hist = read_file(os.path.join(home, ".zsh_history"))
        for expected in (
            ": 0:0;echo ZBT_W1 one Xtwo\n",
            ": 0:0;echo ZBT_K4 one two\n",
            ": 0:0;echo ZBT_U1 a日X本b\n",
        ):
            assert expected in hist, f"missing {expected!r} in history: {hist[-600:]!r}"
        print("PASS REPL history file persistence")


def history_expand_gate(binary):
    """Interactive ! history expansion, quick substitution and persistence."""
    lines = [
        "print -r -- HXBASE one two",
        "!!",
        "echo last:!$",
        "!-1",
        "!1",
        "^HXBASE^REPL^",
        "echo prefix:!print",
        "print -r -- QUOTED:'!!'",
    ]
    script = ("\n".join(lines) + "\nexit\n").encode("utf-8")

    with tempfile.TemporaryDirectory(prefix="zshblood-inter-hx-") as tmp:
        home, work = make_dirs(tmp, "home", "work")
        env = base_env(home)
        env.pop("ZDOTDIR")
        env["HISTFILE"] = os.path.join(home, ".zsh_history")

        def run(shell):
            r = subprocess.run(
                [shell, "-f", "-i"],
                input=script,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=work,
                env=env,
                timeout=15,
            )
            return r.returncode, r.stdout, r.stderr

        rc, out, err = run(binary)
        assert rc == 0, (rc, out, err)
        got = [x for x in out.decode("utf-8", "replace").splitlines() if x.strip()]
        expected = [
            "HXBASE one two",
            "HXBASE one two",
            "last:two",
            "last:two",
            "HXBASE one two",
            "REPL one two",
            "prefix:print -r -- REPL one two",
            "QUOTED:!!",
        ]
        assert got == expected, f"candidate history expansion mismatch:\ngot={got}\nexp={expected}\nstderr={err!r}"

        if os.path.exists(REF_SHELL):
            rrc, rout, rerr = run(REF_SHELL)
            assert rrc == 0, (rrc, rout, rerr)
            ref_got = [x for x in rout.decode("utf-8", "replace").splitlines() if x.strip()]
            assert ref_got == expected, f"oracle history expansion changed:\ngot={ref_got}\nexp={expected}"
        print("PASS interactive !!, !$, !-1, !n, !prefix, ^old^new^, quote suppression vs zsh")

        # BANG_HIST disabled suppresses expansion.
        env_off = dict(env)
        env_off["HISTFILE"] = os.path.join(home, ".zsh_history_off")
        script_off = b"print -r -- ZBT_OFF alpha\nsetopt nobanghist\nprint -r -- '!!' no:!!\nexit\n"
        r = subprocess.run(
            [binary, "-f", "-i"],
            input=script_off,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=work,
            env=env_off,
            timeout=15,
        )
        assert r.returncode == 0 and r.stdout == b"ZBT_OFF alpha\n!! no:!!\n", (
            r.returncode, r.stdout, r.stderr
        )
        print("PASS setopt nobanghist suppresses interactive expansion")

        # Failed expansion reports an error and does not execute the line.
        env_fail = dict(env)
        env_fail["HISTFILE"] = os.path.join(home, ".zsh_history_fail")
        script_fail = b"print -r -- ZBT_FAIL ok\necho !99\necho ZBT_AFTER_FAIL\nexit\n"
        r = subprocess.run(
            [binary, "-f", "-i"],
            input=script_fail,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=work,
            env=env_fail,
            timeout=15,
        )
        assert r.returncode == 0 and r.stdout == b"ZBT_FAIL ok\nZBT_AFTER_FAIL\n", (
            r.returncode, r.stdout, r.stderr
        )
        assert b"event not found" in r.stderr, r.stderr
        print("PASS failed history expansion reports error and skips execution")

        # Expanded lines are written to the history file.
        hist = read_file(os.path.join(home, ".zsh_history"))
        assert ": 0:0;print -r -- REPL one two\n" in hist, hist[-800:]
        assert ": 0:0;print -r -- QUOTED:'!!'\n" in hist, hist[-800:]
        print("PASS history expansion results persisted to HISTFILE")


def prompt_and_startup_gate(binary):
    """Startup file order, CLI flags and prompt expansion through the REPL."""
    ref = REF_SHELL
    with tempfile.TemporaryDirectory(prefix="zshblood-inter-startup-") as tmp:
        home, zdot, work = make_dirs(tmp, "home", "zdot", "work")
        os.mkdir(os.path.join(home, "subdir"))
        log = os.path.join(tmp, "startup.log")

        def marker(name, log_path=log):
            return f"print -r -- {name} >> '{log_path}'\n"

        # Native startup files in ZDOTDIR with distinct, ordered markers and
        # variables / prompt settings. HOME contains decoys that must be ignored.
        for name, tag in (
            (".zshenv", "zshenv"),
            (".zprofile", "zprofile"),
            (".zshrc", "zshrc"),
            (".zlogin", "zlogin"),
            (".zlogout", "zlogout"),
        ):
            write_file(os.path.join(zdot, name), marker(tag))
        write_file(os.path.join(home, ".zshenv"), marker("home-decoy-env"))
        write_file(os.path.join(home, ".zshrc"), marker("home-decoy-rc"))
        env = base_env(home, ZDOTDIR=zdot, LC_ALL="C", LANG="C")
        env.pop("PS1")

        def run_case(shell, argv, stdin=b""):
            if os.path.exists(log):
                os.unlink(log)
            r = subprocess.run(
                [shell, *argv],
                input=stdin,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=work,
                env=env,
                timeout=15,
            )
            return r.returncode, r.stdout, read_file(log)

        cases = [
            (["-d", "-c", "echo ZBT_CMD"], "", "zshenv\n", b"ZBT_CMD\n", 0),
            (["-d", "-l", "-c", "echo ZBT_CMD"], "", "zshenv\nzprofile\nzlogin\n", b"ZBT_CMD\n", 0),
            (["-d", "-lic", "echo ZBT_CMD"], "", "zshenv\nzprofile\nzshrc\nzlogin\nzlogout\n", b"ZBT_CMD\n", 0),
            (["-f", "-d", "-l", "-c", "echo ZBT_CMD"], "", "", b"ZBT_CMD\n", 0),
            (["-d", "-n", "-c", "echo ZBT_CMD"], "", "", b"", 0),
        ]
        for argv, stdin, want_log, want_out, want_rc in cases:
            got_rc, got_out, got_log = run_case(binary, argv, stdin.encode())
            assert (got_rc, got_out, got_log) == (want_rc, want_out, want_log), (
                argv, got_rc, got_out, got_log
            )
            if os.path.exists(ref):
                ref_rc, ref_out, ref_log = run_case(ref, argv, stdin.encode())
                assert (ref_rc, ref_out, ref_log) == (want_rc, want_out, want_log), (
                    "oracle", argv, ref_rc, ref_out, ref_log
                )
        print("PASS startup order and -d/-l/-f/-n flags match zsh")

        # Interactive login PTY sources all startup files in order, runs
        # .zlogout on exit, and honors PS1 expanded from .zshrc.
        write_file(
            os.path.join(zdot, ".zshrc"),
            marker("zshrc", log) + "PS1='<%n@%m:%~:%#:%?%%> '\n",
        )
        if os.path.exists(log):
            os.unlink(log)
        s = PtySession([binary, "-d", "-l"], home, env)
        try:
            prompt0 = b"<alice@box:~:%:0%> "
            s.read_until(prompt0)
            assert read_file(log) == "zshenv\nzprofile\nzshrc\nzlogin\n", read_file(log)
            s.command(b"false\r", b"", b"<alice@box:~:%:1%> ")
            s.command(b"cd subdir\r", b"", b"<alice@box:~/subdir:%:0%> ")
            s.command(b"cd ..\r", b"", b"<alice@box:~:%:0%> ")
            # Continuation prompt and Ctrl-C reset: status 130 reflected in %?.
            s.clear()
            s.send(b"if true\r")
            s.read_until(b"\r\n> ")
            s.send(b"\x03")
            s.read_until(b"^C\r\n")
            s.consume_until(b"^C\r\n")
            s.read_until(b"<alice@box:~:%:130%> ")
            s.command(b"echo ZBT_PROMPT_OK\r", b"\r\nZBT_PROMPT_OK\r\n", b"<alice@box:~:%:0%> ")
            s.clear()
            s.send(b"exit\r")
            rc = s.proc.wait(timeout=5)
            assert rc == 0, f"expected login PTY exit 0, got {rc}"
            assert read_file(log) == "zshenv\nzprofile\nzshrc\nzlogin\nzlogout\n", read_file(log)
            print("PASS interactive startup, PS1 escapes (%n/%m/%~/%#/%?/%%), continuation and .zlogout")
        finally:
            s.close()

        # sh/ksh emulation startup ($ENV and .profile) isolated in HOME/ZDOTDIR.
        sh_home, sh_zdot, sh_work = make_dirs(tmp, "sh-home", "sh-zdot", "sh-work")
        sh_log = os.path.join(tmp, "sh-startup.log")
        write_file(os.path.join(sh_home, ".profile"), marker("home-profile", sh_log))
        write_file(os.path.join(sh_home, ".zlogout"), marker("home-zlogout", sh_log))
        write_file(
            os.path.join(sh_home, "envfile"),
            f"print -r -- envfile >> '{sh_log}'\nENVVAR=ZBT_ENV\n",
        )
        sh_env = base_env(sh_home, ZDOTDIR=sh_zdot, ENV="$HOME/envfile")
        sh_env.pop("PS1")

        def run_sh(shell, argv0, argv):
            if os.path.exists(sh_log):
                os.unlink(sh_log)
            r = subprocess.run(
                [argv0, *argv],
                executable=shell,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=sh_work,
                env=sh_env,
                timeout=15,
            )
            return r.returncode, r.stdout, read_file(sh_log)

        probe = 'echo "ZBT_SH envvar=$ENVVAR flags=$-"'
        cand = run_sh(binary, "sh", ["-l", "-i", "-c", probe])
        assert cand == (0, b"ZBT_SH envvar=ZBT_ENV flags=il\n", "home-profile\nenvfile\nhome-zlogout\n"), cand
        if os.path.exists(ref):
            assert run_sh(ref, "sh", ["-l", "-i", "-c", probe]) == cand
        print("PASS sh/ksh startup (.profile + $ENV + logout) matches zsh")


def parameters_gate(binary):
    """One interactive check of $pipestatus alongside job parameters."""
    with tempfile.TemporaryDirectory(prefix="zshblood-inter-params-") as tmp:
        home, work = make_dirs(tmp, "home", "work")
        s = PtySession([binary, "-f"], work, base_env(home))
        try:
            s.read_until(b"ZBT> ")
            s.sync_command(b"false | true", b"ZBT> ")
            s.command(
                b"print -r -- PS=$pipestatus[1],$pipestatus[2],$?\r",
                b"\r\nPS=1,0,0\r\n",
                b"ZBT> ",
            )
            s.sync_command(b"sleep 30 &", b"ZBT> ")
            cap = s.command(b"print -r -- JOB=$jobstates[1] PID=$!\r", b"JOB=running", b"ZBT> ")
            assert b"PID=" in cap, cap[-400:]
            s.sync_command(b"kill $!", b"ZBT> ")
            s.clear()
            s.send(b"exit\r")
            try:
                s.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            print("PASS interactive $pipestatus and $jobstates/$! smoke")
        finally:
            s.close()


def main():
    binary = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "out" / "zsh-blood")
    binary = os.path.abspath(binary)
    if not os.access(binary, os.X_OK):
        print(f"binary not executable: {binary}", file=sys.stderr)
        return 2
    lineedit_gate(binary)
    history_expand_gate(binary)
    prompt_and_startup_gate(binary)
    parameters_gate(binary)
    print("pty_interactive: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
