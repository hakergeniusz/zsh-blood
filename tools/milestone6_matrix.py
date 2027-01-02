#!/usr/bin/env python3
"""Milestone 6 differential matrix: startup, emulation, locales, hardening.

Captures expected stdout/stderr/exit from the system oracle ``/usr/bin/zsh``
5.9.3 into ``tests/ztst_cases_milestone6/*.expected.json`` sidecars, then
validates a candidate shell byte-for-byte against them across the tested
locales, emulation modes and startup fixtures.

Subcommands
-----------
capture   run every case with the oracle and (re)write the sidecars
validate  run every case with --shell and compare to its sidecar
report    write docs/ztst/matrix-milestone6.{md,json}
all       capture -> validate(oracle) -> report

Stdlib only.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ztst_matrix as base  # noqa: E402

ROOT = base.ROOT
CASES_DIR = ROOT / "tests" / "ztst_cases_milestone6"
DOCS_DIR = ROOT / "docs" / "ztst"
DEFAULT_ORACLE = base.DEFAULT_ORACLE


@dataclass
class Case:
    case_id: str
    category: str
    description: str
    script: str
    locale: str = "C"
    argv: list[str] = field(default_factory=list)
    startup_files: dict[str, str] = field(default_factory=dict)
    extra_env: dict[str, str] = field(default_factory=dict)
    setup: str = ""


def _locale_cases() -> list[Case]:
    out: list[Case] = []
    scripts: list[tuple[str, str, str]] = [
        ("posix_alpha_lower", '[[ "ż" == [[:alpha:]] ]] && print Y || print N', "POSIX class alpha on U+017C"),
        ("posix_alpha_upper", '[[ "Ż" == [[:alpha:]] ]] && print Y || print N', "POSIX class alpha on U+017B"),
        ("posix_upper_latin_ext", '[[ "Ż" == [[:upper:]] ]] && print Y || print N', "POSIX class upper on U+017B"),
        ("posix_lower_latin_ext", '[[ "ż" == [[:lower:]] ]] && print Y || print N', "POSIX class lower on U+017C"),
        ("posix_upper_c_acute", '[[ "Ć" == [[:upper:]] ]] && print Y || print N', "POSIX class upper on U+0106"),
        ("posix_lower_c_acute", '[[ "ć" == [[:lower:]] ]] && print Y || print N', "POSIX class lower on U+0107"),
        ("posix_upper_agrave", '[[ "À" == [[:upper:]] ]] && print Y || print N', "POSIX class upper on U+00C0"),
        ("posix_lower_aacute", '[[ "á" == [[:lower:]] ]] && print Y || print N', "POSIX class lower on U+00E1"),
        ("posix_alpha_greek", '[[ "α" == [[:alpha:]] ]] && print Y || print N', "POSIX class alpha on Greek"),
        ("posix_upper_greek", '[[ "Α" == [[:upper:]] ]] && print Y || print N', "POSIX class upper on Greek"),
        ("posix_alpha_euro", '[[ "€" == [[:alpha:]] ]] && print Y || print N', "POSIX class alpha on currency sign"),
        ("posix_digit", '[[ "2" == [[:digit:]] ]] && print Y || print N', "POSIX class digit"),
        ("posix_upper_ascii", '[[ "a" == [[:upper:]] ]] && print Y || print N', "POSIX class upper on ASCII lower"),
        ("case_upper", 'case "Ż" in [[:upper:]]) print Y;; *) print N;; esac', "case POSIX upper class on U+017B"),
        ("scalar_len", 's="żółć"; print -r -- ${#s}', "scalar length under locale"),
        ("scalar_sub_one", 's="żółć"; print -r -- "${s[1]}"', "scalar subscript 1 under locale"),
        ("scalar_sub_two", 's="żółć"; print -r -- "${s[2]}"', "scalar subscript 2 under locale"),
        ("scalar_sub_range", 's="żółć"; print -r -- "${s[2,3]}"', "scalar subscript range under locale"),
        ("scalar_split_empty_ifs", 'IFS=""; s="żółć"; print -r -- ${(s::)s}', "split scalar into units under locale"),
        ("scalar_sub_assign", 's="żółć"; s[2]=X; print -r -- $s', "scalar subscript assignment under locale"),
        ("printf_width", 'printf "%2s|%-2s\\n" "ż" "a"', "printf %s padding width under locale"),
        ("ansi_small_u", r"print -r -- $'\u017C'", "ANSI-C \\u escape under locale"),
        ("ansi_big_u", r"print -r -- $'\U0000017C'", "ANSI-C \\U escape under locale"),
        ("ansi_x_byte", r"print -r -- $'\xFC'", "ANSI-C \\x byte escape"),
        ("ansi_meta", r"print -r -- $'\M-a'", "ANSI-C \\M- meta escape"),
        ("brace_ascii", 'print -r -- {a..c}', "ASCII brace range"),
        ("multibyte_option", 'print -r -- ${options[multibyte]}', "MULTIBYTE option under locale"),
    ]
    for loc in ("C", "POSIX", "C.UTF-8", "en_US.UTF-8", "pl_PL.UTF-8"):
        for tag, script, desc in scripts:
            out.append(Case(f"M01locale-{loc}-{tag}", "M01locale", f"[{loc}] {desc}", script, locale=loc))
    return out


def _emulation_cases() -> list[Case]:
    specs: list[tuple[str, str, str]] = [
        ("zsh", "emulate zsh; print -r -- ${options[sh_word_split]} ${options[multibyte]} $-", "native defaults"),
        ("sh", "emulate sh; print -r -- ${options[sh_word_split]} ${options[ksh_arrays]} ${options[multibyte]} $-", "sh defaults"),
        ("ksh", "emulate ksh; print -r -- ${options[sh_word_split]} ${options[ksh_arrays]} ${options[multibyte]} $-", "ksh defaults"),
        ("csh", "emulate csh; print -r -- ${options[csh_null_glob]} ${options[sh_word_split]} ${options[multibyte]} $-", "csh defaults"),
        ("sh_R", "emulate -R sh; print -r -- ${options[sh_word_split]} ${options[ksh_arrays]} $-", "emulate -R sh"),
        ("ksh_R", "emulate -R ksh; print -r -- ${options[ksh_arrays]} ${options[sh_word_split]} $-", "emulate -R ksh"),
        ("csh_R", "emulate -R csh; print -r -- ${options[csh_null_glob]} ${options[multibyte]} $-", "emulate -R csh"),
        ("sh_option_o", "emulate sh -o nolocaloptions; print -r -- ${options[local_options]} ${options[sh_word_split]} $-", "emulate -o"),
        ("sh_option_plus_o", "emulate sh +o shwordsplit; print -r -- ${options[sh_word_split]} $-", "emulate +o"),
        ("sh_c", "emulate sh -c 'print -r -- ${options[sh_word_split]} $-'; print -r -- ${options[sh_word_split]} $-", "emulate -c restores options"),
        ("csh_c", "emulate csh -c 'print -r -- ${options[csh_null_glob]}'; print -r -- ${options[csh_null_glob]}", "emulate csh -c restores"),
        ("mode_query", "emulate; emulate sh; emulate", "emulate prints current mode"),
        ("unknown_mode", "emulate nosuchmode", "invalid emulation mode error"),
        ("ksh_arrays", 'emulate ksh; a=(x y z); print -r -- ${a[0]} ${a[1]} ${#a}', "KSH_ARRAYS zero-based indexing"),
        ("sh_word_split", 'emulate sh; x="a b  c"; print -r -- ${x}', "SH_WORD_SPLIT expansion"),
        ("zsh_no_split", 'x="a b  c"; print -r -- ${x}', "native no word split"),
        ("options_assoc", 'print -r -- ${+options} ${(t)options} ${options[shwordsplit]}', "zsh/parameter options assoc"),
    ]
    out: list[Case] = []
    for tag, script, desc in specs:
        out.append(Case(f"M02emulation-{tag}", "M02emulation", desc, script))
    for mode in ("sh", "ksh", "csh"):
        for loc in ("C", "C.UTF-8"):
            out.append(Case(
                f"M02emulation-{mode}-{loc}-classes",
                "M02emulation",
                f"[{mode}/{loc}] POSIX classes after emulate",
                'emulate ' + mode + '; [[ "Ż" == [[:upper:]] ]] && print Y || print N',
                locale=loc,
            ))
    return out


def _startup_cases() -> list[Case]:
    files = {
        ".zshenv": 'print -r -- "user:zshenv:$-" >> "$ZB_LOG"',
        ".zprofile": 'print -r -- "user:zprofile:$-" >> "$ZB_LOG"',
        ".zshrc": 'print -r -- "user:zshrc:$-" >> "$ZB_LOG"',
        ".zlogin": 'print -r -- "user:zlogin:$-" >> "$ZB_LOG"',
        ".zlogout": 'print -r -- "user:zlogout:$-" >> "$ZB_LOG"',
        ".profile": 'print -r -- "user:profile:$-" >> "$ZB_LOG"',
    }
    out: list[Case] = []
    runs: list[tuple[str, list[str], str]] = [
        ("nonlogin", ["-c", "print -r -- main:$-"], "ZDOTDIR startup order (non-login)"),
        ("login", ["-l", "-c", "print -r -- main:$-"], "ZDOTDIR startup order (login)"),
        ("no_rcs", ["-f", "-c", "print -r -- main:$-"], "-f skips user rc files"),
        ("no_global", ["-d", "-c", "print -r -- main:$-"], "-d disables global rcs"),
        ("no_exec", ["-n", "-c", "print -r -- main:$-"], "-n does not source startup or run commands"),
        ("login_interactive", ["-l", "-i", "-c", "print -r -- main:$-"], "interactive login startup order"),
        ("emulate_sh_login", ["--emulate", "sh", "-l", "-c", "print -r -- main:$-"], "sh emulation login .profile"),
        ("emulate_ksh_env", ["--emulate", "ksh", "-c", "print -r -- main:$-"], "ksh emulation $ENV"),
        ("emulate_sh_d", ["--emulate", "sh", "-d", "-c", "print -r -- main:$-"], "sh emulation rejects -d"),
        ("rcs_off_in_env", ["-c", "unsetopt RCS; print -r -- main:$-"], "RCS unset after startup"),
    ]
    for tag, argv, desc in runs:
        out.append(Case(
            f"M03startup-{tag}", "M03startup", desc,
            "", argv=argv, startup_files=files,
            extra_env={"ZB_LOG": "$HOME/startup.log"},
        ))
    # startup file that disables RCS for subsequent files
    out.append(Case(
        "M03startup-rcs_disable_midchain", "M03startup",
        "unsetopt RCS in .zshenv stops .zshrc/.zlogin",
        "",
        argv=["-l", "-c", "print -r -- main"],
        startup_files={".zshenv": 'unsetopt RCS; print -r -- env >> "$ZB_LOG"', ".zshrc": 'print -r -- rc >> "$ZB_LOG"', ".zlogin": 'print -r -- login >> "$ZB_LOG"'},
        extra_env={"ZB_LOG": "$HOME/startup.log"},
    ))
    # precompiled .zwc startup file (compiled by zsh itself in the fixture)
    out.append(Case(
        "M03startup-zwc_zshenv", "M03startup",
        "precompiled .zshenv.zwc is used when newer than source",
        "",
        argv=["-c", "print -r -- main:$ZB_ZWC"],
        startup_files={".zshenv": 'ZB_ZWC=source; print -r -- from_source >> "$ZB_LOG"'},
        extra_env={"ZB_LOG": "$HOME/startup.log"},
        setup="zcompile_zshenv",
    ))
    return out


def _hardening_cases() -> list[Case]:
    specs: list[tuple[str, str, str]] = [
        ("readonly_for", 'readonly x=1; for x in 2 3; do :; done; print -r -- $x', "readonly loop variable fails"),
        ("readonly_select", 'readonly x=1; print 2 | select x in a b; do break; done; print -r -- $x', "readonly select variable fails"),
        ("readonly_direct", 'readonly x=1; x=2; print -r -- $x', "direct readonly assignment fails"),
        ("readonly_prefix", 'readonly x=1; x=2 print ok', "readonly prefix assignment fails"),
        ("readonly_typeset", 'readonly x=1; typeset x=2; print -r -- $x', "typeset cannot override readonly"),
        ("internal_hidden", 'print -r -- ${+__zshb_depth} ${+__zshb_cur_line} ${+__zshb_cap}', "internal state variables are hidden"),
        ("internal_not_exported", 'env | rg -c "^__zshb_" || print 0', "internal state is not exported"),
        ("bad_zwc_source", 'zmodload zsh/parameter; print -r -- ${+options}', "parameter module introspection"),
    ]
    return [Case(f"M04hardening-{tag}", "M04hardening", desc, script) for tag, script, desc in specs]


CASES: list[Case] = _locale_cases() + _emulation_cases() + _startup_cases() + _hardening_cases()


# ───────────────────────── runner ------------------------------------------

def _run(shell: str, case: Case, timeout: float) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="zb-m6-run-") as td:
        root = Path(td)
        work = root / "work"
        home = root / "home"
        tmp = root / "tmp"
        work.mkdir()
        home.mkdir()
        tmp.mkdir()
        env = base.clean_env(home, tmp, str(Path(shell).resolve()))
        # Pass a caller-provided LOCPATH through so hosts without a system
        # pl_PL.UTF-8 can still validate UTF-8 locales via a private
        # localedef tree (e.g. LOCPATH=/path/to/locales).
        if os.environ.get("LOCPATH"):
            env["LOCPATH"] = os.environ["LOCPATH"]
        env["LC_ALL"] = case.locale
        env["LANG"] = case.locale
        for k, v in case.extra_env.items():
            env[k] = v.replace("$HOME", str(home))
        argv = list(case.argv)
        if case.startup_files:
            for name, content in case.startup_files.items():
                (home / name).write_text(content, encoding="utf-8")
            if case.setup == "zcompile_zshenv":
                # Compile using the oracle so the .zwc format is authoritative.
                subprocess.run(
                    [DEFAULT_ORACLE, "-f", "-c", "zcompile ${ZDOTDIR}/.zshenv"],
                    env=env, cwd=str(work), capture_output=True, timeout=timeout,
                )
                # Make .zwc strictly newer than the source file.
                src = home / ".zshenv"
                zwc = home / ".zshenv.zwc"
                if zwc.is_file():
                    t = src.stat().st_mtime + 5
                    os.utime(zwc, (t, t))
        if case.script:
            script = work / "case.sh"
            script.write_text(case.script, encoding="utf-8")
            argv = ["-f", str(script)] + argv
        proc = subprocess.Popen(
            [shell] + argv,
            cwd=str(work), env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            out, err = proc.communicate(timeout=timeout)
            run = {"exit": proc.returncode, "stdout": out, "stderr": err, "timed_out": False}
        except subprocess.TimeoutExpired:
            base.kill_process_tree(proc.pid)
            try:
                out, err = proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, err = b"", b""
            run = {"exit": -9, "stdout": out or b"", "stderr": err or b"", "timed_out": True}
        log = home / "startup.log"
        run["startup_log"] = log.read_bytes() if log.is_file() else b""
        return run


TMP_PATH_RE = re.compile(rb"/tmp/(?:ai-agent/)?zb-m6-run-[^/\s]+/work")


def normalize(b: bytes, shell: str = DEFAULT_ORACLE) -> bytes:
    """Erase per-run temp directory names and shell argv0 paths from diagnostics."""
    return TMP_PATH_RE.sub(b"<WORK>", b).replace(shell.encode("utf-8"), b"<SHELL>")


def sidecar_path(case: Case) -> Path:
    return CASES_DIR / f"{case.case_id}.expected.json"


def script_path(case: Case) -> Path:
    return CASES_DIR / f"{case.case_id}.sh"


def capture(oracle: str, timeout: float) -> dict[str, Any]:
    CASES_DIR.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {}
    for case in CASES:
        run = _run(oracle, case, timeout)
        for key in ("stdout", "stderr", "startup_log"):
            run[key] = normalize(run[key], oracle)
        payload = {
            "schema": "zshblood-milestone6-case/1",
            "case_id": case.case_id,
            "category": case.category,
            "description": case.description,
            "locale": case.locale,
            "argv": case.argv,
            "script": case.script,
            "startup_files": case.startup_files,
            "setup": getattr(case, "setup", ""),
            "oracle": {
                "shell": oracle,
                "version": base.zsh_version(oracle),
                "exit": run["exit"],
                "timed_out": run["timed_out"],
                "stdout": run["stdout"].decode("utf-8", "replace"),
                "stderr": run["stderr"].decode("utf-8", "replace"),
                "startup_log": run["startup_log"].decode("utf-8", "replace"),
                "stdout_b64": base64.b64encode(run["stdout"]).decode("ascii"),
                "stderr_b64": base64.b64encode(run["stderr"]).decode("ascii"),
                "startup_log_b64": base64.b64encode(run["startup_log"]).decode("ascii"),
            },
        }
        sidecar_path(case).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        script_path(case).write_text(case.script, encoding="utf-8")
        results[case.case_id] = payload
    return results


def validate(shell: str, timeout: float, verbose: bool = False) -> dict[str, Any]:
    by_category: dict[str, dict[str, int]] = {}
    failures: list[dict[str, Any]] = []
    passed = 0
    for case in CASES:
        sp = sidecar_path(case)
        if not sp.is_file():
            failures.append({"case": case.case_id, "reason": "missing sidecar"})
            continue
        exp = json.loads(sp.read_text(encoding="utf-8"))["oracle"]
        run = _run(shell, case, timeout)
        diffs = []
        for key in ("exit", "stdout", "stderr", "startup_log"):
            got = run[key]
            want_b64 = exp.get(f"{key}_b64")
            if want_b64 is not None:
                want = base64.b64decode(want_b64)
            elif key == "exit":
                want = exp["exit"]
            else:
                want = exp[key].encode("utf-8")
            if key != "exit":
                got = normalize(got, shell)
                want = normalize(want, exp["shell"])
            if got != want:
                diffs.append(key)
        cat = by_category.setdefault(case.category, {"pass": 0, "fail": 0})
        if not diffs:
            passed += 1
            cat["pass"] += 1
            if verbose:
                print(f"PASS {case.case_id}")
        else:
            cat["fail"] += 1
            failures.append({
                "case": case.case_id,
                "category": case.category,
                "description": case.description,
                "diffs": diffs,
                "expected": {k: (exp[k] if k == "exit" else exp.get(k, "")) for k in diffs},
                "got": {k: (run[k].decode("utf-8", "replace") if isinstance(run[k], bytes) else run[k]) for k in diffs},
            })
            if verbose:
                print(f"FAIL {case.case_id} diffs={diffs}")
    return {"total": len(CASES), "passed": passed, "failed": len(failures),
            "by_category": by_category, "failures": failures}


def report(shell: str, result: dict[str, Any]) -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    (DOCS_DIR / "matrix-milestone6.json").write_text(
        json.dumps({"shell": shell, **result}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    lines = [
        "# Milestone 6 differential matrix",
        "",
        f"Shell: `{shell}`",
        f"Total: **{result['passed']}/{result['total']}** pass, {result['failed']} fail",
        "",
        "| Category | Pass | Fail |",
        "| --- | ---: | ---: |",
    ]
    for cat, counts in sorted(result["by_category"].items()):
        lines.append(f"| {cat} | {counts['pass']} | {counts['fail']} |")
    if result["failures"]:
        lines += ["", "## Failures", ""]
        for f in result["failures"]:
            lines.append(f"- `{f['case']}`: {f.get('diffs')} ({f.get('description', '')})")
    (DOCS_DIR / "matrix-milestone6.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("capture", "validate", "report", "all"):
        p = sub.add_parser(name)
        p.add_argument("--shell", default=str(ROOT / "out" / "zsh-blood"))
        p.add_argument("--oracle", default=DEFAULT_ORACLE)
        p.add_argument("--timeout", type=float, default=5.0)
        p.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    if args.cmd in ("capture", "all"):
        caps = capture(args.oracle, args.timeout)
        print(f"capture: {len(caps)} oracle sidecars from {args.oracle}")
        if args.cmd == "capture":
            val = validate(args.oracle, args.timeout)
            print(f"validate: {val['passed']}/{val['total']} pass, {val['failed']} fail")
            return 0 if val["failed"] == 0 else 1
    if args.cmd in ("validate", "all"):
        val = validate(args.shell, args.timeout, args.verbose)
        print(f"validate: {val['passed']}/{val['total']} pass, {val['failed']} fail")
        for cat, counts in sorted(val["by_category"].items()):
            print(f"  {cat}: {counts['pass']}/{counts['pass'] + counts['fail']} pass ({counts['fail']} fail)")
        if args.cmd == "all":
            report(args.shell, val)
        return 0 if val["failed"] == 0 else 1
    if args.cmd == "report":
        val = validate(args.shell, args.timeout)
        report(args.shell, val)
        print(f"report: {val['passed']}/{val['total']} pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
