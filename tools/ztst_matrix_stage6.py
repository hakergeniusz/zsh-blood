#!/usr/bin/env python3
"""Stage-6 ztst extractor / oracle-capture / validator for zsh-blood.

Extracts the remaining module / V-suite ztst categories from the read-only
upstream zsh 5.9.3 ``Test/`` directory into standalone reproduction scripts
with oracle-captured sidecars:

  V01zmodload, V02zregexparse, V03mathfunc, V04features, V05styles,
  V06parameter, V07pcre, V08zpty, V09datetime, V10private, V11db_gdbm,
  V12zparseopts, V13zformat, V14system, P01privileged

Blocks that need super-user privileges, an unavailable locale, timing-race
behaviour or upstream build-tree/shared-repo state are recorded as exclusions
with exact IDs and reasons.  Everything else is extracted verbatim and
validated against the system oracle ``/usr/bin/zsh``.

The upstream ``Test/`` directory is read-only and never copied into this
repository.  Outputs are new stage-6 files only:
``tests/ztst_cases_stage6/``, ``docs/ztst/matrix-stage6.{md,json}``.

Subcommands
-----------
extract   parse upstream .ztst files and (re)write .sh cases
capture   run every case with the oracle and (re)write .expected.json
validate  run every case with --shell (twice for determinism) vs sidecar
matrix    write docs/ztst/matrix-stage6.{md,json} and cases README
all       extract -> capture -> validate(oracle) -> matrix

Stdlib only.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ztst_matrix as base  # noqa: E402

ROOT = base.ROOT
CASES_DIR = ROOT / "tests" / "ztst_cases_stage6"
DOCS_DIR = ROOT / "docs" / "ztst"
DEFAULT_ORACLE = base.DEFAULT_ORACLE

SLICE: list[tuple[str, str, str, str]] = [
    ("V01zmodload", "V01", "zmodload", "zmodload"),
    ("V02zregexparse", "V02", "zregexparse", "zregexparse"),
    ("V03mathfunc", "V03", "mathfunc", "mathfunc"),
    ("V04features", "V04", "features", "features"),
    ("V05styles", "V05", "styles", "styles"),
    ("V06parameter", "V06", "parameter", "parameter"),
    ("V07pcre", "V07", "pcre", "pcre"),
    ("V08zpty", "V08", "zpty", "zpty"),
    ("V09datetime", "V09", "datetime", "datetime"),
    ("V10private", "V10", "private", "private"),
    ("V11db_gdbm", "V11", "db_gdbm", "db_gdbm"),
    ("V12zparseopts", "V12", "zparseopts", "zparseopts"),
    ("V13zformat", "V13", "zformat", "zformat"),
    ("V14system", "V14", "system", "system"),
    ("P01privileged", "P01", "privileged", "privileged"),
]

# Blocks deliberately not extracted as standalone cases.  Each entry carries
# the upstream file stem, 1-based block index, category and exact reason.
EXCLUSIONS: dict[tuple[str, int], dict[str, str]] = {
    ("V09datetime", 3): {
        "category": "missing-locale",
        "reason": (
            "Requires a Japanese UTF-8 locale (ja_JP.UTF-8) for strftime "
            "alternate format extensions %Ey/%Oy/%Ex/%OS; this host's "
            "`locale -a` has only C, C.utf8, en_US.utf8, pl_PL.utf8 and POSIX, "
            "so %prep sets skip_japanese=1 and the upstream block only "
            "self-skips via ZTST_skip. The standalone harness has no skip "
            "mechanism, so extracting it would produce empty output without "
            "exercising the tested behaviour."
        ),
    },
    ("V10private", 24): {
        "category": "requires-shared-repo-state",
        "reason": (
            "Requires the upstream build/shared Test tree: %prep copies "
            "upstream Test/B02typeset.ztst to private.TMP/B02 and the chunk "
            "runs the full upstream ztst.zsh harness via "
            "`$ZTST_testdir/../Src/zsh +Z -f $ZTST_srcdir/ztst.zsh "
            "private.TMP/B02`. The built reference shell at "
            "`Test/../Src/zsh` does not exist on this host and B02 itself "
            "spawns that binary (`exec $ZTST_testdir/../Src/zsh -fc ...`), "
            "failing with `no such file or directory`; it cannot reproduce "
            "standalone against /usr/bin/zsh."
        ),
    },
    ("V14system", 3): {
        "category": "nondeterministic-timing",
        "reason": (
            "Timing race: background `zsystem flock` + `touch` + "
            "`zselect -t 100` (1s) races a foreground `zsystem flock -t 0.5` "
            "attempt to force exit status 2. Scheduling or load can let the "
            "background lock finish first, changing the status/output; "
            "upstream marks it `F:This timing test might fail due to process "
            "scheduling issues unrelated to zsh.`"
        ),
    },
    ("V14system", 4): {
        "category": "nondeterministic-timing",
        "reason": (
            "Timing race: background `zsystem flock` holds the file for a "
            "0.5s `zselect -t 50` and the foreground blocked lock measures "
            "elapsed `SECONDS` expecting 0.3..0.7 and prints a scheduling-"
            "dependent diagnostic to stderr; upstream marks it as a timing "
            "test that may fail from process scheduling."
        ),
    },
    ("V14system", 5): {
        "category": "nondeterministic-timing",
        "reason": (
            "Timing race: background 0.5s lock vs foreground 1s `zsystem "
            "flock -t 1` retry checks elapsed `SECONDS` in 0.8..1.2 and "
            "prints a scheduling-dependent diagnostic to stderr; upstream "
            "marks it as a timing test that may fail from process scheduling."
        ),
    },
    ("V14system", 6): {
        "category": "nondeterministic-timing",
        "reason": (
            "Timing race: background 0.25s lock vs foreground `zsystem flock "
            "-t 0.4 -i 0.1` checks elapsed `SECONDS` in 0.2..0.5 and prints "
            "a scheduling-dependent diagnostic to stderr; upstream marks it "
            "as a timing test that may fail from process scheduling."
        ),
    },
}

# P01 privileged-option tests all depend on the same super-user/setuid setup
# and the upstream configured build's config.h.
_P01_REASON = (
    "Requires super-user privileges (`EUID == 0`) or "
    "ZSH_TEST_UNPRIVILEGED_UID/GID plus real setuid/setgid transitions via "
    "Perl's `$<`/`$>`/`$(`/`$)` assignments, and reads upstream build "
    "`$ZTST_testdir/../config.h` for HAVE_SETRES?UID/HAVE_INITGROUPS. Running "
    "unprivileged without those env vars makes %prep set "
    "ZTST_unimplemented='PRIVILEGED tests require super-user privileges'; "
    "this host has no configured upstream config.h and the test cannot run "
    "unattended non-root."
)
for _p01_index in range(1, 9):
    EXCLUSIONS[("P01privileged", _p01_index)] = {
        "category": "needs-root",
        "reason": _P01_REASON,
    }
del _p01_index, _P01_REASON

# Cross-block state that a standalone block cannot obtain from its own chunk
# or the file's %prep section.  Values are setup code run with output
# suppressed, after %prep and before the chunk, in the same cwd as the chunk.

_V01_LOAD_ALL = (
    "mods=($zb_v01_mods)\n"
    "for m in $mods; do zmodload $m; done"
)

_V04_STATE = "zmodload -F zsh/datetime +p:EPOCHSECONDS -b:strftime"

_V05_STYLES = "\n".join([
    "zstyle ':ztst:context*' scalar-style other-scalar-value",
    "zstyle ':ztst:context:*' scalar-style second-scalar-value",
    "zstyle ':ztst:context:sub1' scalar-style scalar-value",
    "zstyle ':ztst:context:sub1' array-style array value elements 'with spaces'",
    "zstyle ':ztst:context*' boolean-style false",
    "zstyle ':ztst:context:sub1' boolean-style true",
])
_V05_EVAL = "\n".join([
    r"zstyle -e :ztst:\* eval-style 'reply=($something)'",
    "something=(one two three)",
])
_V05_STYLES_EVAL = _V05_STYLES + "\n" + _V05_EVAL
_V05_AFTER_BLOCK19 = _V05_STYLES_EVAL + "\n" + "zstyle -d :ztst:context:sub1"

_V11_TESTKEY = "\n".join([
    "ztie -d db/gdbm -f $dbfile dbase",
    "dbase[testkey]=testdata",
    "zuntie dbase",
])
_V11_BLOCK7 = "\n".join([
    "ztie -d db/gdbm -f $dbfile dbase",
    "dbase[testkey]=testdata",
    "dbase[testkey2]=testdata",
    "dbase[testkey3]=testdataxtestdata",
    "zuntie dbase",
])
# The explicit state helper for block 9 is defined separately below.
_V11_AFTER_BLOCK8 = "\n".join([
    "ztie -d db/gdbm -f $dbfile dbase",
    "dbase[testkey]=testdata",
    "dbase[testkey2]=testdata",
    "dbase[testkey3]=testdataxtestdata",
    "unset 'dbase[testkey2]'",
    "zuntie dbase",
])
_V11_A_TO_D = "\n".join([
    "ztie -d db/gdbm -f $dbfile dbase",
    "dbase=( a b c d )",
    "zuntie dbase",
])
_V11_UNICODE = "\n".join([
    "ztie -d db/gdbm -f $dbfile dbase",
    "dbase=( 漢字 漢字 )",
    "zuntie dbase",
])

SETUP_OVERRIDES: dict[tuple[str, int], str] = {
    # V01: %prep's module list normally comes from upstream config.modules,
    # which is absent from the read-only source checkout.  The prelude builds
    # `zb_v01_mods` from the installed module tree; per-block setup restores
    # only the loaded/autoloaded/alias state each chunk expects.
    ("V01zmodload", 3): "mods=($zb_v01_mods)",
    ("V01zmodload", 4): _V01_LOAD_ALL,
    ("V01zmodload", 15): "mods=($zb_v01_mods)\nzmodload zsh/example",
    ("V01zmodload", 16): (
        "mods=($zb_v01_mods)\n"
        "zmodload zsh/example\n"
        "zmodload -u zsh/example\n"
        "zmodload -ab zsh/example example\n"
        "builtin example"
    ),
    ("V01zmodload", 24): "mods=($zb_v01_mods)\nzmodload zsh/example",
    ("V01zmodload", 25): "mods=($zb_v01_mods)\nzmodload zsh/example",
    ("V01zmodload", 26): "mods=($zb_v01_mods)\nzmodload zsh/example",
    ("V01zmodload", 28): (
        "mods=($zb_v01_mods)\n"
        "zmodload zsh/example\n"
        "zmodload -A example=zsh/example"
    ),
    ("V01zmodload", 29): "zmodload -A example=zsh/example",
    ("V01zmodload", 30): _V01_LOAD_ALL,
    ("V01zmodload", 31): _V01_LOAD_ALL,
    ("V01zmodload", 34): "zmodload zsh/system",
    # V03: block 6 compares against `$pi` defined by block 1 with -g.
    ("V03mathfunc", 6): "float -gF 5 pi\n(( pi = 4 * atan(1.0) ))",
    # V04: carried zsh/datetime feature-state across sequential blocks.
    **{("V04features", i): _V04_STATE for i in (4, 5, 6, 7, 8, 9, 10, 11, 12)},
    ("V04features", 13): "zmodload zsh/datetime",
    ("V04features", 17): (
        "zmodload -F zsh/datetime +b:strftime +p:EPOCHREALTIME +p:epochtime"
    ),
    ("V04features", 19): "zmodload zsh/datetime",
    ("V04features", 22): (
        "zmodload -F zsh/datetime\n"
        "EPOCHSECONDS=(any old parameter)"
    ),
    # V05: zstyle definitions persist across upstream blocks.
    **{("V05styles", i): _V05_STYLES for i in range(3, 13)},
    ("V05styles", 14): _V05_STYLES_EVAL,
    ("V05styles", 15): _V05_STYLES,
    ("V05styles", 16): _V05_STYLES,
    ("V05styles", 17): _V05_STYLES_EVAL,
    ("V05styles", 18): _V05_STYLES_EVAL,
    ("V05styles", 19): _V05_STYLES_EVAL,
    ("V05styles", 20): _V05_AFTER_BLOCK19,
    # V11: the gdbm test reuses one database file across sequential blocks.
    ("V11db_gdbm", 3): (
        "ztie -d db/gdbm -f $dbfile dbase\nzuntie dbase"
    ),
    ("V11db_gdbm", 5): _V11_TESTKEY,
    ("V11db_gdbm", 8): _V11_BLOCK7,
    ("V11db_gdbm", 9): _V11_AFTER_BLOCK8,
    ("V11db_gdbm", 12): _V11_A_TO_D,
    ("V11db_gdbm", 13): _V11_A_TO_D,
    ("V11db_gdbm", 14): _V11_A_TO_D,
    ("V11db_gdbm", 20): _V11_A_TO_D,
    ("V11db_gdbm", 21): _V11_TESTKEY,
    ("V11db_gdbm", 26): _V11_UNICODE,
    ("V11db_gdbm", 27): _V11_UNICODE,
    ("V11db_gdbm", 28): "mkdir -p Test\ncd Test",
}

# Per-file setup replayed after the scratch cwd is ready and before %prep.
# ``__ZTST_UPSTREAM__`` is replaced with the resolved read-only Test/ path.
FILE_PRELUDE: dict[str, str] = {
    "V01zmodload": (
        "zmodload zsh/parameter\n"
        "zb_v01_mods=(zsh/main)\n"
        "for _zb_f in ${module_path[1]}/zsh/*.so(N) "
        "${module_path[1]}/zsh/*/*.so(N); do\n"
        "  _zb_m=${_zb_f#${module_path[1]}/}\n"
        "  zb_v01_mods+=(${_zb_m%.so})\n"
        "done\n"
        "unset _zb_f _zb_m\n"
    ),
    "V06parameter": (
        "ln -s \"$module_path[1]\" Modules\n"
    ),
    "V07pcre": (
        "unset -m 'LC_*'\n"
        "export LANG=C\n"
        "ZTST_find_UTF8 () {\n"
        "  setopt multibyte\n"
        "  local langs=(en_{US,GB}.{UTF-,utf}8 en.UTF-8\n"
        "               ${(M)$(locale -a 2>/dev/null):#*.(utf8|UTF-8)})\n"
        "  for LANG in $langs; do\n"
        "    if [[ é = ? ]]; then\n"
        "      echo $LANG\n"
        "      return\n"
        "    fi\n"
        "  done\n"
        "}\n"
    ),
}

CELL01 = "$ZTST_testdir/../Src/zsh"
CHILD_REPLACEMENT = '"${ZB_ZSH:-%s}"'

# Upstream also uses a bare "-" status (with optional flags) meaning "ignore
# exit status"; ztst_matrix.STATUS_RE only matches numeric statuses.
STAGE6_STATUS_RE = re.compile(r"^(?P<status>-|-?\d+)(?P<flags>[A-Za-z]*):(?P<desc>.*)$")

CHILD_REPLACEMENT = '"${ZB_ZSH:-%s}"'


def find_ztst_dir(explicit: str = "") -> Path:
    return base.find_ztst_dir(explicit)


# ───────────────────────── raw-byte-safe ztst parsing ──────────────────────

def parse_ztst_raw(path: Path, file_id: str, area: str) -> tuple[list[str], list[base.Block]]:
    """Parse one .ztst file, preserving non-UTF-8 bytes via surrogateescape.

    Mirrors ``tools/ztst_matrix.parse_ztst`` (same chunk/expectation rules),
    but reads raw bytes so upstream chunks and expectations with non-UTF-8
    bytes are emitted byte-for-byte.
    """
    text = path.read_bytes().decode("utf-8", "surrogateescape")
    lines = text.splitlines()
    ranges = base._section_ranges(lines)

    prep_lines: list[str] = []
    if "prep" in ranges:
        a, b = ranges["prep"]
        prep_lines = lines[a:b]

    if "test" not in ranges:
        return prep_lines, []
    t0, t1 = ranges["test"]

    status_hits: list[tuple[int, re.Match[str]]] = []
    for i in range(t0, t1):
        m = STAGE6_STATUS_RE.match(lines[i])
        if m:
            status_hits.append((i, m))

    blocks: list[base.Block] = []
    for idx, (s, sm) in enumerate(status_hits, start=1):
        code_idx: list[int] = []
        j = s - 1
        while j >= t0:
            line = lines[j]
            if base.CODE_RE.match(line):
                code_idx.append(j)
                j -= 1
            elif line.startswith("#"):
                j -= 1
            elif line.strip() == "":
                break
            else:
                break
        code_idx.reverse()
        code_lines = [lines[k] for k in code_idx]

        block = base.Block(
            file_stem=path.stem,
            file_id=file_id,
            area=area,
            index=idx,
            code_start_line=(code_idx[0] + 1) if code_idx else (s + 1),
            status_line=s + 1,
            status=sm.group("status"),
            flags=sm.group("flags"),
            description=sm.group("desc").strip(),
            code_lines=code_lines,
        )
        if not code_lines:
            block.parse_warnings.append("empty code chunk")

        k = s + 1
        while k < t1:
            line = lines[k]
            if line.strip() == "":
                break
            if line.startswith("#"):
                k += 1
                continue
            if base.CODE_RE.match(line) or STAGE6_STATUS_RE.match(line) or base.SECTION_RE.match(line):
                break
            if line.startswith("*>"):
                block.stdout_pattern = True
                block.stdout.append(line[2:])
            elif line.startswith("*?"):
                block.stderr_pattern = True
                block.stderr.append(line[2:])
            elif line.startswith(">"):
                block.stdout.append(line[1:])
            elif line.startswith("?"):
                block.stderr.append(line[1:])
            elif line.startswith("<"):
                block.stdin.append(line[1:])
            elif line.startswith("F:"):
                block.failmsg.append(line[2:])
            else:
                block.parse_warnings.append(
                    f"unparsed expectation line {k+1}: {line[:80]!r}")
            k += 1
        blocks.append(block)

    return prep_lines, blocks


def json_safe(value: Any) -> Any:
    """Make possibly-surrogate-escaped metadata safe for UTF-8 JSON."""
    if isinstance(value, str):
        if any(0xDC80 <= ord(c) <= 0xDCFF for c in value):
            return value.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
        return value
    if isinstance(value, list):
        return [json_safe(v) for v in value]
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    return value


def exclusions_for(block: base.Block) -> dict[str, str] | None:
    return EXCLUSIONS.get((block.file_stem, block.index))


def analyze(block: base.Block) -> tuple[list[str], list[str], list[str]]:
    tags, mechanisms, mech_notes = base.analyze(block)
    code = "\n".join(block.code_lines)
    real_child = (
        CELL01 in code
        or "$ZTST_exe" in code
        or bool(re.search(r"(?<![A-Za-z0-9_./-])zsh\s+-f\b", code))
    )
    if not real_child:
        tags = [t for t in tags if t != "child-shell"]
        mechanisms = [m for m in mechanisms if m != "child-shell"]
    return tags, mechanisms, mech_notes


# ───────────────────────── script rendering ────────────────────────────────

ZTST_EXE_EXPR = "${${ZTST_exe##[^/]*}:-$ZTST_testdir/$ZTST_exe}"


def _rewrite_child_shell(code: str, oracle: str) -> str:
    repl = CHILD_REPLACEMENT % oracle
    code = code.replace(CELL01, repl)
    code = code.replace(ZTST_EXE_EXPR, repl)
    code = code.replace("$ZTST_exe", repl)
    return code


def _write_text_raw(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8", "surrogateescape"))


def render_case(block: base.Block, prep_lines: list[str], oracle: str,
                ztst_dir: Path) -> str:
    tags, mechanisms, _ = analyze(block)
    setup = SETUP_OVERRIDES.get((block.file_stem, block.index), "")
    file_prelude = FILE_PRELUDE.get(block.file_stem, "")
    if file_prelude:
        file_prelude = file_prelude.replace(
            "__ZTST_UPSTREAM__", shlex.quote(str(ztst_dir)))

    code = "\n".join(block.code_lines)
    code = _rewrite_child_shell(code, oracle)
    prep = "\n".join(prep_lines)
    prep = _rewrite_child_shell(prep, oracle).strip("\n")
    stdin_body = "\n".join(block.stdin)

    chunk_delim = "ZB_ZTST_CHUNK_7F3A"
    stdin_delim = "ZB_ZTST_STDIN_9C21"
    assert chunk_delim not in code, f"chunk delimiter collision {block.case_id}"
    assert stdin_delim not in stdin_body, f"stdin delimiter collision {block.case_id}"

    header = [
        "#!/usr/bin/env zsh",
        "# AUTO-GENERATED by tools/ztst_matrix_stage6.py - do not edit by hand.",
        f"# source: zsh-source/Test/{block.file_stem}.ztst "
        f"block {block.index} (status line {block.status_line}, "
        f"code starts line {block.code_start_line})",
        f"# ztst expectation: status={block.status} flags={block.flags or '-'} "
        f"stdout_lines={len(block.stdout)} stderr_lines={len(block.stderr)} "
        f"stdin_lines={len(block.stdin)}"
        + (" [stdout pattern]" if block.stdout_pattern else "")
        + (" [stderr pattern]" if block.stderr_pattern else ""),
        f"# description: {block.description}",
        f"# feature tags: {', '.join(tags) if tags else '(none)'}",
        f"# mechanisms: {', '.join(mechanisms) if mechanisms else '(none)'}",
        "#",
        "# Standalone reproduction.  Runs the upstream chunk through eval so",
        "# zsh error locations stay '(eval):N', exactly like Test/ztst.zsh.",
        "# All filesystem work happens in a private mktemp directory.",
    ]

    parts: list[str] = ["\n".join(header), ""]
    parts.append("emulate -R zsh")
    parts.append('zb_scratch=$(mktemp -d "${TMPDIR:-/tmp}/zb-ztst-XXXXXX") || exit 90')
    parts.append('zb_stdin_file=$(mktemp "${TMPDIR:-/tmp}/zb-ztst-in-XXXXXX") || exit 92')
    parts.append(
        "trap 'chmod -R u+rwx \"$zb_scratch\" 2>/dev/null; "
        "command rm -rf \"$zb_scratch\" 2>/dev/null; "
        "command rm -f \"$zb_stdin_file\" 2>/dev/null' EXIT")
    parts.append('cd "$zb_scratch" || exit 91')
    parts.append("exec {ZTST_fd}>/dev/null")
    parts.append("")
    if file_prelude.strip():
        parts.append("# ── per-file harness compatibility setup ──")
        parts.append("{")
        parts.append(file_prelude)
        parts.append("} >/dev/null 2>&1")
        parts.append("")
    parts.append("# ── %prep (ztst suppresses prep output) ──")
    parts.append("{")
    if prep.strip():
        parts.append(prep)
    parts.append("} >/dev/null 2>&1")
    parts.append("")
    if setup.strip():
        parts.append("# ── carried-state setup (cross-block dependency; see matrix) ──")
        parts.append("{")
        parts.append(setup)
        parts.append("} >/dev/null 2>&1")
        parts.append("")
    parts.append("# ── stdin for the chunk (ztst '<' directives) ──")
    parts.append(f"cat >| \"$zb_stdin_file\" <<'{stdin_delim}'")
    if stdin_body:
        parts.append(stdin_body)
    parts.append(stdin_delim)
    parts.append("")
    parts.append("# ── upstream test chunk, verbatim indentation preserved ──")
    parts.append("# ztst runs the chunk from ZTST_test -> ZTST_execchunk -> an")
    parts.append("# anonymous function with localloops unset; replicate that")
    parts.append("# function stack (typeset becomes local, eval context matches).")
    parts.append("zb_exec() {")
    parts.append("() {")
    parts.append("unsetopt localloops")
    parts.append('eval "$(cat <<\'' + chunk_delim + "'")
    parts.append(code)
    parts.append(chunk_delim)
    parts.append(')"')
    parts.append('} < "$zb_stdin_file"')
    parts.append("}")
    parts.append("zb_test() { zb_exec; }")
    parts.append("zb_test")
    parts.append("zb_rc=$?")
    parts.append("exit $zb_rc")
    parts.append("")
    return "\n".join(parts)


# ───────────────────────── clean-env runner ────────────────────────────────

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
        env = base.clean_env(home, tmp, str(Path(shell).resolve()))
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


# ───────────────────────── sidecars ────────────────────────────────────────

def sidecar_path_for(script: Path) -> Path:
    return script.with_suffix(".expected.json")


def write_sidecar(block: base.Block, run: dict[str, Any], oracle: str,
                  cases_dir: Path) -> Path:
    script = cases_dir / block.script_name
    sp = sidecar_path_for(script)
    payload = {
        "schema": "zshblood-ztst-case/1",
        "case_id": block.case_id,
        "script": block.script_name,
        "source": {
            "file": f"{block.file_stem}.ztst",
            "block": block.index,
            "status_line": block.status_line,
            "code_start_line": block.code_start_line,
        },
        "ztst": json_safe({
            "status": block.status,
            "flags": block.flags,
            "description": block.description,
            "stdout": block.stdout,
            "stderr": block.stderr,
            "stdin": block.stdin,
            "stdout_pattern": block.stdout_pattern,
            "stderr_pattern": block.stderr_pattern,
        }),
        "oracle": {
            "shell": oracle,
            "version": base.zsh_version(oracle),
            "exit": run["exit"],
            "timed_out": run["timed_out"],
            "stdout": run["stdout"].decode("utf-8", "replace"),
            "stderr": run["stderr"].decode("utf-8", "replace"),
            "stdout_b64": base64.b64encode(run["stdout"]).decode("ascii"),
            "stderr_b64": base64.b64encode(run["stderr"]).decode("ascii"),
        },
    }
    sp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                  encoding="utf-8")
    return sp


def load_sidecar(block: base.Block, cases_dir: Path) -> dict[str, Any] | None:
    sp = cases_dir / block.sidecar_name
    if not sp.is_file():
        return None
    try:
        return json.loads(sp.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


# ───────────────────────── normalization ───────────────────────────────────

SANDBOX_PATH_RE = re.compile(r"(?:/[A-Za-z0-9_.+-]+)*/zb-ztst-[A-Za-z0-9_-]+")
MKTEMP_NAME_RE = re.compile(r"(?<=/)(?:tmp|exit)[A-Za-z0-9]{6}\b")
NOSUCH_PID_RE = re.compile(r"nosuchcommand\d+")


def normalize_stream(data: bytes, shell: str) -> str:
    text = data.decode("latin-1")
    text = SANDBOX_PATH_RE.sub("<SANDBOX>", text)
    # zsh's mktemp-style TMPPREFIX files and $$ in a missing-command name are
    # inherently random between runs; collapse only those concrete patterns.
    text = MKTEMP_NAME_RE.sub("<MKTEMP>", text)
    text = NOSUCH_PID_RE.sub("nosuchcommand<PID>", text)
    if shell:
        resolved = str(Path(shell).resolve())
        base_name = Path(shell).name
        text = text.replace(resolved, "<SHELL>")
        if base_name and base_name != "zsh":
            text = re.sub(
                r"(?m)(?<![\w./-])" + re.escape(base_name) + r"(?=:)",
                "zsh",
                text,
            )
            text = re.sub(
                r"(?<![\w./-])" + re.escape(base_name) + r"(?=\s+\[)",
                "zsh",
                text,
            )
    return text


# ───────────────────────── fidelity (upstream expectation) ────────────────

def _zsh_pattern_to_regex(pat: str) -> str:
    """Convert an extendedglob pattern line to a regex (groups/alts aware)."""
    out: list[str] = []
    i = 0
    n = len(pat)
    while i < n:
        c = pat[i]
        if c == "\\":
            if i + 1 < n:
                out.append(re.escape(pat[i + 1]))
                i += 2
            else:
                out.append(re.escape("\\"))
                i += 1
            continue
        if c == "*":
            out.append(".*")
            i += 1
            continue
        if c == "?":
            out.append(".")
            i += 1
            continue
        if c == "[":
            j = i + 1
            if j < n and pat[j] in "!^":
                j += 1
            if j < n and pat[j] == "]":
                j += 1
            while j < n and pat[j] != "]":
                j += 1
            if j >= n:
                out.append(re.escape(c))
                i += 1
                continue
            cls = pat[i + 1:j]
            if cls.startswith("!"):
                cls = "^" + cls[1:]
            out.append("[" + cls.replace("\\", "\\\\") + "]")
            i = j + 1
            continue
        if c == "<" and i + 1 < n:
            # zsh numeric range globs: <-> (any integer) and <N-M>.
            j = i + 1
            if pat[j] == "-" and j + 1 < n and pat[j + 1] == ">":
                out.append("[0-9]+")
                i = j + 2
                continue
            k = j
            while k < n and pat[k].isdigit():
                k += 1
            if k > j and k < n and pat[k] == "-":
                k += 1
                m = k
                while m < n and pat[m].isdigit():
                    m += 1
                if m < n and pat[m] == ">":
                    lo = pat[j:k - 1] or "0"
                    hi = pat[k:m] or ""
                    out.append(f"[{lo[0]}-{hi[0]}]" if len(lo) == 1 and len(hi) == 1
                               else r"[0-9]+")
                    i = m + 1
                    continue
        if c == "(":
            depth = 1
            j = i + 1
            alts: list[str] = []
            start = i + 1
            while j < n and depth:
                if pat[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if pat[j] == "(":
                    depth += 1
                elif pat[j] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                elif pat[j] == "|" and depth == 1:
                    alts.append(pat[start:j])
                    start = j + 1
                j += 1
            if j < n and depth == 0:
                alts.append(pat[start:j])
                out.append("(?:" + "|".join(_zsh_pattern_to_regex(a) for a in alts) + ")")
                i = j + 1
                continue
            out.append(re.escape(c))
            i += 1
            continue
        out.append(re.escape(c))
        i += 1
    return "".join(out)


def pattern_match_lines_s3(patterns: list[str], actual: bytes) -> tuple[bool, str]:
    # Match zsh's `(f@)` splitting used by ztst.zsh: a trailing newline is
    # removed, and an empty stream is one empty line (so pattern `*` matches).
    text = actual.decode("utf-8", "replace")
    if text.endswith("\n"):
        actual_lines = text[:-1].split("\n")
    else:
        actual_lines = text.split("\n")
    if len(patterns) != len(actual_lines):
        return False, f"line count {len(actual_lines)} != expected {len(patterns)}"
    for i, (pat, got) in enumerate(zip(patterns, actual_lines), start=1):
        if re.fullmatch(_zsh_pattern_to_regex(pat), got):
            continue
        return False, f"line {i} pattern {pat!r} did not match {got!r}"
    return True, ""


def _q_template_to_regex_full(template: str) -> str:
    """Convert a ztst q-flag expected block (newline-joined) to a full regex.

    Every runtime expansion ($var, ${...}, $(...), backticks) becomes a
    non-greedy wildcard that may span newlines; everything else is literal.
    """
    out = [r"\A"]
    i = 0
    n = len(template)
    while i < n:
        c = template[i]
        if c == "$" and i + 1 < n:
            nxt = template[i + 1]
            if nxt == "(":
                depth = 1
                j = i + 2
                while j < n and depth:
                    if template[j] == "\\" and j + 1 < n:
                        j += 2
                        continue
                    if template[j] == "(":
                        depth += 1
                    elif template[j] == ")":
                        depth -= 1
                    j += 1
                if depth == 0:
                    out.append(r"[\s\S]*?")
                    i = j
                    continue
            if nxt == "{":
                depth = 1
                j = i + 2
                while j < n and depth:
                    if template[j] == "\\" and j + 1 < n:
                        j += 2
                        continue
                    if template[j] == "{":
                        depth += 1
                    elif template[j] == "}":
                        depth -= 1
                    j += 1
                if depth == 0:
                    out.append(r"[\s\S]*?")
                    i = j
                    continue
            m = re.match(r"\$[A-Za-z_][A-Za-z0-9_]*", template[i:])
            if m:
                out.append(r"[\s\S]*?")
                i += m.end()
                continue
            m = re.match(r"\$[?#@*!$0-9-]", template[i:])
            if m:
                out.append(r"[\s\S]*?")
                i += m.end()
                continue
        if c == "`":
            j = template.find("`", i + 1)
            if j != -1:
                out.append(r"[\s\S]*?")
                i = j + 1
                continue
        out.append(re.escape(c))
        i += 1
    out.append(r"\Z")
    return "".join(out)


def q_template_match_full(templates: list[str], actual: bytes) -> tuple[bool, str]:
    if not templates:
        return actual == b"", ""
    expected = "\n".join(templates) + "\n"
    text = actual.decode("utf-8", "replace")
    rx = _q_template_to_regex_full(expected)
    if re.fullmatch(rx, text):
        return True, ""
    return False, f"q-template did not match {text[:120]!r}"


def assess_fidelity(block: base.Block, sidecar: dict[str, Any]) -> dict[str, Any]:
    """Upstream-expectation fidelity with stage-3 matcher improvements."""
    res = base.assess_fidelity(block, sidecar)
    ora = sidecar["oracle"]
    actual_exit = int(ora["exit"])
    actual_out = base64.b64decode(ora["stdout_b64"])
    actual_err = base64.b64decode(ora["stderr_b64"])

    label = res["label"]
    # q-flag templates can contain multiline command substitutions such as
    # $(functions); retry the whole stream before calling it a mismatch.
    if "q" in block.flags and label == "q-mismatch":
        status_ok = block.status == "-" or int(block.status) == actual_exit
        out_ok, _ = q_template_match_full(block.stdout, actual_out) if not (
            "d" in block.flags) else (True, "")
        err_ok, _ = q_template_match_full(block.stderr, actual_err) if not (
            "D" in block.flags) else (True, "")
        if status_ok and out_ok and err_ok:
            label = "q-match"
    # Improve pattern matching for extendedglob alternation groups.
    if label == "mismatch" and (block.stdout_pattern or block.stderr_pattern):
        status_ok = block.status == "-" or int(block.status) == actual_exit
        out_ok = True
        err_ok = True
        if block.stdout_pattern and "d" not in block.flags:
            out_ok, _ = pattern_match_lines_s3(block.stdout, actual_out)
        if block.stderr_pattern and "D" not in block.flags:
            err_ok, _ = pattern_match_lines_s3(block.stderr, actual_err)
        if status_ok and out_ok and err_ok:
            label = "pattern-match"
    if "f" in block.flags:
        if label in ("exact", "q-match", "pattern-match"):
            label = "f-unexpected-match"
        else:
            label = "f-xfail"
    out = dict(res)
    out["label"] = label
    out["setup_override"] = (block.file_stem, block.index) in SETUP_OVERRIDES
    return out


# ───────────────────────── case collection ────────────────────────────────

def collect(ztst_dir: Path) -> tuple[list[tuple[base.Block, list[str]]],
                                      list[tuple[base.Block, dict[str, str]]],
                                      list[str]]:
    extracted: list[tuple[base.Block, list[str]]] = []
    excluded: list[tuple[base.Block, dict[str, str]]] = []
    warnings: list[str] = []
    for stem, fid, area, _title in SLICE:
        path = ztst_dir / f"{stem}.ztst"
        if not path.is_file():
            warnings.append(f"missing {path}")
            continue
        prep, blocks = parse_ztst_raw(path, fid, area)
        for b in blocks:
            for w in b.parse_warnings:
                warnings.append(f"{stem}#{b.index}: {w}")
            ex = exclusions_for(b)
            if ex is not None:
                excluded.append((b, ex))
            else:
                extracted.append((b, prep))
    return extracted, excluded, warnings


# ───────────────────────── validation ──────────────────────────────────────

def validate_one(shell: str, block: base.Block, timeout: float,
                 cases_dir: Path, repeat: int = 2) -> dict[str, Any]:
    script = cases_dir / block.script_name
    sidecar = load_sidecar(block, cases_dir)
    if sidecar is None:
        return {"case": block.case_id, "status": "missing-sidecar",
                "fields": ["sidecar"], "detail": "",
                "repeat_count": repeat, "deterministic": False}
    if not script.is_file():
        return {"case": block.case_id, "status": "missing-script",
                "fields": ["script"], "detail": "",
                "repeat_count": repeat, "deterministic": False}
    repeat = max(2, repeat)
    runs = [run_case(shell, script, timeout) for _ in range(repeat)]
    run = runs[0]
    ora = sidecar["oracle"]
    exp_exit = int(ora["exit"])
    exp_out_raw = base64.b64decode(ora["stdout_b64"])
    exp_err_raw = base64.b64decode(ora["stderr_b64"])
    exp_out = normalize_stream(exp_out_raw, DEFAULT_ORACLE)
    exp_err = normalize_stream(exp_err_raw, DEFAULT_ORACLE)
    act_out = normalize_stream(run["stdout"], shell)
    act_err = normalize_stream(run["stderr"], shell)
    fields: list[str] = []
    if run["timed_out"]:
        fields.append("timeout")
    if run["exit"] != exp_exit:
        fields.append("exit")
    if act_out != exp_out:
        fields.append("stdout")
    if act_err != exp_err:
        fields.append("stderr")
    deterministic = True
    det_detail = ""
    for i, extra in enumerate(runs[1:], start=2):
        extra_out = normalize_stream(extra["stdout"], shell)
        extra_err = normalize_stream(extra["stderr"], shell)
        if (extra["timed_out"] != run["timed_out"]
                or extra["exit"] != run["exit"]
                or extra_out != act_out
                or extra_err != act_err):
            deterministic = False
            det_detail = (
                f" repeat {i} differs: exit {run['exit']}->{extra['exit']} "
                f"stdout {act_out[:120]!r}->{extra_out[:120]!r} "
                f"stderr {act_err[:120]!r}->{extra_err[:120]!r}"
            )
            break
    if not deterministic:
        fields.append("nondeterministic")
    status = "pass" if not fields else "fail"
    detail = ""
    if "stdout" in fields:
        detail += f" stdout exp={exp_out[:200]!r} got={act_out[:200]!r}"
    if "stderr" in fields:
        detail += f" stderr exp={exp_err[:200]!r} got={act_err[:200]!r}"
    if "exit" in fields:
        detail += f" exit exp={exp_exit} got={run['exit']}"
    if not deterministic:
        detail += det_detail
    return {
        "case": block.case_id,
        "script": block.script_name,
        "source": f"{block.file_stem}.ztst#{block.index}",
        "status": status,
        "fields": fields,
        "expected_exit": exp_exit,
        "actual_exit": run["exit"],
        "timed_out": run["timed_out"],
        "repeat_count": repeat,
        "deterministic": deterministic,
        "detail": detail.strip()[:1000],
    }


def run_validation(shell: str, timeout: float,
                   extracted: list[tuple[base.Block, list[str]]],
                   cases_dir: Path, repeat: int = 2) -> dict[str, Any]:
    results = [
        validate_one(shell, b, timeout, cases_dir, repeat)
        for b, _ in extracted
    ]
    passed = sum(1 for r in results if r["status"] == "pass")
    failed = sum(1 for r in results if r["status"] == "fail")
    missing = sum(1 for r in results if r["status"].startswith("missing"))
    det_pass = sum(1 for r in results if r.get("deterministic"))
    det_fail = sum(1 for r in results if not r.get("deterministic"))
    per_file: dict[str, dict[str, int]] = {}
    for (b, _), r in zip(extracted, results):
        d = per_file.setdefault(b.file_id, {"total": 0, "pass": 0, "fail": 0, "missing": 0})
        d["total"] += 1
        if r["status"] == "pass":
            d["pass"] += 1
        elif r["status"] == "fail":
            d["fail"] += 1
        else:
            d["missing"] += 1
    is_oracle = (
        Path(shell).resolve() == Path(DEFAULT_ORACLE).resolve()
        or os.path.realpath(shell) == os.path.realpath(DEFAULT_ORACLE)
    )
    return {
        "schema": "zshblood-ztst-validation-stage6/1",
        "shell": str(Path(shell).resolve()),
        "shell_version": base.zsh_version(shell),
        "mode": "oracle-self-check" if is_oracle else "differential",
        "repeat": repeat,
        "total": len(results),
        "passed": passed,
        "failed": failed,
        "missing": missing,
        "determinism_pass": det_pass,
        "determinism_fail": det_fail,
        "per_file": per_file,
        "results": results,
    }


# ───────────────────────── language subcommands ────────────────────────────

def _clean_generated(cases_dir: Path, valid: set[str]) -> None:
    prefixes = tuple(stem + "-" for stem, _fid, _area, _title in SLICE)
    for p in sorted(cases_dir.glob("*")):
        if not p.name.startswith(prefixes):
            continue
        if not (p.suffix == ".sh" or p.name.endswith(".expected.json")):
            continue
        if p.name not in valid:
            p.unlink()


def cmd_extract(args: argparse.Namespace) -> int:
    ztst_dir = find_ztst_dir(args.ztst_dir)
    cases_dir = Path(args.cases_dir).resolve()
    extracted, excluded, warnings = collect(ztst_dir)
    cases_dir.mkdir(parents=True, exist_ok=True)
    for block, prep in extracted:
        script = cases_dir / block.script_name
        _write_text_raw(script, render_case(block, prep, args.oracle, ztst_dir))
        os.chmod(script, 0o755)
    valid = {b.script_name for b, _ in extracted} | {b.sidecar_name for b, _ in extracted}
    if getattr(args, "prune", False):
        _clean_generated(cases_dir, valid)
    print(f"extract: {len(extracted)} cases written to {cases_dir} "
          f"({len(excluded)} excluded)")
    for b, ex in excluded:
        print(f"excluded: {b.file_id}#{b.index} [{ex['category']}] "
              f"{b.description}: {ex['reason']}")
    for w in warnings:
        print(f"extract warning: {w}", file=sys.stderr)
    return 0


def cmd_capture(args: argparse.Namespace) -> int:
    ztst_dir = find_ztst_dir(args.ztst_dir)
    cases_dir = Path(args.cases_dir).resolve()
    oracle = args.oracle
    if not Path(oracle).is_file():
        print(f"capture: oracle shell not found: {oracle}", file=sys.stderr)
        return 2
    extracted, excluded, _ = collect(ztst_dir)
    cases_dir.mkdir(parents=True, exist_ok=True)
    ok = 0
    for block, prep in extracted:
        script = cases_dir / block.script_name
        if not script.is_file():
            _write_text_raw(script, render_case(block, prep, oracle, ztst_dir))
            os.chmod(script, 0o755)
        run = run_case(oracle, script, args.timeout)
        write_sidecar(block, run, oracle, cases_dir)
        if not run["timed_out"]:
            ok += 1
        else:
            print(f"capture TIMEOUT {block.script_name}", file=sys.stderr)
    print(f"capture: {ok}/{len(extracted)} cases captured from {oracle} "
          f"({base.zsh_version(oracle)}); excluded={len(excluded)}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    ztst_dir = find_ztst_dir(args.ztst_dir)
    cases_dir = Path(args.cases_dir).resolve()
    shell = args.shell
    if not Path(shell).is_file():
        print(f"validate: shell not found: {shell}", file=sys.stderr)
        return 2
    extracted, _excluded, _ = collect(ztst_dir)
    report = run_validation(
        shell, args.timeout, extracted, cases_dir, getattr(args, "repeat", 2))
    for r in report["results"]:
        if r["status"] != "pass":
            print(f"  {r['status'].upper():7s} {r['case']} {r.get('detail','')[:160]}")
    print(f"validate: shell={shell} ({report['shell_version']}) "
          f"mode={report['mode']} repeat={report['repeat']}")
    for fid in sorted(report["per_file"]):
        d = report["per_file"][fid]
        print(f"  {fid}: {d['pass']}/{d['total']} pass "
              f"({d['fail']} fail, {d['missing']} missing)")
    print(f"validate: TOTAL {report['passed']}/{report['total']} pass, "
          f"{report['failed']} fail, {report['missing']} missing; "
          f"determinism {report['determinism_pass']}/{report['total']} pass, "
          f"{report['determinism_fail']} fail (repeat={report['repeat']})")
    if args.json:
        jp = Path(args.json)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
        print(f"validate: report -> {jp}")
    ok = (report["failed"] == 0 and report["missing"] == 0
          and report["determinism_fail"] == 0)
    return 0 if ok else 1


# ───────────────────────── matrix generation ───────────────────────────────

def build_matrix(ztst_dir: Path, validation_shell: str, timeout: float,
                 cases_dir: Path, repeat: int = 2) -> dict[str, Any]:
    extracted, excluded, warnings = collect(ztst_dir)
    validation = run_validation(
        validation_shell, timeout, extracted, cases_dir, repeat)
    val_by_case = {r["case"]: r for r in validation["results"]}
    excluded_by_key = {(b.file_stem, b.index): ex for b, ex in excluded}

    files_summary: list[dict[str, Any]] = []
    matrix_blocks: list[dict[str, Any]] = []
    all_blocks: list[base.Block] = []
    for stem, fid, area, title in SLICE:
        path = ztst_dir / f"{stem}.ztst"
        prep, parsed = parse_ztst_raw(path, fid, area) if path.is_file() else ([], [])
        all_blocks.extend(parsed)
        file_tag_counts: dict[str, int] = {}
        extracted_count = 0
        excluded_count = 0
        sidecar_count = 0
        vpass = 0
        fidelity_totals: dict[str, int] = {}
        for b in parsed:
            tags, mechanisms, _ = analyze(b)
            ex = excluded_by_key.get((stem, b.index))
            sc = load_sidecar(b, cases_dir) if ex is None else None
            fid_label = "no-sidecar"
            fidelity: dict[str, Any] | None = None
            vr = val_by_case.get(b.case_id) if ex is None else None
            if ex is not None:
                excluded_count += 1
                fid_label = "excluded"
            else:
                extracted_count += 1
                if sc is not None:
                    sidecar_count += 1
                    fidelity = assess_fidelity(b, sc)
                    fid_label = fidelity["label"]
                if vr is not None and vr["status"] == "pass":
                    vpass += 1
                for t in tags:
                    file_tag_counts[t] = file_tag_counts.get(t, 0) + 1
            fidelity_totals[fid_label] = fidelity_totals.get(fid_label, 0) + 1
            code_text = "\n".join(b.code_lines)
            interactive = bool(re.search(
                r"\bzle\b|\bvared\b|\bcomp(init|add|def)\b|\bzpty\b|"
                r"read -[A-Za-z]*[ekq]|history|fc -[a-zA-Z]*[slw]",
                code_text))
            module_dependent = (
                (ex is not None and ex.get("category") == "module-dependent")
                or bool(
                    re.search(r"\bzmodload\b", code_text)
                    or "zsh/stat" in code_text or "zsh/regex" in code_text
                    or "zsh/rlimits" in code_text or "zsh/system" in code_text
                    or "zsh/zpty" in code_text))
            matrix_blocks.append({
                "file": fid,
                "file_stem": stem,
                "file_title": title,
                "area": area,
                "index": b.index,
                "case_id": b.case_id,
                "script": b.script_name,
                "sidecar": b.sidecar_name,
                "description": b.description,
                "ztst_status": b.status,
                "ztst_flags": b.flags,
                "ztst_stdout_lines": len(b.stdout),
                "ztst_stderr_lines": len(b.stderr),
                "ztst_stdin_lines": len(b.stdin),
                "stdout_pattern": b.stdout_pattern,
                "stderr_pattern": b.stderr_pattern,
                "features": tags,
                "mechanisms": mechanisms,
                "interactive": interactive,
                "module_dependent": module_dependent,
                "child_shell": (CELL01 in code_text or "$ZTST_exe" in code_text),
                "setup_override": (stem, b.index) in SETUP_OVERRIDES,
                "excluded": ex is not None,
                "exclusion": ex,
                "oracle_sidecar": sc is not None,
                "validation_status": vr["status"] if vr else ("excluded" if ex else "not-validated"),
                "validation_fields": vr.get("fields", []) if vr else [],
                "deterministic": vr.get("deterministic") if vr else None,
                "repeat_count": vr.get("repeat_count") if vr else None,
                "fidelity": fidelity,
                "source_lines": [b.code_start_line, b.status_line],
            })
        top_tags = sorted(file_tag_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        files_summary.append({
            "file": fid,
            "stem": stem,
            "area": area,
            "title": title,
            "blocks": len(parsed),
            "extracted": extracted_count,
            "excluded": excluded_count,
            "sidecars": sidecar_count,
            "validation_pass": vpass,
            "determinism_pass": sum(
                1 for mb in matrix_blocks
                if mb["file"] == fid and mb["deterministic"]),
            "fidelity": fidelity_totals,
            "feature_tags": dict(top_tags),
            "top_tags": [{"tag": t, "count": c} for t, c in top_tags[:8]],
        })

    tag_counts: dict[str, list[str]] = {}
    for mb in matrix_blocks:
        if mb["excluded"]:
            continue
        for t in mb["features"]:
            tag_counts.setdefault(t, []).append(f"{mb['file']}#{mb['index']}")
    feature_rollup = [
        {"tag": t, "count": len(ids), "blocks": ids}
        for t, ids in sorted(tag_counts.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]

    exclusions_out: list[dict[str, Any]] = []
    for b, ex in excluded:
        exclusions_out.append({
            "file": b.file_id,
            "file_stem": b.file_stem,
            "index": b.index,
            "block_id": f"{b.file_id}#{b.index}",
            "case_id": b.case_id,
            "description": b.description,
            "category": ex["category"],
            "reason": ex["reason"],
            "ztst_status": b.status,
            "ztst_flags": b.flags,
            "source_lines": [b.code_start_line, b.status_line],
            "blocks": b.code_lines,
        })

    totals = {
        "blocks": len(all_blocks),
        "extracted": len(extracted),
        "excluded": len(excluded),
        "sidecars": sum(1 for mb in matrix_blocks if mb["oracle_sidecar"]),
        "validation_pass": sum(
            1 for mb in matrix_blocks if mb["validation_status"] == "pass"),
        "validation_fail": sum(
            1 for mb in matrix_blocks if mb["validation_status"] == "fail"),
        "setup_overrides": sum(1 for mb in matrix_blocks if mb["setup_override"]),
        "child_shell": sum(1 for mb in matrix_blocks if mb["child_shell"]),
        "module_dependent_excluded": sum(
            1 for mb in matrix_blocks if mb["excluded"] and mb["module_dependent"]),
        "determinism_pass": validation["determinism_pass"],
        "determinism_fail": validation["determinism_fail"],
        "repeat": validation["repeat"],
    }
    fidelity_totals_all: dict[str, int] = {}
    for mb in matrix_blocks:
        lab = mb["fidelity"]["label"] if mb["fidelity"] else (
            "excluded" if mb["excluded"] else "no-sidecar")
        fidelity_totals_all[lab] = fidelity_totals_all.get(lab, 0) + 1

    return {
        "schema": "zshblood-ztst-matrix-stage6/1",
        "generated_by": "tools/ztst_matrix_stage6.py",
        "ztst_dir": str(ztst_dir),
        "oracle": DEFAULT_ORACLE,
        "oracle_version": base.zsh_version(DEFAULT_ORACLE),
        "validation_shell": validation["shell"],
        "validation_mode": validation["mode"],
        "validation": validation,
        "totals": totals,
        "fidelity_totals": fidelity_totals_all,
        "files": files_summary,
        "feature_rollup": feature_rollup,
        "exclusion_candidates": exclusions_out,
        "setup_overrides": [
            {"file_stem": stem, "index": idx, "block_id": f"{stem[:3]}#{idx}",
             "setup": code}
            for (stem, idx), code in sorted(SETUP_OVERRIDES.items())
        ],
        "file_preludes": [
            {"file_stem": stem, "prelude": code}
            for stem, code in sorted(FILE_PRELUDE.items())
        ],
        "blocks": matrix_blocks,
        "parse_warnings": warnings,
    }


def _md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def write_matrix_md(matrix: dict[str, Any], out: Path) -> None:
    L: list[str] = []
    add = L.append
    add("# ztst parity matrix - stage 6 (module / V-suite)")
    add("")
    add("<!-- AUTO-GENERATED by tools/ztst_matrix_stage6.py. Do not edit by hand; run:")
    add("     python3 tools/ztst_matrix_stage6.py all -->")
    add("")
    add("Implementation-ready block matrix for the stage-6 module/V-suite ztst")
    add("slice. Every extracted upstream block has one standalone reproduction under")
    add("[`tests/ztst_cases_stage6/`](../../tests/ztst_cases_stage6/) with a")
    add("zsh-captured `.expected.json` sidecar. The upstream suite is read from")
    add(f"`{matrix['ztst_dir']}` (zsh 5.9.3 reference; never modified, never vendored).")
    add("")
    add("## 1. Summary")
    add("")
    add(f"- Oracle: `{matrix['oracle']}` -> {matrix['oracle_version']}")
    add(f"- Validation shell: `{matrix['validation_shell']}` "
        f"({matrix['validation_mode']})")
    add(f"- Upstream blocks parsed: **{matrix['totals']['blocks']}**; "
        f"extracted cases+sidecars: **{matrix['totals']['extracted']}**; "
        f"excluded candidates: **{matrix['totals']['excluded']}**")
    add(f"- Oracle-validated pass: **{matrix['totals']['validation_pass']}/{matrix['totals']['extracted']}**; "
        f"fail: **{matrix['totals']['validation_fail']}**")
    add(f"- Determinism check (each case run {matrix['totals']['repeat']}x): "
        f"**{matrix['totals']['determinism_pass']}/{matrix['totals']['extracted']} pass**; "
        f"fail: **{matrix['totals']['determinism_fail']}**")
    add(f"- Cross-block carried-state setup overrides: "
        f"**{matrix['totals']['setup_overrides']}** cases")
    add(f"- Child-shell blocks: **{matrix['totals']['child_shell']}** total "
        f"(rewritten to `${{ZB_ZSH:-/usr/bin/zsh}}`)")
    add("")
    add("### Per-file counts")
    add("")
    add("| File | Area | Title | Upstream blocks | Extracted | Sidecars | "
        "Validated pass | Determinism pass | Excluded | Top feature tags |")
    add("| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    for f in matrix["files"]:
        top = ", ".join(f"{t['tag']}={t['count']}" for t in f["top_tags"]) or "-"
        add(f"| {f['file']} | {f['area']} | {f['title']} | {f['blocks']} | "
            f"{f['extracted']} | {f['sidecars']} | "
            f"{f['validation_pass']}/{f['extracted']} | "
            f"{f['determinism_pass']}/{f['extracted']} | {f['excluded']} | {top} |")
    t = matrix["totals"]
    add(f"| **Total** |  |  | **{t['blocks']}** | **{t['extracted']}** | "
        f"**{t['sidecars']}** | **{t['validation_pass']}/{t['extracted']}** | "
        f"**{t['determinism_pass']}/{t['extracted']}** | "
        f"**{t['excluded']}** | {len(matrix['feature_rollup'])} tags |")
    add("")
    add("### Fidelity breakdown (extracted cases vs upstream `>`/`?`/status)")
    add("")
    ft = matrix["fidelity_totals"]
    add("- " + ", ".join(f"`{k}`={v}" for k, v in sorted(ft.items())))
    add("")
    add("`exact` = byte/status match; `q-match` = upstream `q`-flag template "
        "matched against concrete sidecar bytes; `pattern-match` = zsh glob "
        "pattern expectation; `f-xfail` = upstream `f`-flag expected-failure "
        "block where the oracle differs from the deliberately-buggy expected "
        "output; `f-unexpected-match` = `f`-flag block that unexpectedly "
        "matches; `mismatch` = standalone chunk differs from the upstream "
        "expectation (for example an option/feature assertion that depends on "
        "upstream-only build state).")
    add("")
    add("## 2. Feature matrix grouped by file/area")
    add("")
    for f in matrix["files"]:
        add(f"### {f['file']} {f['title']} ({f['extracted']} extracted, "
            f"{f['excluded']} excluded, {f['blocks']} upstream)")
        add("")
        add("| Feature tag | Blocks |")
        add("| --- | ---: |")
        for tag, count in f["feature_tags"].items():
            add(f"| `{tag}` | {count} |")
        add("")
    add("### Cross-cutting top feature tags (extracted blocks)")
    add("")
    add("| Feature tag | Blocks | Block ids |")
    add("| --- | ---: | --- |")
    for fr in matrix["feature_rollup"]:
        ids = ", ".join(fr["blocks"][:30])
        if len(fr["blocks"]) > 30:
            ids += f", … (+{len(fr['blocks'])-30})"
        add(f"| `{fr['tag']}` | {fr['count']} | {ids} |")
    add("")
    add("## 3. Exclusion candidates")
    add("")
    add("These upstream blocks are not committed as standalone cases. Exact")
    add("block IDs and reasons:")
    add("")
    add("| Block | File | Ztst | Description | Category | Reason |")
    add("| --- | --- | --- | --- | --- | --- |")
    for ex in matrix["exclusion_candidates"]:
        ztst = ex["ztst_status"] + (f" `{ex['ztst_flags']}`" if ex["ztst_flags"] else "")
        add(f"| `{ex['block_id']}` (upstream #{ex['index']}) | "
            f"{ex['file_stem']}.ztst | {ztst} | "
            f"{_md_escape(ex['description'])} | `{ex['category']}` | "
            f"{_md_escape(ex['reason'])} |")
    add("")
    add("## 4. Cross-block setup overrides and preludes")
    add("")
    add("Replayed with output suppressed after `%prep` and before the chunk:")
    add("")
    add("| Block | Setup |")
    add("| --- | --- |")
    for so in matrix["setup_overrides"]:
        add(f"| `{so['block_id']}` | `{_md_escape(so['setup']).replace('`', chr(92) + '`')}` |")
    add("")
    add("Per-file harness compatibility preludes (run after scratch cwd is")
    add("ready and before `%prep`):")
    add("")
    for fp in matrix["file_preludes"]:
        add(f"- `{fp['file_stem']}`:")
        add("")
        add("```zsh")
        add(fp["prelude"])
        add("```")
        add("")
    add("## 5. Per-block matrix")
    add("")
    for f in matrix["files"]:
        add(f"### {f['file']} {f['title']} ({f['blocks']} upstream blocks, "
            f"{f['extracted']} extracted)")
        add("")
        add("| # | Case | ztst | Feature tags | Oracle | Determinism | Fidelity | Notes |")
        add("| ---: | --- | --- | --- | --- | --- | --- | --- |")
        for b in [mb for mb in matrix["blocks"] if mb["file"] == f["file"]]:
            ztst = f"{b['ztst_status']}" + (
                f" `{b['ztst_flags']}`" if b["ztst_flags"] else "")
            if b["excluded"]:
                case = f"EXCLUDED: {b['case_id']}"
                notes = f"{b['exclusion']['category']}: {b['exclusion']['reason']}"
                add(f"| {b['index']} | {_md_escape(case)} | {ztst} | - | "
                    f"excluded | excluded | excluded | {_md_escape(notes)} |")
                continue
            case_link = (
                f"[{b['index']:02d}](../../tests/ztst_cases_stage6/{b['script']}) "
                f"`{b['case_id']}`")
            tags = ", ".join(b["features"][:6])
            if len(b["features"]) > 6:
                tags += ", …"
            oracle = "✅ pass" if b["validation_status"] == "pass" else (
                "❌ fail" if b["validation_status"] == "fail" else
                ("captured" if b["oracle_sidecar"] else "—"))
            det = "✅ pass" if b.get("deterministic") else (
                "❌ fail" if b.get("deterministic") is False else "—")
            fid = b["fidelity"]["label"] if b["fidelity"] else "no-sidecar"
            notes_bits = []
            if b["setup_override"]:
                notes_bits.append("carried-state setup")
            if b["child_shell"]:
                notes_bits.append("child-shell")
            if "q" in b["ztst_flags"]:
                notes_bits.append("q-template expected")
            if b["stdout_pattern"] or b["stderr_pattern"]:
                notes_bits.append("glob-pattern expected")
            notes = "; ".join(notes_bits)
            add(f"| {b['index']} | {case_link} | {ztst} | {_md_escape(tags)} | "
                f"{oracle} | {det} | {fid} | {_md_escape(notes)} |")
        add("")
    add("## 6. Reproduce")
    add("")
    add("```sh")
    add("cd /var/tmp/zshblood-next-stage6")
    add("python3 tools/ztst_matrix_stage6.py all")
    add("")
    add("# Individual steps:")
    add("python3 tools/ztst_matrix_stage6.py extract")
    add("python3 tools/ztst_matrix_stage6.py capture --oracle /usr/bin/zsh")
    add("python3 tools/ztst_matrix_stage6.py validate --shell /usr/bin/zsh")
    add("python3 tools/ztst_matrix_stage6.py matrix")
    add("```")
    add("")
    add("## 7. Normalization and limitations")
    add("")
    add("- Validation runs each extracted case `--repeat` times (default 2) in")
    add("  a clean environment with private HOME/TMPDIR/work directories and")
    add("  requires every repeat to match on exit status and normalized")
    add("  stdout/stderr, in addition to matching the oracle sidecar.")
    add("- Validation compares raw exit code and stdout/stderr bytes after")
    add("  collapsing only the random sandbox/mktemp paths to `<SANDBOX>`,")
    add("  zsh mktemp file suffixes (`tmpXXXXXX`/`exitXXXXXX`) to `<MKTEMP>`,")
    add("  `nosuchcommand<pid>` to `nosuchcommand<PID>`, the resolved shell path")
    add("  to `<SHELL>`, and a non-`zsh` candidate binary's diagnostics prefix")
    add("  to `zsh:`.")
    add("- `ZTST_fd` is redirected to `/dev/null` (upstream points it at the")
    add("  harness stdout, outside the compared chunk output).")
    add("- The host `/usr/bin/zsh` 5.9.3 has the relevant dynamic modules under")
    add("  `/usr/lib/zsh/5.9.3/zsh/`: `mathfunc`, `pcre`, `zpty`, `datetime`,")
    add("  `db/gdbm`, `param/private`, `parameter`, `system`, `zselect`, `zutil`,")
    add("  `regex` and others. `V01`/`V02`/`V03`/`V04`/`V05`/`V07`/`V08`/`V09`/")
    add("  `V10`/`V11`/`V12`/`V13`/`V14` therefore run their real module code.")
    add("- `V01zmodload` upstream `%prep` scans the configured build's")
    add("  `config.modules` and source module metadata; that file is absent from")
    add("  the read-only source checkout. The per-file prelude loads")
    add("  `zsh/parameter` (matching upstream `ztst.zsh`) and derives")
    add("  `zb_v01_mods` from the installed module tree; `SETUP_OVERRIDES`")
    add("  restores only the loaded/autoloaded/alias module state each block")
    add("  needs. `V01#34` preloads `zsh/system` because upstream runs it after")
    add("  block 33 loaded all system features.")
    add("- `V07pcre` prelude replicates `ztst.zsh`'s `LC_*` reset and")
    add("  `ZTST_find_UTF8` helper so `%prep` selects the host `en_US.utf8`")
    add("  locale and enters `multibyte.tmp`; PCRE multibyte tests run for real.")
    add("- `V03#6` replays `pi` from block 1; `V04` blocks 4-12 replay the")
    add("  datetime feature state from block 3, 13/19 load the module for")
    add("  unload, 17 replays the post-error feature state, and 22 replays the")
    add("  global `EPOCHSECONDS` conflict; `V05` blocks replay the zstyle")
    add("  definitions from blocks 2/13/19; `V11db_gdbm` blocks replay the")
    add("  database contents from earlier blocks and block 28 runs in a `Test/`")
    add("  subdirectory so `zgdbmpath` matches `*/Test/db.gdbm`.")
    add("- `V08zpty` creates its own pseudo-terminal around `cat` without any")
    add("  interactive user input; both blocks are unattended and deterministic.")
    add("- Fidelity notes: `V09#15` (`%. truncation`) reproduces deterministically")
    add("  under system zsh 5.9.3 but differs from the upstream `>` expectation")
    add("  (`mismatch`): this `zsh/datetime` emits `(eval):strftime:2: 999999:")
    add("  `no such file or directory` for the repeated `%3..%3.` format and")
    add("  omits the first expected line. `V01#35`, `V01#37`, `V14#10` and")
    add("  `V14#16` carry upstream `f` expected-failure flags and stay `f-xfail`")
    add("  (their comments/F: lines document known current behaviour). `V14#7`")
    add("  is `pattern-match`: upstream `*><->` matches the recorded fd numbers.")
    add("- `V06parameter` child-shell blocks and `V01` blocks 36-40 run")
    add("  `$ZTST_testdir/../Src/zsh` / `$ZTST_exe` rewritten to")
    add("  `\"${ZB_ZSH:-/usr/bin/zsh}\"`; `V10private` child-shell blocks")
    add("  likewise use the oracle shell. `V06`'s prelude creates a scratch")
    add("  `Modules` symlink to `$module_path[1]` because its child script sets")
    add("  `module_path=(./Modules)`; this lets zsh/parameter load from the")
    add("  installed module tree instead of failing on a missing `./Modules`.")
    add("- Exclusions (section 3): all 8 `P01privileged` blocks need root or")
    add("  setuid/setgid transitions plus upstream `config.h`; `V09#3` needs an")
    add("  unavailable `ja_JP.UTF-8` locale; `V10#24` needs the upstream")
    add("  configured `Test/../Src/zsh` binary and B02typeset/ztst shared Test")
    add("  state; `V14#3`-`#6` are scheduling-dependent timing races marked with")
    add("  upstream `F:` warnings and are excluded to keep repeat-run")
    add("  determinism.")
    add("- Sidecars store raw oracle bytes (base64) plus decoded text; validation")
    add("  normalizes sandbox paths so repeated runs are deterministic.")
    add("")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), encoding="utf-8")


def write_readme(matrix: dict[str, Any], out: Path) -> None:
    t = matrix["totals"]
    lines = [
        "# Extracted ztst cases - stage 6 (module / V-suite)",
        "",
        "One standalone reproduction script per extracted upstream `Test/*.ztst`",
        "block from the zsh 5.9.3 reference module/V-suite, plus a",
        "`<case>.expected.json` sidecar captured from the system oracle",
        "`/usr/bin/zsh` 5.9.3.",
        "",
        "**These files are generated. Do not edit them by hand.** Regenerate from",
        "the read-only upstream checkout with:",
        "",
        "```sh",
        "python3 tools/ztst_matrix_stage6.py all",
        "```",
        "",
        "The upstream `Test/` directory is never copied into this repository and",
        "never modified. Its default location is",
        "`/home/hakergeniusz/Projects/zsh-blood/zsh-source/Test`; override with",
        "`--ztst-dir` or `ZSH_SOURCE_DIR`.",
        "",
        "## Counts",
        "",
        "| File | Upstream blocks | Extracted + sidecars | Validated pass | "
        "Determinism pass | Excluded candidates |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for f in matrix["files"]:
        lines.append(
            f"| {f['file']} | {f['blocks']} | {f['extracted']} | "
            f"{f['validation_pass']}/{f['extracted']} | "
            f"{f['determinism_pass']}/{f['extracted']} | {f['excluded']} |")
    lines += [
        f"| **Total** | **{t['blocks']}** | **{t['extracted']}** | "
        f"**{t['validation_pass']}/{t['extracted']}** | "
        f"**{t['determinism_pass']}/{t['extracted']}** | **{t['excluded']}** |",
        "",
        f"{t['excluded']} excluded blocks are documented with exact IDs and",
        "reasons in `docs/ztst/matrix-stage6.md` (section 3):",
        "",
    ]
    by_cat: dict[str, list[str]] = {}
    for ex in matrix["exclusion_candidates"]:
        by_cat.setdefault(ex["category"], []).append(ex["block_id"])
    for cat in sorted(by_cat):
        ids = ", ".join(by_cat[cat])
        lines.append(f"- `{cat}` ({len(by_cat[cat])}): {ids}")
    lines += [
        "",
        "## How a script stays self-contained",
        "",
        "- Starts with `emulate -R zsh` to match the harness option baseline.",
        "- Creates a private `mktemp -d` scratch directory and `cd`s into it, with",
        "  an `EXIT` trap (inline, no helper function) that removes it and the",
        "  temporary stdin file.",
        "- Replays the file's `%prep` section with output suppressed (module",
        "  loads, `V07` locale selection, `V13`/`V12` helpers, etc.).",
        "- Replays cross-block carried-state setup from `SETUP_OVERRIDES` in",
        "  `tools/ztst_matrix_stage6.py` (V01 module/autoload/alias state, V04",
        "  datetime feature state, V05 zstyle definitions, V11 gdbm database",
        "  contents, V03 `pi` from block 1).",
        "- Replays per-file preludes from `FILE_PRELUDE`: V01 loads",
        "  `zsh/parameter` and builds `zb_v01_mods` from the installed module",
        "  tree; V06 symlinks `Modules` to the installed module tree for its",
        "  child script's `module_path=(./Modules)`; V07 replicates",
        "  `ztst.zsh`'s `LC_*` reset and `ZTST_find_UTF8`.",
        "- Embeds the upstream chunk verbatim (indentation/tabs and raw bytes",
        "  preserved) and evaluates it in the ztst-like function stack",
        "  (`zb_test` -> `zb_exec` -> anonymous function with `localloops`",
        "  unset), like `Test/ztst.zsh`.",
        "- Feeds `<` stdin directives from a file and rewrites child-shell calls",
        "  (`$ZTST_testdir/../Src/zsh`, `$ZTST_exe` and the `${ZTST_exe##...}`",
        "  fallback) to `\"${ZB_ZSH:-/usr/bin/zsh}\"`.",
        "- Points `ZTST_fd` at `/dev/null`, matching the upstream harness fd that",
        "  is outside the compared chunk stdout/stderr.",
        "",
        "## Validation",
        "",
        "```sh",
        "python3 tools/ztst_matrix_stage6.py validate --shell /usr/bin/zsh",
        "```",
        "",
        f"Oracle self-check: **{t['validation_pass']}/{t['extracted']} pass**",
        f"({t['validation_fail']} fail); repeat-run determinism: "
        f"**{t['determinism_pass']}/{t['extracted']} pass** "
        f"({t['determinism_fail']} fail, repeat={t['repeat']}). Validation",
        "normalizes only random sandbox/mktemp paths to `<SANDBOX>`, zsh",
        "mktemp file suffixes (`tmpXXXXXX`/`exitXXXXXX`) to `<MKTEMP>`, and",
        "`nosuchcommand<pid>` to `nosuchcommand<PID>`.",
        "",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")


def cmd_matrix(args: argparse.Namespace) -> int:
    ztst_dir = find_ztst_dir(args.ztst_dir)
    cases_dir = Path(args.cases_dir).resolve()
    matrix = build_matrix(
        ztst_dir, args.shell, args.timeout, cases_dir,
        getattr(args, "repeat", 2))
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = DOCS_DIR / "matrix-stage6.json"
    json_path.write_text(json.dumps(matrix, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")
    md_path = DOCS_DIR / "matrix-stage6.md"
    write_matrix_md(matrix, md_path)
    write_readme(matrix, cases_dir / "README.md")
    t = matrix["totals"]
    print(f"matrix: {t['blocks']} blocks, {t['extracted']} extracted, "
          f"{t['excluded']} excluded -> {md_path}")
    print(f"matrix: machine data -> {json_path}")
    print(f"matrix: totals {json.dumps(t)}")
    print(f"matrix: fidelity {json.dumps(matrix['fidelity_totals'])}")
    for w in matrix["parse_warnings"]:
        print(f"matrix warning: {w}", file=sys.stderr)
    ok = t["validation_fail"] == 0 and t["determinism_fail"] == 0
    return 0 if ok else 1


def cmd_all(args: argparse.Namespace) -> int:
    rc = cmd_extract(args)
    if rc:
        return rc
    rc = cmd_capture(args)
    if rc:
        return rc
    if not hasattr(args, "shell") or not args.shell:
        args.shell = DEFAULT_ORACLE
    vargs = argparse.Namespace(**vars(args))
    vargs.json = ""
    rc = cmd_validate(vargs)
    mrc = cmd_matrix(args)
    return rc or mrc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--ztst-dir", default="", help="upstream Test/ directory")
    common.add_argument("--oracle", default=DEFAULT_ORACLE,
                        help="oracle shell used to capture sidecars (default /usr/bin/zsh)")
    common.add_argument("--timeout", type=float, default=10.0,
                        help="per-case timeout seconds (default 10)")
    common.add_argument("--repeat", type=int, default=2,
                        help="repeat each validation case for determinism (default 2)")
    common.add_argument("--cases-dir", default=str(CASES_DIR),
                        help="output cases directory")
    ap.add_argument("--ztst-dir", default="", help="upstream Test/ directory")
    ap.add_argument("--oracle", default=DEFAULT_ORACLE,
                    help="oracle shell used to capture sidecars (default /usr/bin/zsh)")
    ap.add_argument("--timeout", type=float, default=10.0,
                    help="per-case timeout seconds (default 10)")
    ap.add_argument("--repeat", type=int, default=2,
                    help="repeat each validation case for determinism (default 2)")
    ap.add_argument("--cases-dir", default=str(CASES_DIR),
                    help="output cases directory")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pe = sub.add_parser("extract", parents=[common],
                        help="write standalone .sh cases")
    pe.add_argument("--prune", action="store_true",
                    help="remove stale generated cases in --cases-dir")
    sub.add_parser("capture", parents=[common],
                   help="capture .expected.json from the oracle")
    pv = sub.add_parser("validate", parents=[common],
                        help="run cases against a shell vs sidecars")
    pv.add_argument("--shell", default=DEFAULT_ORACLE, help="shell under test")
    pv.add_argument("--json", default="", help="optional validation report JSON path")
    pm = sub.add_parser("matrix", parents=[common],
                        help="regenerate docs/ztst/matrix-stage6.{md,json} and README")
    pm.add_argument("--shell", default=DEFAULT_ORACLE, help="validation shell")
    sub.add_parser("all", parents=[common],
                   help="extract + capture + validate(oracle) + matrix")

    args = ap.parse_args(argv)
    if args.cmd == "extract":
        return cmd_extract(args)
    if args.cmd == "capture":
        return cmd_capture(args)
    if args.cmd == "validate":
        return cmd_validate(args)
    if args.cmd == "matrix":
        return cmd_matrix(args)
    if args.cmd == "all":
        return cmd_all(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
