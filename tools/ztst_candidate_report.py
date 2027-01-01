#!/usr/bin/env python3
"""Candidate-shell reporter for the extracted ztst standalone cases.

Runs every ``tests/ztst_cases/*.sh`` case against a candidate shell in a clean
environment and compares exit/stdout/stderr with the committed
``.expected.json`` sidecar.  Unlike ``tools/ztst_matrix.py validate`` this tool
does not need the upstream ``Test/*.ztst`` tree: it works from the extracted
cases alone and produces a triaged JSON + Markdown report grouped by source
file (A03/A04/A06/A07 by default, or the stage 3-7 corpora) and failure
category.  ``--jobs`` runs cases concurrently, each in its own process group
and sandbox.

Stdlib only.
"""

from __future__ import annotations

import argparse
import base64
import concurrent.futures
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CASES_DIR = ROOT / "tests" / "ztst_cases"

SOURCE_FILES = {
    "A01grammar": "A01",
    "A02alias": "A02",
    "A03quoting": "A03",
    "A04redirect": "A04",
    "A05execution": "A05",
    "A06assign": "A06",
    "A07control": "A07",
    "W02jobs": "W02",
    "W03jobparameters": "W03",
    "X02zlevi": "X02",
    "X03zlebindkey": "X03",
    "X04zlehighlight": "X04",
    "Y01completion": "Y01",
    "Y02compmatch": "Y02",
    "Y03arguments": "Y03",
}

SOURCE_TITLES = {
    "A01": "grammar",
    "A02": "alias",
    "A03": "quoting",
    "A04": "redirection",
    "A05": "execution",
    "A06": "assignment",
    "A07": "control",
    "W02": "jobs",
    "W03": "jobparameters",
    "X02": "zlevi",
    "X03": "zlebindkey",
    "X04": "zlehighlight",
    "Y01": "completion",
    "Y02": "compmatch",
    "Y03": "arguments",
}

CATEGORIES = [
    "timeout",
    "parse error",
    "missing builtin/command",
    "file effects",
    "stdout mismatch",
    "stderr mismatch",
    "exit mismatch",
]

PARSE_ERROR_RE = re.compile(
    r"\b(parse error|syntax error|unexpected token|unmatched|unterminated|"
    r"missing .* (quote|paren|brace|bracket)|invalid syntax|parse failed)\b",
    re.IGNORECASE,
)
MISSING_CMD_RE = re.compile(
    r"(command not found|no such builtin|unknown builtin|not a builtin|"
    r"unknown command|no such command|not found in PATH)",
    re.IGNORECASE,
)
FILE_EFFECT_RE = re.compile(
    r"(no such file or directory|permission denied|read-only file system|"
    r"not a directory|is a directory|file exists|cannot create|can't open|"
    r"failed to open|input/output error|too many open files)",
    re.IGNORECASE,
)
FILE_SCRIPT_RE = re.compile(
    r"(?:^|[^<>=])>{1,2}(?!&|\(|\)|=)|>>|<\(|>=\(|\b(touch|mkdir|rm|mv|cp|"
    r"chmod|cat\s*>|mktemp)\b",
)


def clean_env(home: Path, tmp: Path, shell_under_test: str) -> dict[str, str]:
    return {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(home),
        "ZDOTDIR": str(home),
        "TMPDIR": str(tmp),
        "LC_ALL": "C",
        "LANG": "C",
        "TZ": "UTC",
        "TERM": "dumb",
        "ZB_ZSH": shell_under_test,
    }


def shell_version(shell: str) -> str:
    try:
        proc = subprocess.run(
            [shell, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=5,
        )
        lines = proc.stdout.decode("utf-8", "replace").strip().splitlines()
        return lines[0] if lines else "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _kill_group(proc: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except OSError:
            pass


def run_case(shell: str, script: Path, timeout: float) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="zb-ztst-run-") as td:
        root = Path(td)
        work = root / "work"
        home = root / "home"
        tmp = root / "tmp"
        work.mkdir()
        home.mkdir()
        tmp.mkdir()
        env = clean_env(home, tmp, str(Path(shell).resolve()))
        proc = subprocess.Popen(
            [shell, "-f", str(script)],
            cwd=str(work),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            out, err = proc.communicate(timeout=timeout)
            return {
                "exit": proc.returncode,
                "stdout": out,
                "stderr": err,
                "timed_out": False,
                "sandbox": str(root),
            }
        except subprocess.TimeoutExpired:
            _kill_group(proc)
            try:
                out, err = proc.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                out, err = b"", b""
            return {
                "exit": -9,
                "stdout": out or b"",
                "stderr": err or b"",
                "timed_out": True,
                "sandbox": str(root),
            }


def _decode_sidecar_stream(oracle: dict[str, Any], name: str) -> bytes:
    b64_key = f"{name}_b64"
    if b64_key in oracle:
        return base64.b64decode(oracle[b64_key])
    return str(oracle.get(name, "")).encode("utf-8")


def normalize_output(
    data: bytes,
    shell: str,
    sandbox: str | None,
) -> str:
    """Normalize only sandbox paths and the known child-shell argv0.

    The sidecars were captured from /usr/bin/zsh, so zsh's own diagnostics use
    an argv0 prefix of ``zsh:``.  A candidate binary with a different basename
    (for example ``zsh-blood``) is mapped to ``zsh`` for the same diagnostic
    position.  Temporary directories made by the runner and by the case's own
    ``mktemp`` are collapsed to ``<SANDBOX>``.
    """
    text = data.decode("utf-8", "replace")
    if sandbox:
        text = text.replace(sandbox, "<SANDBOX>")
    # Collapse both the runner sandbox root and the case's own mktemp
    # directory to a single opaque <SANDBOX> regardless of whether the
    # TMPDIR base prefix (/tmp/ai-agent, /tmp, ...) survived normalization.
    text = re.sub(r"zb-ztst-[A-Za-z0-9_-]+", "<SANDBOX>", text)
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"/(?:var/)?tmp/(?:ai-agent/)?<SANDBOX>", "<SANDBOX>", text)
        text = re.sub(r"<SANDBOX>/tmp/<SANDBOX>", "<SANDBOX>", text)
        text = re.sub(r"<SANDBOX><SANDBOX>", "<SANDBOX>", text)
    # zsh's mktemp-style TMPPREFIX files and $$ in a missing-command name are
    # inherently random between runs; collapse only those concrete patterns.
    text = re.sub(r"(?<=/)(?:tmp|exit)[A-Za-z0-9]{6}\b", "<MKTEMP>", text)
    text = re.sub(r"nosuchcommand\d+", "nosuchcommand<PID>", text)
    if shell:
        resolved = str(Path(shell).resolve())
        base = Path(shell).name
        text = text.replace(resolved, "<SHELL>")
        if base and base != "zsh":
            # Diagnostic prefixes and child-shell argv0 only.
            text = re.sub(
                r"(?m)(?<![\w./-])" + re.escape(base) + r"(?=:)",
                "zsh",
                text,
            )
            text = re.sub(
                r"(?<![\w./-])" + re.escape(base) + r"(?=\s+\[)",
                "zsh",
                text,
            )
    return text


def _self_test() -> int:
    prefix = b"oops is a shell function from "
    checks: list[tuple[str, bytes, str | None, bytes]] = [
        (
            "sidecar double sandbox prefix matches canonical path",
            prefix
            + b"/tmp/ai-agent/zb-ztst-run-ozvnge72/tmp/zb-ztst-GWgux9/funcdef.tmp/oops\n",
            None,
            prefix + b"<SANDBOX>/funcdef.tmp/oops\n",
        ),
        (
            "candidate path with sandbox root matches canonical path",
            prefix
            + b"/tmp/ai-agent/zb-ztst-run-abc/tmp/zb-ztst-def/funcdef.tmp/oops\n",
            "/tmp/ai-agent/zb-ztst-run-abc",
            prefix + b"<SANDBOX>/funcdef.tmp/oops\n",
        ),
        (
            "already mis-normalized duplicate markers collapse",
            prefix + b"/tmp/ai-agent/<SANDBOX><SANDBOX>/funcdef.tmp/oops\n",
            None,
            prefix + b"<SANDBOX>/funcdef.tmp/oops\n",
        ),
    ]
    failed = False
    for name, raw, sandbox, want in checks:
        got = normalize_output(raw, "/usr/bin/zsh", sandbox).encode("utf-8")
        if got != want:
            print(f"self-test FAIL: {name}: got={got!r} want={want!r}", file=sys.stderr)
            failed = True
    # A genuine path difference must still be detected.
    a = normalize_output(prefix + b"<SANDBOX>/funcdef.tmp/oops\n", "/usr/bin/zsh", None)
    b = normalize_output(prefix + b"<SANDBOX>/funcdef.tmp/other\n", "/usr/bin/zsh", None)
    if a == b:
        print("self-test FAIL: genuine path difference was normalized away", file=sys.stderr)
        failed = True
    if not failed:
        print("self-test: ok (4 checks)")
    return 1 if failed else 0


def categorize(
    *,
    timed_out: bool,
    fields: list[str],
    stderr: str,
    script_text: str,
) -> list[str]:
    cats: list[str] = []
    if timed_out:
        cats.append("timeout")
    if PARSE_ERROR_RE.search(stderr):
        cats.append("parse error")
    if MISSING_CMD_RE.search(stderr):
        cats.append("missing builtin/command")
    if (
        FILE_EFFECT_RE.search(stderr)
        and FILE_SCRIPT_RE.search(script_text)
    ):
        cats.append("file effects")
    if "stdout" in fields:
        cats.append("stdout mismatch")
    if "stderr" in fields:
        cats.append("stderr mismatch")
    if "exit" in fields:
        cats.append("exit mismatch")
    if not cats:
        cats.append("stderr mismatch" if "stderr" in fields else "exit mismatch")
    return cats


def source_id(case_id: str, sidecar: dict[str, Any], script_name: str) -> str:
    stem = sidecar.get("source", {}).get("file", "")
    stem = stem[:-5] if stem.endswith(".ztst") else stem
    for prefix, fid in SOURCE_FILES.items():
        if case_id.startswith(prefix) or script_name.startswith(prefix) or stem == prefix:
            return fid
    m = re.match(r"([A-Z]\d\d)", script_name)
    return m.group(1) if m else "other"


def load_cases(cases_dir: Path, limit: int | None) -> list[tuple[Path, Path]]:
    scripts = sorted(cases_dir.glob("*.sh"))
    pairs: list[tuple[Path, Path]] = []
    for script in scripts:
        sidecar = script.with_suffix(".expected.json")
        if sidecar.is_file():
            pairs.append((script, sidecar))
    if limit is not None and limit >= 0:
        pairs = pairs[:limit]
    return pairs


def evaluate_case(shell: str, script: Path, sidecar_path: Path, timeout: float) -> dict[str, Any]:
    sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
    case_id = sidecar.get("case_id", script.stem)
    fid = source_id(case_id, sidecar, script.name)
    oracle = sidecar.get("oracle", {})
    exp_exit = int(oracle.get("exit", 0))
    exp_out_raw = _decode_sidecar_stream(oracle, "stdout")
    exp_err_raw = _decode_sidecar_stream(oracle, "stderr")
    exp_timed_out = bool(oracle.get("timed_out", False))

    run = run_case(shell, script, timeout)
    act_out_raw = run["stdout"]
    act_err_raw = run["stderr"]

    exp_out = normalize_output(exp_out_raw, "/usr/bin/zsh", None)
    exp_err = normalize_output(exp_err_raw, "/usr/bin/zsh", None)
    act_out = normalize_output(act_out_raw, shell, run["sandbox"])
    act_err = normalize_output(act_err_raw, shell, run["sandbox"])

    fields: list[str] = []
    if run["timed_out"]:
        fields.append("timeout")
    if run["exit"] != exp_exit:
        fields.append("exit")
    if act_out != exp_out:
        fields.append("stdout")
    if act_err != exp_err:
        fields.append("stderr")
    if exp_timed_out and not run["timed_out"]:
        fields.append("expected-timeout")

    script_text = script.read_text(encoding="utf-8", errors="replace")
    cats = (
        categorize(
            timed_out=run["timed_out"],
            fields=fields,
            stderr=act_err,
            script_text=script_text,
        )
        if fields
        else []
    )
    primary = cats[0] if cats else ""

    detail_parts: list[str] = []
    if "timeout" in fields:
        detail_parts.append(f"timed out after {timeout}s")
    if "exit" in fields:
        detail_parts.append(f"exit expected={exp_exit} actual={run['exit']}")
    if "stdout" in fields:
        detail_parts.append(
            f"stdout expected={exp_out[:300]!r} actual={act_out[:300]!r}"
        )
    if "stderr" in fields:
        detail_parts.append(
            f"stderr expected={exp_err[:300]!r} actual={act_err[:300]!r}"
        )
    detail = "; ".join(detail_parts)

    text = sidecar.get("ztst", {}).get("description", "")
    return {
        "case": case_id,
        "script": script.name,
        "source": fid,
        "area": SOURCE_TITLES.get(fid, "other"),
        "description": text,
        "status": "pass" if not fields else "fail",
        "fields": fields,
        "categories": cats,
        "primary_category": primary,
        "timed_out": run["timed_out"],
        "expected_exit": exp_exit,
        "actual_exit": run["exit"],
        "expected_stdout": exp_out[:2000],
        "actual_stdout": act_out[:2000],
        "expected_stderr": exp_err[:2000],
        "actual_stderr": act_err[:2000],
        "detail": detail[:1500],
    }


def build_report(shell: str, timeout: float, results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(results)
    passed = sum(1 for r in results if r["status"] == "pass")
    failed = total - passed

    by_source: dict[str, dict[str, Any]] = {}
    for fid in sorted(set(SOURCE_TITLES) | {r["source"] for r in results}):
        subset = [r for r in results if r["source"] == fid]
        if not subset:
            continue
        cat_counts: dict[str, int] = {}
        for r in subset:
            if r["status"] == "fail":
                key = r["primary_category"] or "uncategorized"
                cat_counts[key] = cat_counts.get(key, 0) + 1
        by_source[fid] = {
            "area": SOURCE_TITLES.get(fid, "other"),
            "total": len(subset),
            "passed": sum(1 for r in subset if r["status"] == "pass"),
            "failed": sum(1 for r in subset if r["status"] == "fail"),
            "by_category": dict(sorted(cat_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        }

    by_category: dict[str, dict[str, Any]] = {}
    for cat in CATEGORIES:
        cases = [r["case"] for r in results if r["status"] == "fail" and r["primary_category"] == cat]
        if cases:
            by_category[cat] = {
                "count": len(cases),
                "cases": cases,
                "by_source": {
                    fid: sum(1 for r in results if r["source"] == fid and r["status"] == "fail" and r["primary_category"] == cat)
                    for fid in sorted(SOURCE_TITLES)
                },
            }
    # Any primary category outside the fixed list (should not happen).
    for r in results:
        if r["status"] == "fail" and r["primary_category"] not in CATEGORIES:
            cat = r["primary_category"] or "uncategorized"
            entry = by_category.setdefault(cat, {"count": 0, "cases": [], "by_source": {}})
            entry["count"] += 1
            entry["cases"].append(r["case"])

    # Also record all tags each failure carries (a case may belong to several).
    field_counts: dict[str, int] = {}
    for r in results:
        for fld in r["fields"]:
            field_counts[fld] = field_counts.get(fld, 0) + 1

    return {
        "schema": "zshblood-ztst-candidate-report/1",
        "generated_by": "tools/ztst_candidate_report.py",
        "candidate": str(Path(shell).resolve()),
        "candidate_version": shell_version(shell),
        "timeout_seconds": timeout,
        "total": total,
        "passed": passed,
        "failed": failed,
        "by_source": by_source,
        "by_category": by_category,
        "field_counts": dict(sorted(field_counts.items())),
        "results": results,
    }


def _md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def render_markdown(report: dict[str, Any], top: int = 20) -> str:
    lines: list[str] = []
    add = lines.append
    add("# ztst candidate report - extracted standalone ztst cases")
    add("")
    add(f"This report is generated from the {report['total']} standalone scripts and")
    add("their zsh 5.9.3 `.expected.json` sidecars in the selected cases directory.")
    add("It is a differential snapshot for the candidate binary, not a run of")
    add("upstream `ztst.zsh` (the candidate cannot run that harness directly;")
    add("these are the extracted standalone cases).")
    add("")
    add(f"- Candidate: `{report['candidate']}` -> {report['candidate_version']}")
    add(f"- Per-case timeout: {report['timeout_seconds']}s")
    add(f"- Total: **{report['total']}**; passed: **{report['passed']}**; "
        f"failed: **{report['failed']}**")
    add("- Normalization: only sandbox temp paths (`<SANDBOX>`, collapsing")
    add("  duplicate/mis-prefixed entries in the runner+mktemp path chain to one")
    add("  marker) and the candidate child-shell argv0 diagnostic prefix")
    add("  (`zsh-blood:` -> `zsh:`); stdout/stderr/exit are otherwise compared")
    add("  byte-for-byte.")
    add("")
    add("## Summary by source file")
    add("")
    add("| Source | Area | Total | Passed | Failed | Failure categories (primary) |")
    add("| --- | --- | ---: | ---: | ---: | --- |")
    for fid in sorted(report["by_source"]):
        d = report["by_source"][fid]
        cats = ", ".join(f"{k}={v}" for k, v in d["by_category"].items()) or "-"
        add(f"| {fid} | {d['area']} | {d['total']} | {d['passed']} | "
            f"{d['failed']} | {cats} |")
    total_cats: dict[str, int] = {}
    for d in report["by_source"].values():
        for k, v in d["by_category"].items():
            total_cats[k] = total_cats.get(k, 0) + v
    cats_all = ", ".join(f"{k}={v}" for k, v in sorted(total_cats.items(), key=lambda kv: (-kv[1], kv[0]))) or "-"
    add(f"| **Total** |  | **{report['total']}** | **{report['passed']}** | "
        f"**{report['failed']}** | {cats_all} |")
    add("")
    add("## Failures by category")
    add("")
    present_sources = sorted(report["by_source"])
    if not report["by_category"]:
        add("No failures.")
    else:
        add("| Category | Count | " + " | ".join(present_sources) + " |")
        add("| --- | ---: | " + " | ".join("---:" for _ in present_sources) + " |")
        for cat, entry in sorted(report["by_category"].items(), key=lambda kv: (-kv[1]["count"], kv[0])):
            per = " | ".join(str(entry.get("by_source", {}).get(fid, 0)) for fid in present_sources)
            add(f"| {cat} | {entry['count']} | {per} |")
    add("")
    add("### Field mismatch counts (a case may fail several fields)")
    add("")
    if report["field_counts"]:
        add("| Field | Count |")
        add("| --- | ---: |")
        for fld, cnt in sorted(report["field_counts"].items(), key=lambda kv: (-kv[1], kv[0])):
            add(f"| {fld} | {cnt} |")
    else:
        add("None.")
    add("")

    failures = [r for r in report["results"] if r["status"] == "fail"]
    add(f"## Top failures (first {min(top, len(failures))} of {len(failures)})")
    add("")
    if not failures:
        add("No failures.")
        add("")
    else:
        for cat in CATEGORIES:
            group = [r for r in failures if r["primary_category"] == cat]
            if not group:
                continue
            add(f"### {cat} ({len(group)})")
            add("")
            add("| Case | Source | Description | Detail |")
            add("| --- | --- | --- | --- |")
            for r in group[:top]:
                desc = _md_escape(r["description"] or "")
                det = _md_escape(r["detail"] or "")
                add(f"| `{r['case']}` | {r['source']} | {desc} | {det[:400]} |")
            if len(group) > top:
                add(f"| ... |  | ({len(group) - top} more in JSON) |  |")
            add("")
        other = [r for r in failures if r["primary_category"] not in CATEGORIES]
        if other:
            add(f"### other ({len(other)})")
            add("")
            add("| Case | Source | Detail |")
            add("| --- | --- | --- |")
            for r in other[:top]:
                add(f"| `{r['case']}` | {r['source']} | {_md_escape(r['detail'])[:400]} |")
            add("")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--candidate", help="path to candidate shell")
    ap.add_argument("--self-test", action="store_true", help="run normalization self-checks and exit")
    ap.add_argument("--timeout", type=float, default=2.0, help="per-case timeout seconds")
    ap.add_argument("--json", metavar="PATH", help="write JSON report to PATH")
    ap.add_argument("--markdown", metavar="PATH", help="write Markdown report to PATH")
    ap.add_argument("--limit", type=int, default=None, help="run only first N cases")
    ap.add_argument("--cases-dir", default=str(DEFAULT_CASES_DIR), help="case directory")
    ap.add_argument("--jobs", type=int, default=1, help="parallel case workers (default 1)")
    ap.add_argument("--top", type=int, default=20, help="max failures listed per category in Markdown")
    args = ap.parse_args(argv)

    if args.self_test:
        return _self_test()
    if not args.candidate:
        ap.error("the following arguments are required: --candidate")

    candidate = args.candidate
    if not Path(candidate).is_file():
        print(f"ztst-candidate-report: candidate not found: {candidate}", file=sys.stderr)
        return 2
    cases_dir = Path(args.cases_dir).resolve()
    if not cases_dir.is_dir():
        print(f"ztst-candidate-report: cases dir not found: {cases_dir}", file=sys.stderr)
        return 2

    pairs = load_cases(cases_dir, args.limit)
    if not pairs:
        print(f"ztst-candidate-report: no cases found in {cases_dir}", file=sys.stderr)
        return 2

    jobs = max(1, args.jobs)
    if jobs == 1:
        results = [
            evaluate_case(candidate, script, sidecar, args.timeout)
            for script, sidecar in pairs
        ]
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            results = list(pool.map(
                lambda pair: evaluate_case(candidate, pair[0], pair[1], args.timeout),
                pairs,
            ))
    report = build_report(candidate, args.timeout, results)

    if args.json:
        jp = Path(args.json)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.markdown:
        mp = Path(args.markdown)
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text(render_markdown(report, top=args.top), encoding="utf-8")

    for fid in sorted(report["by_source"]):
        d = report["by_source"][fid]
        cats = ", ".join(f"{k}={v}" for k, v in d["by_category"].items()) or "-"
        print(f"  {fid}: {d['passed']}/{d['total']} pass ({d['failed']} fail) [{cats}]")
    print(f"candidate-report: {report['candidate']} ({report['candidate_version']})")
    print(f"candidate-report: TOTAL {report['passed']}/{report['total']} pass, "
          f"{report['failed']} fail, timeout={args.timeout}s")
    if args.json:
        print(f"candidate-report: json -> {args.json}")
    if args.markdown:
        print(f"candidate-report: markdown -> {args.markdown}")
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
