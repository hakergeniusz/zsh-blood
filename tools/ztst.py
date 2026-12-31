#!/usr/bin/env python3
"""ztst adapter: run upstream zsh ``Test/*.ztst`` files against a candidate.

This drives zsh's *own* test harness unchanged::

    <host-zsh> +Z -f <zsh-source>/Test/runtests.zsh

with the environment variables the upstream Makefile sets:

* ``ZTST_exe``     = absolute path to the candidate shell,
* ``ZTST_srcdir``  = the upstream ``Test`` directory (read-only reference),
* ``ZTST_testlist``= newline-separated ``.ztst`` paths (one file per run here),
* ``ZTST_continue=1`` and ``ZTST_verbose=1`` so every block is reported.

Each ``.ztst`` file gets its own scratch cwd laid out as ``<root>/Test`` with a
``<root>/Src/zsh`` symlink pointing at the candidate.  That satisfies tests
which spawn ``$ZTST_testdir/../Src/zsh`` directly (e.g. A07).

Output is parsed into file-level and block-level pass/fail/skip/error
records.  Note an important harness quirk: upstream ``runtests.zsh`` maps a
per-file exit status of 2 to "skipped" and still exits 0.  Our stub candidate
also exits 2 for everything, so the adapter does **not** trust that summary:
if the expected ``<file>: starting.`` marker is absent the file is classified
as ``error`` (the candidate could not even run ``ztst.zsh``).

The zsh source tree is never copied into this repository; it is referenced
read-only from ``--ztst-dir`` / ``$ZSH_SOURCE_DIR`` / the sibling checkout.

Usage
-----
    python3 tools/ztst.py --candidate /usr/bin/zsh --files A03
    python3 tools/ztst.py --candidate "$PWD/out/zsh-blood" \\
        --files A03,A04,A06,A07 --json ztst-report.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_SLICE = ["A03", "A04", "A06", "A07"]
DEFAULT_ZTST_DIR_CANDIDATES = [
    Path("/home/hakergeniusz/Projects/zsh-blood/zsh-source/Test"),
    ROOT / "zsh-source" / "Test",
]
SCRATCH_BASE = Path("/tmp/ai-agent/zshblood-tests/ztst-runs")

# A block status line starts at column 0:  `0:desc`, `1f:desc`, `-:desc`.
STATUS_RE = re.compile(r"^(?P<status>\d+|-)(?P<flags>[A-Za-z]*):(?P<desc>.*)$")
STARTING_RE = re.compile(r": starting\.\s*$")
SUCCESS_RE = re.compile(r": all tests successful\.\s*$")
SKIPPED_RE = re.compile(r": skipped \((?P<reason>.*)\)\s*$")
RUNNING_RE = re.compile(r"^Running test: (?P<desc>.*)$")
SUCCESS_BLOCK_RE = re.compile(r"^Test successful\.\s*$")
SKIP_BLOCK_RE = re.compile(r"^Test case skipped: (?P<reason>.*)$")
FAILED_BEGIN_RE = re.compile(r"^Test (?P<name>\S+) failed: (?P<reason>.*)$")
WAS_TESTING_RE = re.compile(r"^Was testing: (?P<desc>.*)$")
SUMMARY_RE = re.compile(
    r"(?P<ok>\d+) successful test scripts?,\s*"
    r"(?P<fail>\d+) failures?,\s*(?P<skip>\d+) skipped"
)


# ─────────────────────────── source location ────────────────────────────

def find_ztst_dir(explicit: str = "") -> Path:
    if explicit:
        p = Path(explicit).expanduser().resolve()
        if not p.is_dir():
            raise SystemExit(f"ztst: --ztst-dir is not a directory: {p}")
        return p
    env = os.environ.get("ZSH_SOURCE_DIR")
    candidates = []
    if env:
        candidates.append(Path(env) / "Test")
    candidates.extend(DEFAULT_ZTST_DIR_CANDIDATES)
    for p in candidates:
        if p.is_dir() and (p / "runtests.zsh").is_file():
            return p.resolve()
    raise SystemExit(
        "ztst: cannot find upstream Test/ directory. Pass --ztst-dir "
        "/path/to/zsh-source/Test or set ZSH_SOURCE_DIR."
    )


def resolve_files(tokens: list[str], ztst_dir: Path) -> list[Path]:
    """Resolve A03-style ids, filenames or paths to concrete .ztst files."""
    resolved: list[Path] = []
    seen: set[Path] = set()

    def add(p: Path) -> None:
        p = p.resolve()
        if p.suffix != ".ztst":
            return
        if p not in seen and p.is_file():
            seen.add(p)
            resolved.append(p)

    for raw in tokens:
        token = raw.strip()
        if not token:
            continue
        # Explicit path (absolute, relative with slash, or .ztst name).
        direct = Path(token)
        if direct.is_file():
            add(direct)
            continue
        if token.endswith(".ztst") and (ztst_dir / token).is_file():
            add(ztst_dir / token)
            continue
        # ID / prefix glob inside the upstream Test directory.
        matches = sorted(ztst_dir.glob(f"{token}*.ztst"))
        if matches:
            for m in matches:
                add(m)
            continue
        print(f"ztst: warning: no test file matches {token!r}", file=sys.stderr)
    return resolved


# ───────────────────────── static block enumeration ─────────────────────

def enumerate_blocks(path: Path) -> list[dict[str, str]]:
    """Statically list test blocks from a .ztst file (status line + desc)."""
    blocks: list[dict[str, str]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line[:1].isspace() or not line:
            continue
        m = STATUS_RE.match(line)
        if m:
            blocks.append({
                "expected_status": m.group("status"),
                "flags": m.group("flags"),
                "description": m.group("desc").strip(),
            })
    return blocks


# ───────────────────────── output parsing ───────────────────────────────

def parse_output(stdout: str, stderr: str, static_blocks: list[dict[str, str]],
                 file_label: str) -> dict[str, Any]:
    """Parse one runtests/ztst output into file + block results."""
    blocks: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    failure_buffer: list[str] = []
    in_failure = False

    file_started = False
    file_status = "unknown"
    file_skip_reason = ""
    summary: dict[str, int] | None = None

    def close_current(result: str, reason: str = "") -> None:
        nonlocal current
        if current is not None:
            current["status"] = result
            if reason:
                current["reason"] = reason.strip()[:2000]
            blocks.append(current)
            current = None

    for raw_line in stdout.splitlines():
        line = raw_line.rstrip("\r")

        if STARTING_RE.search(line):
            file_started = True
            continue
        if SUCCESS_RE.search(line):
            file_status = "pass"
            continue
        if ": skipped (" in line:
            m_skip = SKIPPED_RE.search(line)
            file_status = "skip"
            file_skip_reason = m_skip.group("reason") if m_skip else ""
            continue

        m_sum = SUMMARY_RE.search(line)
        if m_sum and "successful test script" in line:
            summary = {k: int(v) for k, v in m_sum.groupdict().items()}
            continue

        m_run = RUNNING_RE.match(line)
        if m_run:
            # A new block starts; close any unterminated previous one.
            close_current("unknown")
            current = {
                "index": len(blocks) + 1,
                "description": m_run.group("desc").strip(),
                "status": "running",
                "reason": "",
            }
            in_failure = False
            failure_buffer = []
            continue

        if SUCCESS_BLOCK_RE.match(line):
            close_current("pass")
            in_failure = False
            continue

        m_bskip = SKIP_BLOCK_RE.match(line)
        if m_bskip:
            close_current("skip", m_bskip.group("reason"))
            in_failure = False
            continue

        m_fail = FAILED_BEGIN_RE.match(line)
        if m_fail:
            in_failure = True
            failure_buffer = [m_fail.group("reason")]
            if current is None:
                current = {"index": len(blocks) + 1,
                           "description": m_fail.group("name"),
                           "status": "running", "reason": ""}
            continue

        m_was = WAS_TESTING_RE.match(line)
        if m_was and in_failure:
            desc = m_was.group("desc").strip()
            reason = "\n".join(failure_buffer).strip()
            if current is not None:
                current["description"] = desc or current["description"]
            close_current("fail", reason)
            in_failure = False
            failure_buffer = []
            continue

        if in_failure:
            # Collect diff/detail lines until "Was testing:".
            if len(failure_buffer) < 200:
                failure_buffer.append(line)

    # Unterminated block (e.g. harness died mid-file).
    if current is not None:
        close_current("fail" if in_failure else "unknown",
                      "\n".join(failure_buffer))

    # Reconcile event blocks with statically enumerated blocks by index.
    merged: list[dict[str, Any]] = []
    for i, static in enumerate(static_blocks):
        if i < len(blocks):
            ev = blocks[i]
            merged.append({
                "index": i + 1,
                "description": static["description"] or ev.get("description", ""),
                "expected_status": static["expected_status"],
                "flags": static["flags"],
                "status": ev["status"] if ev["status"] != "running" else "unknown",
                "reason": ev.get("reason", ""),
            })
        else:
            merged.append({
                "index": i + 1,
                "description": static["description"],
                "expected_status": static["expected_status"],
                "flags": static["flags"],
                "status": "not-run",
                "reason": "",
            })
    # If the harness emitted more blocks than the static parser found, keep
    # the extras rather than dropping evidence.
    for j in range(len(static_blocks), len(blocks)):
        merged.append(blocks[j])

    counts = {
        "blocks_total": len(merged),
        "blocks_passed": sum(1 for b in merged if b["status"] == "pass"),
        "blocks_failed": sum(1 for b in merged if b["status"] == "fail"),
        "blocks_skipped": sum(1 for b in merged if b["status"] == "skip"),
        "blocks_not_run": sum(1 for b in merged if b["status"] in ("not-run", "unknown", "error")),
    }

    # File-level classification.
    if not file_started:
        file_status = "error"
        banner = (stderr or stdout).strip().splitlines()
        reason = "candidate did not start ztst.zsh"
        if banner:
            reason += ": " + " | ".join(banner[:3])[:500]
        for b in merged:
            if b["status"] in ("not-run", "unknown"):
                b["status"] = "error"
                b["reason"] = reason
        counts["blocks_not_run"] = 0
        counts["blocks_error"] = sum(1 for b in merged if b["status"] == "error")
    elif file_status == "unknown":
        # Started but never printed a terminal marker.
        file_status = "fail"
    else:
        counts["blocks_error"] = 0

    return {
        "file": file_label,
        "status": file_status,
        "skip_reason": file_skip_reason,
        "harness_summary": summary,
        "counts": counts,
        "blocks": merged,
    }


# ───────────────────────── per-file execution ───────────────────────────

def kill_process_tree(pid: int) -> None:
    """SIGKILL a timed-out run and every process it left behind.

    ``subprocess.run(timeout=...)`` only kills the direct child, so a candidate
    that hangs (or a shell it spawned) survives the timeout as an orphan
    burning a CPU core. Cases run as session leaders, so the group/session
    sweep catches most of it; a full ``/proc`` ppid walk catches descendants
    that moved into their own session (coprocesses, ``setsid``).
    """
    try:
        sid = os.getsid(pid)
    except OSError:
        sid = -1
    own_sid = os.getsid(0)
    own_pid = os.getpid()
    parents: dict[int, int] = {}
    victims: set[int] = {pid}
    try:
        entries = os.listdir("/proc")
    except OSError:
        entries = []
    for entry in entries:
        if not entry.isdigit():
            continue
        child = int(entry)
        try:
            with open(f"/proc/{entry}/stat", "rb") as fh:
                # `pid (comm) state ppid pgrp session ...`; comm can contain
                # spaces and parentheses, so split after the last ")".
                fields = fh.read().rsplit(b")", 1)[1].split()
            ppid = int(fields[1])
            pgrp = int(fields[2])
            session = int(fields[3])
        except (OSError, IndexError, ValueError):
            continue
        parents[child] = ppid
        if pgrp == pid or (sid > 0 and sid != own_sid and session == sid):
            victims.add(child)
    # Descendants of the run, including ones reparented inside the tree.
    changed = True
    while changed:
        changed = False
        for child, ppid in parents.items():
            if child in victims:
                continue
            if ppid == pid or ppid in victims:
                victims.add(child)
                changed = True
    victims.discard(own_pid)
    for victim in victims:
        try:
            os.kill(victim, signal.SIGKILL)
        except OSError:
            pass


def run_file(ztst_file: Path, candidate: Path, host: str, ztst_dir: Path,
             timeout: float, keep_scratch: bool,
             continue_on_fail: bool = True) -> dict[str, Any]:
    static_blocks = enumerate_blocks(ztst_file)
    file_id = ztst_file.name.split(".", 1)[0]

    SCRATCH_BASE.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix=f"{file_id}-", dir=str(SCRATCH_BASE)))
    test_cwd = root / "Test"
    src_dir = root / "Src"
    test_cwd.mkdir()
    src_dir.mkdir()
    # Tests that spawn $ZTST_testdir/../Src/zsh get the candidate too.
    (src_dir / "zsh").symlink_to(candidate)

    env = dict(os.environ)
    env.update({
        "ZTST_exe": str(candidate),
        "ZTST_srcdir": str(ztst_dir),
        "ZTST_testlist": str(ztst_file),
        "ZTST_continue": "1" if continue_on_fail else "0",
        "ZTST_verbose": "1",
    })

    cmd = [host, "+Z", "-f", str(ztst_dir / "runtests.zsh")]
    started = time.monotonic()
    timed_out = False
    # Own session + group so a timed-out file cannot leave the candidate (or a
    # shell it spawned) running after the run: `subprocess.run(timeout=...)`
    # only kills the direct child, and a spinning candidate survives as an
    # orphan holding a CPU core.
    proc = subprocess.Popen(
        cmd, cwd=str(test_cwd), env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        out_b, err_b = proc.communicate(timeout=timeout)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        timed_out = True
        rc = -9
        kill_process_tree(proc.pid)
        try:
            out_b, err_b = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            out_b, err_b = b"", b""
    stdout = (out_b or b"").decode("utf-8", "replace")
    stderr = (err_b or b"").decode("utf-8", "replace")
    duration = round(time.monotonic() - started, 3)

    result = parse_output(stdout, stderr, static_blocks, ztst_file.name)
    result.update({
        "id": file_id,
        "path": str(ztst_file),
        "exit_code": rc,
        "timed_out": timed_out,
        "duration_sec": duration,
        "stdout_tail": "\n".join(stdout.splitlines()[-25:]),
        "stderr_tail": "\n".join(stderr.splitlines()[-10:]),
    })
    if timed_out:
        result["status"] = "timeout"
        for b in result["blocks"]:
            if b["status"] in ("not-run", "unknown", "running"):
                b["status"] = "error"
                b["reason"] = f"per-file timeout after {timeout}s"

    if not keep_scratch:
        shutil.rmtree(root, ignore_errors=True)
    else:
        result["scratch"] = str(root)
    return result


# ───────────────────────── CLI / reporting ──────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--candidate", default=str(ROOT / "out" / "zsh-blood"),
                    help="candidate shell path (default out/zsh-blood)")
    ap.add_argument("--host", default=shutil.which("zsh") or "/usr/bin/zsh",
                    help="host zsh used to run runtests.zsh (default: zsh on PATH)")
    ap.add_argument("--ztst-dir", default="",
                    help="upstream Test/ directory (default: sibling zsh-source)")
    ap.add_argument("--files", default=",".join(DEFAULT_SLICE),
                    help="comma-separated IDs/prefixes/paths (default A03,A04,A06,A07)")
    ap.add_argument("--continue-on-fail", action="store_true", default=True,
                    help="continue blocks after a failure (default: on via ZTST_continue=1)")
    ap.add_argument("--stop-on-first-failure", dest="continue_on_fail",
                    action="store_false", help="set ZTST_continue=0")
    ap.add_argument("--timeout", type=float, default=60.0,
                    help="per .ztst file timeout seconds (default 60)")
    ap.add_argument("--json", default="", help="write JSON report here")
    ap.add_argument("--verbose", action="store_true",
                    help="print every block, including passing ones")
    ap.add_argument("--keep-scratch", action="store_true",
                    help="keep per-file scratch dirs for debugging")
    ap.add_argument("--list", action="store_true",
                    help="list resolved .ztst files and static block counts, then exit")
    args = ap.parse_args()

    ztst_dir = find_ztst_dir(args.ztst_dir)
    candidate = Path(args.candidate).expanduser()
    if not candidate.is_absolute():
        candidate = (Path.cwd() / candidate).resolve()
    if not candidate.is_file():
        print(f"ztst: candidate shell not found: {candidate}", file=sys.stderr)
        return 2
    host = args.host

    tokens = [t for t in args.files.split(",") if t.strip()]
    files = resolve_files(tokens, ztst_dir)
    if not files:
        print("ztst: no .ztst files selected", file=sys.stderr)
        return 2

    if args.list:
        print(f"ztst dir: {ztst_dir}")
        for f in files:
            print(f"  {f.name:28s} blocks={len(enumerate_blocks(f))}")
        return 0

    file_reports: list[dict[str, Any]] = []
    for ztst_file in files:
        rep = run_file(ztst_file, candidate, host, ztst_dir,
                       args.timeout, args.keep_scratch,
                       args.continue_on_fail)
        file_reports.append(rep)
        c = rep["counts"]
        print(f"ZTST {rep['id']} {ztst_file.name}: {rep['status']} "
              f"(blocks {c['blocks_passed']} pass / {c['blocks_failed']} fail / "
              f"{c['blocks_skipped']} skip / {c.get('blocks_error', 0)} error / "
              f"{c['blocks_total']} total, {rep['duration_sec']}s)")
        for b in rep["blocks"]:
            if b["status"] == "pass" and not args.verbose:
                continue
            mark = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP",
                    "error": "ERR ", "not-run": "MISS", "unknown": "????"}.get(
                b["status"], b["status"].upper())
            print(f"  [{mark}] {b['index']:>3}. {b['description'][:110]}")
            if b["status"] in ("fail", "error") and b.get("reason"):
                first = b["reason"].splitlines()[0][:160]
                print(f"         -> {first}")

    totals = {
        "files_total": len(file_reports),
        "files_passed": sum(1 for r in file_reports if r["status"] == "pass"),
        "files_failed": sum(1 for r in file_reports if r["status"] == "fail"),
        "files_skipped": sum(1 for r in file_reports if r["status"] == "skip"),
        "files_error": sum(1 for r in file_reports if r["status"] in ("error", "timeout")),
        "blocks_total": sum(r["counts"]["blocks_total"] for r in file_reports),
        "blocks_passed": sum(r["counts"]["blocks_passed"] for r in file_reports),
        "blocks_failed": sum(r["counts"]["blocks_failed"] for r in file_reports),
        "blocks_skipped": sum(r["counts"]["blocks_skipped"] for r in file_reports),
        "blocks_error": sum(r["counts"].get("blocks_error", 0) for r in file_reports),
    }
    print("ztst summary: " + json.dumps(totals))

    report = {
        "schema": "zshblood-ztst-report/1",
        "candidate": str(candidate),
        "host": host,
        "ztst_dir": str(ztst_dir),
        "slice": tokens,
        "totals": totals,
        "files": file_reports,
    }
    if args.json:
        jp = Path(args.json)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
        print(f"ztst: JSON report written to {jp}")

    if totals["files_failed"] or totals["files_error"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
