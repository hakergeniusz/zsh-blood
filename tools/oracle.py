#!/usr/bin/env python3
"""Differential test runner for zsh-blood against system zsh 5.9.3.

Each corpus case is a ``tests/corpus/**/*.sh`` script.  The runner executes
it twice in fresh, isolated sandboxes: once with the reference zsh and once
with the candidate shell, then compares:

* exit status,
* stdout bytes (after deterministic path normalisation),
* stderr bytes (same normalisation),
* the resulting filesystem tree (names, types, sizes, content hashes),
* timeout / signal state.

Determinism rules
-----------------
* Clean environment: fixed ``PATH``/``HOME``/``TMPDIR``/``LC_ALL=C``/``TZ=UTC``.
* ``zsh -f`` semantics (no user startup files); ``ZDOTDIR`` points at the
  sandbox home.
* Every run gets its own temporary ``work/`` and ``home/`` directory.
* The only normalisation is the unavoidable sandbox path: occurrences of the
  per-run temporary directory in output and in generated files are replaced
  with stable tokens (``<WORK>``, ``<HOME>``, ``<SANDBOX>``).  Every
  normalisation is listed in the JSON report.

Extras
------
* Fixture directory ``<case>.d/``: if a directory with that name exists next
  to a case, its contents are copied into the sandbox work directory before
  the script runs (so scripts can ``. helper.sh`` or read data files).
* Sidecar metadata ``<case>.json`` (same basename as the script):
  ``{"args": [...], "stdin": "...", "env": {"K": "V"}}``.
* ``tests/corpus/exclusions.json`` documents known-unsupported /
  nondeterministic cases.  Excluded cases are still run and measured by
  default, but their failure does not make the gate exit non-zero;
  ``--skip-excluded`` skips them entirely, ``--strict`` counts every failure.

Usage
-----
    python3 tools/oracle.py --shell out/zsh-blood [--quick] [--json r.json]
    python3 tools/oracle.py --shell /usr/bin/zsh --oracle /usr/bin/zsh
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "tests" / "corpus"
EXCLUSIONS_PATH = CORPUS / "exclusions.json"
DEFAULT_ORACLE = "zsh"

NORMALISATIONS = [
    "per-run sandbox work dir replaced with <WORK>",
    "per-run sandbox home dir replaced with <HOME>",
    "per-run temp root replaced with <SANDBOX>",
]

# Cap embedded output in JSON reports so a runaway script cannot produce a
# gigabyte report.  Full output is still compared byte-for-byte.
REPORT_OUTPUT_CAP = 16_000


# ───────────────────────── exclusions / metadata ────────────────────────

def load_exclusions() -> list[dict[str, str]]:
    """Return exclusion rules from tests/corpus/exclusions.json."""
    if not EXCLUSIONS_PATH.is_file():
        return []
    try:
        data = json.loads(EXCLUSIONS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"oracle: warning: cannot parse {EXCLUSIONS_PATH}: {exc}",
              file=sys.stderr)
        return []
    rules = data.get("exclusions", []) if isinstance(data, dict) else []
    out: list[dict[str, str]] = []
    for rule in rules:
        if isinstance(rule, dict) and rule.get("case"):
            out.append({
                "case": str(rule["case"]),
                "reason": str(rule.get("reason", "")),
            })
    return out


def match_exclusion(rel: str, rules: list[dict[str, str]]) -> dict[str, str] | None:
    """Return the first exclusion rule matching rel path or basename."""
    base = rel.rsplit("/", 1)[-1]
    for rule in rules:
        pat = rule["case"]
        if pat == rel or pat == base or fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(base, pat):
            return rule
    return None


def load_metadata(case: Path) -> dict[str, Any]:
    """Load optional <case-without-.sh>.json sidecar."""
    meta_path = case.with_suffix(".json")
    if not meta_path.is_file():
        return {}
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


# ───────────────────────── sandbox execution ────────────────────────────

def clean_env(home: Path, extra_env: dict[str, str] | None = None) -> dict[str, str]:
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(home),
        "ZDOTDIR": str(home),
        "TMPDIR": str(home),
        "LC_ALL": "C",
        "LANG": "C",
        "TZ": "UTC",
        "TERM": "dumb",
    }
    if extra_env:
        env.update({str(k): str(v) for k, v in extra_env.items()})
    return env


def copy_fixtures(case: Path, work: Path) -> list[str]:
    """Copy <case>.d/ contents into the work dir. Returns copied rel paths."""
    fixture_dir = Path(str(case) + ".d")
    copied: list[str] = []
    if not fixture_dir.is_dir():
        return copied
    for src in sorted(fixture_dir.rglob("*")):
        rel = src.relative_to(fixture_dir)
        dst = work / rel
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
        elif src.is_symlink():
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists() or dst.is_symlink():
                dst.unlink()
            os.symlink(os.readlink(src), dst)
            copied.append(str(rel))
        elif src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            copied.append(str(rel))
    return copied


def normalise_bytes(data: bytes, work: Path, home: Path, root: Path) -> bytes:
    """Replace per-run sandbox paths with stable tokens (longest first)."""
    for path, token in (
        (str(work).encode(), b"<WORK>"),
        (str(home).encode(), b"<HOME>"),
        (str(root).encode(), b"<SANDBOX>"),
    ):
        if path:
            data = data.replace(path, token)
    return data


def snapshot(root: Path, work: Path, home: Path, sandbox_root: Path) -> list[dict[str, Any]]:
    """Snapshot the work tree, excluding the harness's own case.sh.

    File contents are path-normalised before hashing so sandbox paths inside
    generated files do not create false differences.
    """
    entries: list[dict[str, Any]] = []
    for p in sorted(root.rglob("*")):
        rel = str(p.relative_to(root))
        if rel == "case.sh":
            continue
        if p.is_symlink():
            target = os.readlink(p)
            target_norm = normalise_bytes(target.encode(), work, home, sandbox_root).decode("utf-8", "replace")
            entries.append({"path": rel, "type": "symlink", "target": target_norm})
        elif p.is_dir():
            entries.append({"path": rel, "type": "dir"})
        elif p.is_file():
            raw = p.read_bytes()
            norm = normalise_bytes(raw, work, home, sandbox_root)
            entries.append({
                "path": rel,
                "type": "file",
                "size": len(norm),
                "sha256": hashlib.sha256(norm).hexdigest(),
            })
    return entries


def run_one(shell: str, case: Path, timeout: float,
            metadata: dict[str, Any]) -> dict[str, Any]:
    """Execute one case with `shell -f case.sh` in a fresh sandbox."""
    with tempfile.TemporaryDirectory(prefix="zshblood-oracle-") as td:
        sandbox_root = Path(td)
        work = sandbox_root / "work"
        home = sandbox_root / "home"
        script_dir = sandbox_root / "script"
        work.mkdir()
        home.mkdir()
        script_dir.mkdir()

        # Keep the script OUTSIDE the cwd (work/) so glob patterns such as
        # `echo *` see only files the case itself creates.
        script_bytes = case.read_bytes()
        script_path = script_dir / "case.sh"
        script_path.write_bytes(script_bytes)
        fixtures = copy_fixtures(case, work)

        args = [str(a) for a in metadata.get("args", [])]
        stdin_text = metadata.get("stdin")
        stdin_bytes = stdin_text.encode("utf-8") if isinstance(stdin_text, str) else None
        extra_env = metadata.get("env") if isinstance(metadata.get("env"), dict) else None

        cmd = [shell, "-f", str(script_path), *args]
        timed_out = False
        try:
            proc = subprocess.run(
                cmd,
                cwd=work,
                env=clean_env(home, extra_env),
                input=stdin_bytes,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout,
            )
            code = proc.returncode
            out_raw = proc.stdout
            err_raw = proc.stderr
        except subprocess.TimeoutExpired as exc:
            code = -9
            out_raw = exc.stdout or b""
            err_raw = exc.stderr or b""
            timed_out = True

        out = normalise_bytes(out_raw, work, home, sandbox_root)
        err = normalise_bytes(err_raw, work, home, sandbox_root)
        files = snapshot(work, work, home, sandbox_root)

        return {
            "exit": code,
            "stdout": out,
            "stderr": err,
            "files": files,
            "timed_out": timed_out,
            "fixtures": fixtures,
        }


# ───────────────────────── comparison / reporting ──────────────────────

def first_diff_line(a: bytes, b: bytes) -> dict[str, Any] | None:
    if a == b:
        return None
    la = a.decode("utf-8", "replace").splitlines()
    lb = b.decode("utf-8", "replace").splitlines()
    for i in range(max(len(la), len(lb))):
        xa = la[i] if i < len(la) else "<missing>"
        xb = lb[i] if i < len(lb) else "<missing>"
        if xa != xb:
            return {"line": i + 1, "reference": xa[:300], "candidate": xb[:300]}
    return {"line": 0, "reference": "", "candidate": ""}


def file_diff(ref_files: list[dict[str, Any]],
              cand_files: list[dict[str, Any]]) -> dict[str, list[str]]:
    def index(files: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        return {str(f["path"]): f for f in files}

    ra, ca = index(ref_files), index(cand_files)
    added = sorted(set(ca) - set(ra))
    removed = sorted(set(ra) - set(ca))
    changed: list[str] = []
    for path in sorted(set(ra) & set(ca)):
        if ra[path] != ca[path]:
            changed.append(path)
    return {"added": added, "removed": removed, "changed": changed}


def diff_fields(ref: dict[str, Any], cand: dict[str, Any]) -> list[str]:
    fields: list[str] = []
    if ref["exit"] != cand["exit"]:
        fields.append("exit")
    if ref["stdout"] != cand["stdout"]:
        fields.append("stdout")
    if ref["stderr"] != cand["stderr"]:
        fields.append("stderr")
    if ref["files"] != cand["files"]:
        fields.append("files")
    if ref["timed_out"] != cand["timed_out"]:
        fields.append("timeout")
    return fields


def cap_text(data: bytes) -> str:
    text = data.decode("utf-8", "replace")
    if len(text) > REPORT_OUTPUT_CAP:
        return text[:REPORT_OUTPUT_CAP] + f"\n... <truncated {len(text) - REPORT_OUTPUT_CAP} chars>"
    return text


def zsh_version(oracle_path: str) -> str:
    try:
        proc = subprocess.run([oracle_path, "--version"], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=5)
        return proc.stdout.decode("utf-8", "replace").strip().splitlines()[0]
    except (OSError, subprocess.SubprocessError):
        return "unknown"


# ───────────────────────── case selection ──────────────────────────────

def select_cases(args: argparse.Namespace) -> list[Path]:
    cases = sorted(p for p in CORPUS.rglob("*.sh") if p.is_file()
                   # Fixture trees (<case>.d/) are data, not standalone cases.
                   and not any(part.endswith(".d") for part in p.relative_to(CORPUS).parts[:-1]))
    if args.filter:
        cases = [c for c in cases if args.filter in str(c.relative_to(CORPUS))]
    if args.quick and len(cases) > 24:
        step = len(cases) / 24.0
        picked: list[Path] = []
        seen: set[Path] = set()
        for i in range(24):
            idx = min(len(cases) - 1, int(i * step))
            if cases[idx] not in seen:
                picked.append(cases[idx])
                seen.add(cases[idx])
        cases = picked
    return cases


# ───────────────────────── main ────────────────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shell", default=str(ROOT / "out" / "zsh-blood"),
                    help="candidate shell (default: out/zsh-blood)")
    ap.add_argument("--oracle", default=DEFAULT_ORACLE,
                    help="reference shell (default: zsh from PATH)")
    ap.add_argument("--quick", action="store_true",
                    help="run a deterministic spread of ~24 cases")
    ap.add_argument("--filter", default="", help="substring filter on relative case path")
    ap.add_argument("--timeout", type=float, default=5.0,
                    help="per-shell-run timeout seconds (default 5)")
    ap.add_argument("--json", default="", help="write full JSON report to this path")
    ap.add_argument("--verbose", action="store_true",
                    help="print output snippets for failing cases")
    ap.add_argument("--skip-excluded", action="store_true",
                    help="do not run cases listed in exclusions.json")
    ap.add_argument("--strict", action="store_true",
                    help="excluded-case failures also make the gate fail")
    ap.add_argument("--list-fixtures", action="store_true",
                    help="list cases that have <case>.d fixture directories and exit")
    args = ap.parse_args()

    shell_path = str(Path(args.shell).expanduser().resolve())
    oracle_path = shutil.which(args.oracle) or args.oracle

    if not Path(shell_path).is_file():
        print(f"oracle: candidate shell not found: {shell_path}", file=sys.stderr)
        print("oracle: build it or pass --shell /path/to/zsh", file=sys.stderr)
        return 2
    if not Path(oracle_path).is_file():
        print(f"oracle: reference shell not found: {oracle_path}", file=sys.stderr)
        return 2

    rules = load_exclusions()
    cases = select_cases(args)
    if not cases:
        print("oracle: no cases found under tests/corpus", file=sys.stderr)
        return 2

    if args.list_fixtures:
        for case in cases:
            fd = Path(str(case) + ".d")
            if fd.is_dir():
                print(f"  {case.relative_to(CORPUS)} -> {fd}")
        return 0

    results: list[dict[str, Any]] = []
    passed = failed = skipped = excluded_count = 0
    gate_failed = 0

    for case in cases:
        rel = str(case.relative_to(CORPUS))
        exclusion = match_exclusion(rel, rules)
        metadata = load_metadata(case)
        if exclusion:
            excluded_count += 1

        if exclusion and args.skip_excluded:
            skipped += 1
            results.append({
                "case": rel, "status": "skip", "excluded": True,
                "exclusion_reason": exclusion["reason"],
            })
            print(f"SKIP {rel} ({exclusion['reason']})")
            continue

        ref = run_one(oracle_path, case, args.timeout, metadata)
        cand = run_one(shell_path, case, args.timeout, metadata)
        fields = diff_fields(ref, cand)
        ok = not fields

        if ok:
            passed += 1
            status = "pass"
            print(f"PASS {rel}")
        else:
            failed += 1
            status = "fail"
            if not exclusion or args.strict:
                gate_failed += 1
            tag = " (excluded)" if exclusion else ""
            print(f"FAIL{tag} [{','.join(fields)}] {rel}")
            if args.verbose:
                if "stdout" in fields:
                    d = first_diff_line(ref["stdout"], cand["stdout"])
                    if d:
                        print(f"  stdout first diff line {d['line']}:")
                        print(f"    ref: {d['reference']!r}")
                        print(f"    cand:{d['candidate']!r}")
                if "stderr" in fields:
                    d = first_diff_line(ref["stderr"], cand["stderr"])
                    if d:
                        print(f"  stderr first diff line {d['line']}:")
                        print(f"    ref: {d['reference']!r}")
                        print(f"    cand:{d['candidate']!r}")
                if "files" in fields:
                    fd = file_diff(ref["files"], cand["files"])
                    print(f"  files added={fd['added']} removed={fd['removed']} changed={fd['changed']}")

        fd = file_diff(ref["files"], cand["files"]) if "files" in fields else None
        results.append({
            "case": rel,
            "status": status,
            "excluded": bool(exclusion),
            "exclusion_reason": exclusion["reason"] if exclusion else "",
            "diff": fields,
            "reference": {
                "exit": ref["exit"], "timed_out": ref["timed_out"],
                "stdout": cap_text(ref["stdout"]), "stderr": cap_text(ref["stderr"]),
                "files": ref["files"],
            },
            "candidate": {
                "exit": cand["exit"], "timed_out": cand["timed_out"],
                "stdout": cap_text(cand["stdout"]), "stderr": cap_text(cand["stderr"]),
                "files": cand["files"],
            },
            "file_diff": fd,
            "stdout_first_diff": first_diff_line(ref["stdout"], cand["stdout"]),
            "stderr_first_diff": first_diff_line(ref["stderr"], cand["stderr"]),
            "repro": f"python3 tools/oracle.py --shell {shell_path} --filter {rel}",
        })

    total = len(cases)
    print(f"oracle: total={total} passed={passed} failed={failed} "
          f"skipped={skipped} excluded={excluded_count} gate_failures={gate_failed}")

    report = {
        "schema": "zshblood-oracle-report/1",
        "oracle": oracle_path,
        "shell": shell_path,
        "oracle_version": zsh_version(oracle_path),
        "normalisations": NORMALISATIONS,
        "counts": {
            "total": total, "passed": passed, "failed": failed,
            "skipped": skipped, "excluded": excluded_count,
            "gate_failures": gate_failed,
        },
        "results": results,
    }
    if args.json:
        json_path = Path(args.json)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                             encoding="utf-8")
        print(f"oracle: JSON report written to {json_path}")

    return 1 if gate_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
