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


STARTUP_FILES = [
    (".zshenv", "zshenv"),
    (".zprofile", "zprofile"),
    (".zshrc", "zshrc"),
    (".zlogin", "zlogin"),
    (".zlogout", "zlogout"),
]


def startup_env(home, zdot):
    return {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": home,
        "ZDOTDIR": zdot,
        "USER": "alice",
        "HOST": "box",
        "PS1": "[%n@%m %~ %# %?] ",
        "TERM": "xterm",
        "LC_ALL": "C",
        "LANG": "C",
        "TZ": "UTC",
    }


def write_startup_fixture(zdot_dir, log_path):
    os.makedirs(zdot_dir, exist_ok=True)
    for name, marker in STARTUP_FILES:
        with open(os.path.join(zdot_dir, name), "w", encoding="utf-8") as f:
            f.write(f"print -r -- {marker} >> '{log_path}'\n")


def clear_log(log_path):
    if os.path.exists(log_path):
        os.unlink(log_path)


def read_log(log_path):
    if not os.path.exists(log_path):
        return ""
    return Path(log_path).read_text(encoding="utf-8")


def run_startup_case(shell, argv, env, cwd, log_path, stdin_bytes=b""):
    clear_log(log_path)
    r = subprocess.run(
        [shell, *argv],
        cwd=cwd,
        env=env,
        input=stdin_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=10,
    )
    return r.returncode, r.stdout, r.stderr, read_log(log_path)


def run_sh_case(shell, argv0, argv, env, cwd, log_path, stdin_bytes=b""):
    clear_log(log_path)
    r = subprocess.run(
        [argv0, *argv],
        executable=shell,
        cwd=cwd,
        env=env,
        input=stdin_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=10,
    )
    return r.returncode, r.stdout, r.stderr, read_log(log_path)


def sh_startup_gate(binary):
    """Isolated sh/ksh emulation startup checks (user HOME + $ENV fixtures).

    Global /etc/profile is host-owned and cannot be replaced without root; its
    candidate/reference comparison is covered by the login cases, while stderr
    there is not compared (the host profile may contain syntax the candidate
    parser warns about). All user-file and ENV branches use temp fixtures only.
    """
    reference = "/usr/bin/zsh"
    with tempfile.TemporaryDirectory(prefix="zshblood-sh-startup-") as tmp:
        home = os.path.join(tmp, "home")
        zdot = os.path.join(tmp, "zdot")
        work = os.path.join(tmp, "work")
        os.mkdir(home)
        os.mkdir(zdot)
        os.mkdir(work)
        log = os.path.join(tmp, "sh-startup.log")

        def write(path, text):
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)

        def marker(path, name):
            write(path, f"print -r -- {name} >> '{log}'\n")

        marker(os.path.join(home, ".profile"), "home-profile")
        marker(os.path.join(home, ".zlogout"), "home-zlogout")
        marker(os.path.join(home, ".zshenv"), "home-decoy-zshenv")
        marker(os.path.join(home, ".zshrc"), "home-decoy-zshrc")
        write(
            os.path.join(home, "envfile"),
            f"print -r -- envfile >> '{log}'\nENVVAR=1\n",
        )
        marker(os.path.join(zdot, ".profile"), "zdot-decoy-profile")
        marker(os.path.join(zdot, ".zlogout"), "zdot-decoy-zlogout")
        marker(os.path.join(zdot, ".zshenv"), "zdot-decoy-zshenv")

        base = startup_env(home, zdot)
        probe = (
            'echo "0=$0 zname=$ZSH_NAME flags=$- profile=${PROFILE:-none} '
            'envvar=${ENVVAR:-none}"'
        )

        def with_env(**extra):
            env = dict(base)
            env.update(extra)
            return env

        login_probe = (
            'echo "0=$0 zname=$ZSH_NAME flags=$-"; '
            "[[ -o glob ]] && echo glob-on || echo glob-off; "
            "[[ -o rcs ]] && echo rcs-on || echo rcs-off"
        )

        cases = [
            # (name, argv0, argv, env, expected_rc, expected_stdout, expected_log, compare_stderr)
            ("argv0 sh -c", "sh", ["-c", probe], with_env(), 0,
             b"0=sh zname=sh flags= profile=none envvar=none\n", "", True),
            ("argv0 ksh -c", "ksh", ["-c", probe], with_env(), 0,
             b"0=ksh zname=ksh flags= profile=none envvar=none\n", "", True),
            ("argv0 -sh login", "-sh", ["-c", probe], with_env(), 0,
             b"0=-sh zname=sh flags=l profile=none envvar=none\n",
             "home-profile\n", False),
            ("argv0 ksh login", "ksh", ["-l", "-c", probe], with_env(), 0,
             b"0=ksh zname=ksh flags=l profile=none envvar=none\n",
             "home-profile\n", False),
            ("--emulate sh login", "zsh", ["--emulate", "sh", "-l", "-c", probe], with_env(), 0,
             b"0=zsh zname=zsh flags=l profile=none envvar=none\n",
             "home-profile\n", False),
            ("--emulate ksh login", "zsh", ["--emulate", "ksh", "-l", "-c", probe], with_env(), 0,
             b"0=zsh zname=zsh flags=l profile=none envvar=none\n",
             "home-profile\n", False),
            ("sh -l -f uses Bourne letters", "sh", ["-l", "-f", "-c", login_probe], with_env(), 0,
             b"0=sh zname=sh flags=fl\nglob-off\nrcs-on\n",
             "home-profile\n", False),
            ("sh login noninteractive ignores ENV", "sh", ["-l", "-c", probe],
             with_env(ENV="$HOME/envfile"), 0,
             b"0=sh zname=sh flags=l profile=none envvar=none\n",
             "home-profile\n", False),
            ("sh -d rejected", "sh", ["-d", "-c", "echo hi"], with_env(), 1,
             b"", "", True),
            ("-sh -d rejected", "-sh", ["-d", "-c", "echo hi"], with_env(), 1,
             b"", "", True),
            ("--emulate sh -d rejected", "zsh", ["--emulate", "sh", "-d", "-c", "echo hi"],
             with_env(), 1, b"", "", True),
            ("sh interactive ENV dollar", "sh", ["-i", "-c", probe],
             with_env(ENV="$HOME/envfile"), 0,
             b"0=sh zname=sh flags=i profile=none envvar=1\n", "envfile\n", True),
            ("sh interactive ENV braced", "sh", ["-i", "-c", probe],
             with_env(ENV="${HOME}/envfile"), 0,
             b"0=sh zname=sh flags=i profile=none envvar=1\n", "envfile\n", True),
            ("sh interactive ENV cmdsub", "sh", ["-i", "-c", probe],
             with_env(ENV="$(echo $HOME/envfile)"), 0,
             b"0=sh zname=sh flags=i profile=none envvar=1\n", "envfile\n", True),
            ("sh interactive ENV tilde literal", "sh", ["-i", "-c", probe],
             with_env(ENV="~/envfile"), 0,
             b"0=sh zname=sh flags=i profile=none envvar=none\n", "", True),
            ("sh interactive ENV glob literal", "sh", ["-i", "-c", probe],
             with_env(ENV="$HOME/env*"), 0,
             b"0=sh zname=sh flags=i profile=none envvar=none\n", "", True),
            ("-sh login interactive profile+ENV+logout", "-sh",
             ["-l", "-i", "-c", probe], with_env(ENV="$HOME/envfile"), 0,
             b"0=-sh zname=sh flags=il profile=none envvar=1\n",
             "home-profile\nenvfile\nhome-zlogout\n", False),
            ("--emulate sh login interactive", "zsh",
             ["--emulate", "sh", "-l", "-i", "-c", probe],
             with_env(ENV="$HOME/envfile"), 0,
             b"0=zsh zname=zsh flags=il profile=none envvar=1\n",
             "home-profile\nenvfile\nhome-zlogout\n", False),
        ]

        err_cases = {
            "sh -d rejected": b"sh: bad option: -d\n",
            "-sh -d rejected": b"-sh: bad option: -d\n",
            "--emulate sh -d rejected": b"zsh: bad option: -d\n",
        }

        for name, argv0, argv, env, expected_rc, expected_out, expected_log, compare_stderr in cases:
            cand = run_sh_case(binary, argv0, argv, env, work, log)
            assert cand[0] == expected_rc, (name, cand)
            assert cand[1] == expected_out, (name, cand)
            assert cand[3] == expected_log, (name, cand)
            if name in err_cases:
                assert cand[2] == err_cases[name], (name, cand)
            if os.path.exists(reference):
                ref = run_sh_case(reference, argv0, argv, env, work, log)
                assert ref[0] == expected_rc, ("zsh", name, ref)
                assert ref[1] == expected_out, ("zsh", name, ref)
                assert ref[3] == expected_log, ("zsh", name, ref)
                if compare_stderr:
                    assert ref[2] == cand[2], ("zsh", name, ref, cand)
        print("PASS sh/ksh emulation startup matches /usr/bin/zsh (argv0/-sh/--emulate, .profile, $ENV, -f/-d)")


def startup_gate(binary):
    reference = "/usr/bin/zsh"
    with tempfile.TemporaryDirectory(prefix="zshblood-startup-") as tmp:
        home = os.path.join(tmp, "home")
        zdot = os.path.join(tmp, "zdot")
        work = os.path.join(tmp, "work")
        os.mkdir(home)
        os.mkdir(work)
        log = os.path.join(tmp, "startup.log")
        write_startup_fixture(zdot, log)
        # A decoy HOME startup file must not be read when ZDOTDIR is set.
        with open(os.path.join(home, ".zshenv"), "w", encoding="utf-8") as f:
            f.write(f"print -r -- home-decoy >> '{log}'\n")
        script = os.path.join(work, "script.zsh")
        with open(script, "w", encoding="utf-8") as f:
            f.write("echo SCRIPT\n")
        env = startup_env(home, zdot)

        cases = [
            (["-d", "-c", "echo CMD"], b"", "zshenv\n", b"CMD\n", 0),
            (["--no-globalrcs", "-c", "echo CMD"], b"", "zshenv\n", b"CMD\n", 0),
            (["-d", "-l", "-c", "echo CMD"], b"", "zshenv\nzprofile\nzlogin\n", b"CMD\n", 0),
            (["--login", "-d", "-c", "echo CMD"], b"", "zshenv\nzprofile\nzlogin\n", b"CMD\n", 0),
            (["-d", "-lic", "echo CMD"], b"", "zshenv\nzprofile\nzshrc\nzlogin\nzlogout\n", b"CMD\n", 0),
            (["-d", "-l", "-c", "echo $-"], b"", "zshenv\nzprofile\nzlogin\n", b"569Xdl\n", 0),
            (["-f", "-d", "-l", "-c", "echo CMD"], b"", "", b"CMD\n", 0),
            (["-d", "-n", "-l", "-c", "echo CMD"], b"", "", b"", 0),
            (["-d", "--noexec", "-l", "-c", "echo CMD"], b"", "", b"", 0),
            (["-d", "-n", "-c", "echo $("], b"", "", b"", 1),
            (["-d", "-l", script], b"", "zshenv\nzprofile\nzlogin\n", b"SCRIPT\n", 0),
            (["-d", "-l", "-s"], b"echo PIPE\n", "zshenv\nzprofile\nzlogin\n", b"PIPE\n", 0),
        ]
        for argv, stdin_bytes, expected_log, expected_out, expected_rc in cases:
            cand = run_startup_case(binary, argv, env, work, log, stdin_bytes)
            assert cand[0] == expected_rc, (argv, cand)
            assert cand[1] == expected_out, (argv, cand)
            assert cand[3] == expected_log, (argv, cand)
            if os.path.exists(reference):
                ref = run_startup_case(reference, argv, env, work, log, stdin_bytes)
                assert ref[0] == expected_rc, ("zsh", argv, ref)
                assert ref[1] == expected_out, ("zsh", argv, ref)
                assert ref[3] == expected_log, ("zsh", argv, ref)
        print("PASS startup order/options match /usr/bin/zsh (-l/-d/-f/-n/--noexec)")

        # argv0 beginning with '-' is a login shell and becomes $0.
        clear_log(log)
        r = subprocess.run(
            ["-zsh", "-d", "-c", "echo $0 $-"],
            executable=binary,
            cwd=work,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10,
        )
        assert r.returncode == 0 and r.stdout == b"-zsh 569Xdl\n", (r.returncode, r.stdout, r.stderr)
        assert read_log(log) == "zshenv\nzprofile\nzlogin\n", read_log(log)
        if os.path.exists(reference):
            r2 = subprocess.run(
                ["-zsh", "-d", "-c", "echo $0 $-"],
                executable=reference,
                cwd=work,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=10,
            )
            assert r2.returncode == 0 and r2.stdout == r.stdout, (r2.returncode, r2.stdout)
        print("PASS argv0 '-zsh' login shell and $0")

        # Missing global rc files are ignored gracefully even on a login shell.
        with tempfile.TemporaryDirectory(prefix="zshblood-startup-empty-") as empty:
            empty_env = startup_env(empty, empty)
            clear_log(log)
            r = subprocess.run(
                [binary, "-l", "-c", "echo GLOBAL_OK"],
                cwd=work,
                env=empty_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=10,
            )
            assert r.returncode == 0 and r.stdout == b"GLOBAL_OK\n", (r.returncode, r.stdout, r.stderr)
        print("PASS missing/global rc files handled gracefully")

        # Interactive login on a PTY sources zshenv/zprofile/zshrc/zlogin and
        # runs zlogout on exit.
        pty_env = startup_env(home, zdot)
        clear_log(log)
        s = PtySession([binary, "-d", "-l"], work, pty_env)
        try:
            s.read_until(PROMPT_0)
            assert read_log(log) == "zshenv\nzprofile\nzshrc\nzlogin\n", read_log(log)
            s.command(b"echo LOGINPTY\r", b"LOGINPTY\r\n")
            s.clear()
            s.send(b"exit\r")
            rc = s.proc.wait(timeout=5)
            assert rc == 0, f"expected login PTY exit 0, got {rc}"
            assert read_log(log) == "zshenv\nzprofile\nzshrc\nzlogin\nzlogout\n", read_log(log)
        finally:
            s.close()
        print("PASS login PTY startup + .zlogout on exit")

    sh_startup_gate(binary)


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
    startup_gate(binary)
    print("PTY SMOKE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
