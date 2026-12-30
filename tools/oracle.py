#!/usr/bin/env python3
"""Differential test runner for zsh-blood against system zsh 5.9.3.

Runs each corpus script (tests/corpus/**/*.sh) in a fresh directory with the
reference zsh and the candidate shell, comparing stdout, stderr, exit status
and the resulting filesystem tree.

Usage:
    python3 tools/oracle.py --shell out/zsh-blood [--quick] [--json report.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "tests" / "corpus"
DEFAULT_ORACLE = "zsh"


def clean_env(home: Path) -> dict[str, str]:
    return {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(home),
        "TMPDIR": str(home),
        "LC_ALL": "C",
        "LANG": "C",
        "TZ": "UTC",
        "TERM": "dumb",
    }


def snapshot(root: Path) -> list[dict[str, object]]:
    entries: list[dict[str, object]] = []
    for p in sorted(root.rglob("*")):
        rel = str(p.relative_to(root))
        if p.is_symlink():
            entries.append({"path": rel, "type": "symlink", "target": os.readlink(p)})
        elif p.is_dir():
            entries.append({"path": rel, "type": "dir"})
        else:
            data = p.read_bytes()
            entries.append({
                "path": rel,
                "type": "file",
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            })
    return entries


def run_one(shell: str, script: Path, timeout: float) -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="zshblood-oracle-") as td:
        work = Path(td) / "work"
        home = Path(td) / "home"
        work.mkdir()
        home.mkdir()
        shutil.copy2(script, work / "case.sh")
        cmd = [shell, "-f", str(work / "case.sh")]
        try:
            proc = subprocess.run(
                cmd,
                cwd=work,
                env=clean_env(home),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout,
            )
            code = proc.returncode
            out = proc.stdout
            err = proc.stderr
            timed_out = False
        except subprocess.TimeoutExpired as exc:
            code = -9
            out = exc.stdout or b""
            err = exc.stderr or b""
            timed_out = True
        return {
            "exit": code,
            "stdout": out.hex(),
            "stderr": err.hex(),
            "files": snapshot(work),
            "timed_out": timed_out,
        }


def diff_fields(a: dict[str, object], b: dict[str, object]) -> list[str]:
    fields = []
    for key in ("exit", "stdout", "stderr", "files", "timed_out"):
        if a.get(key) != b.get(key):
            fields.append(key)
    return fields


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--shell", default=str(ROOT / "out" / "zsh-blood"))
    ap.add_argument("--oracle", default=DEFAULT_ORACLE)
    ap.add_argument("--quick", action="store_true", help="run a deterministic subset")
    ap.add_argument("--filter", default="", help="substring filter on case path")
    ap.add_argument("--timeout", type=float, default=5.0)
    ap.add_argument("--json", default="")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    shell_path = str(Path(args.shell).resolve())
    oracle_path = shutil.which(args.oracle) or args.oracle
    cases = sorted(CORPUS.rglob("*.sh"))
    if args.filter:
        cases = [c for c in cases if args.filter in str(c.relative_to(CORPUS))]
    if args.quick and len(cases) > 20:
        cases = cases[:: max(1, len(cases) // 20)]

    if not cases:
        print("oracle: no cases found under tests/corpus", file=sys.stderr)
        return 2

    results = []
    passed = failed = skipped = 0
    for case in cases:
        rel = str(case.relative_to(CORPUS))
        ref = run_one(oracle_path, case, args.timeout)
        cand = run_one(shell_path, case, args.timeout)
        fields = diff_fields(ref, cand)
        ok = not fields
        if ok:
            passed += 1
        else:
            failed += 1
        results.append({"case": rel, "ok": ok, "diff": fields, "reference": ref, "candidate": cand})
        status = "PASS" if ok else "FAIL"
        print(f"{status} {rel}" + ("" if ok else f" [{', '.join(fields)}]"))
        if not ok and args.verbose:
            print(f"  oracle exit={ref['exit']} stdout={bytes.fromhex(str(ref['stdout'])).decode('utf-8', 'backslashreplace')!r}")
            print(f"  cand   exit={cand['exit']} stdout={bytes.fromhex(str(cand['stdout'])).decode('utf-8', 'backslashreplace')!r}")

    print(f"oracle: passed={passed} failed={failed} skipped={skipped} total={len(cases)}")
    report = {
        "oracle": args.oracle,
        "shell": args.shell,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "total": len(cases),
        "results": results,
    }
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2) + "\n")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
