#!/usr/bin/env python3
"""ztst matrix extractor / oracle-capture / validator for the zsh-blood v0.1 slice.

This tool is the *matrix/triage* companion to ``tools/ztst.py``.  It does not
run zsh's own ``runtests.zsh`` harness.  Instead it:

1. Parses the read-only upstream ``Test/A0{3,4,6,7}*.ztst`` files into blocks
   with the same rules as ``Test/ztst.zsh`` (verbatim indented chunks, column-0
   status/expectation lines, column-0 ``#`` comments stripped by ``getline``).
2. Emits one minimal, self-contained, standalone reproduction script per block
   under ``tests/ztst_cases/`` plus a ``<case>.expected.json`` sidecar whose
   stdout/stderr/exit are captured from the system oracle ``/usr/bin/zsh``
   5.9.3 in the same clean-env style as ``tools/oracle.py``.
3. Validates every extracted case against a shell (byte-for-byte against the
   committed sidecar for the oracle, or differentially for a candidate).
4. Regenerates ``docs/ztst/matrix.md`` and ``docs/ztst/matrix.json``.

The upstream ``Test/`` directory is only ever read.  Nothing is copied into the
repo and ``tools/ztst.py`` / ``tools/oracle.py`` are not modified.

Subcommands
-----------
extract   parse the .ztst files and (re)write the .sh cases only
capture   run every case with the oracle and (re)write .expected.json
validate  run every case with --shell and compare to its sidecar
matrix    write docs/ztst/matrix.{md,json} from source + sidecars + validation
all       extract -> capture -> validate(oracle) -> matrix

Stdlib only.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

# The locked v0.1 mandatory slice.  Stem is the upstream file basename.
SLICE: list[tuple[str, str, str]] = [
    ("A03quoting", "A03", "quoting"),
    ("A04redirect", "A04", "redirection"),
    ("A06assign", "A06", "assignment"),
    ("A07control", "A07", "control"),
]

DEFAULT_ZTST_DIR_CANDIDATES = [
    Path("/home/hakergeniusz/Projects/zsh-blood/zsh-source/Test"),
    ROOT / "zsh-source" / "Test",
]
DEFAULT_ORACLE = "/usr/bin/zsh"
CASES_DIR = ROOT / "tests" / "ztst_cases"
DOCS_DIR = ROOT / "docs" / "ztst"
DEFAULT_VALIDATION_JSON = DOCS_DIR / "validation.json"

STATUS_RE = re.compile(r"^(?P<status>-?\d+)(?P<flags>[A-Za-z]*):(?P<desc>.*)$")
SECTION_RE = re.compile(r"^%([A-Za-z]+)\b")
CODE_RE = re.compile(r"^[ \t]+\S")

# ───────────────────────── source location ────────────────────────────────

def find_ztst_dir(explicit: str = "") -> Path:
    if explicit:
        p = Path(explicit).expanduser().resolve()
        if not p.is_dir():
            raise SystemExit(f"ztst-matrix: --ztst-dir is not a directory: {p}")
        return p
    env = os.environ.get("ZSH_SOURCE_DIR")
    candidates = []
    if env:
        candidates.append(Path(env) / "Test")
    candidates.extend(DEFAULT_ZTST_DIR_CANDIDATES)
    for p in candidates:
        if p.is_dir() and (p / "ztst.zsh").is_file():
            return p.resolve()
    raise SystemExit(
        "ztst-matrix: cannot find upstream Test/ dir. Pass --ztst-dir "
        "/path/to/zsh-source/Test or set ZSH_SOURCE_DIR."
    )


def zsh_version(shell: str) -> str:
    try:
        proc = subprocess.run([shell, "--version"], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=5)
        return proc.stdout.decode("utf-8", "replace").strip().splitlines()[0]
    except (OSError, subprocess.SubprocessError):
        return "unknown"


# ───────────────────────── .ztst parsing ──────────────────────────────────

@dataclass
class Block:
    file_stem: str
    file_id: str
    area: str
    index: int                 # 1-based block order within the file
    code_start_line: int       # 1-based physical line of first code line
    status_line: int           # 1-based physical line of the status line
    status: str                # "0", "1", "4", "-"
    flags: str
    description: str
    code_lines: list[str] = field(default_factory=list)
    stdout: list[str] = field(default_factory=list)
    stderr: list[str] = field(default_factory=list)
    stdin: list[str] = field(default_factory=list)
    failmsg: list[str] = field(default_factory=list)
    stdout_pattern: bool = False
    stderr_pattern: bool = False
    parse_warnings: list[str] = field(default_factory=list)

    @property
    def case_id(self) -> str:
        return f"{self.file_stem}-{self.index:02d}-{slugify(self.description)}"

    @property
    def script_name(self) -> str:
        return self.case_id + ".sh"

    @property
    def sidecar_name(self) -> str:
        return self.case_id + ".expected.json"


def slugify(text: str, maxlen: int = 42) -> str:
    s = text.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    if not s:
        s = "case"
    if len(s) > maxlen:
        s = s[:maxlen].rstrip("-")
    return s


def _section_ranges(lines: list[str]) -> dict[str, tuple[int, int]]:
    """Map section name -> [header_index+1, next_header_index) in line list."""
    headers: list[tuple[str, int]] = []
    for i, line in enumerate(lines):
        m = SECTION_RE.match(line)
        if m:
            headers.append((m.group(1), i))
    ranges: dict[str, tuple[int, int]] = {}
    for k, (name, idx) in enumerate(headers):
        end = headers[k + 1][1] if k + 1 < len(headers) else len(lines)
        ranges[name] = (idx + 1, end)
    return ranges


def parse_ztst(path: Path, file_id: str, area: str) -> tuple[list[str], list[Block]]:
    """Parse one .ztst file. Returns (prep_lines_verbatim, blocks)."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    ranges = _section_ranges(lines)

    prep_lines: list[str] = []
    if "prep" in ranges:
        a, b = ranges["prep"]
        prep_lines = lines[a:b]

    if "test" not in ranges:
        return prep_lines, []
    t0, t1 = ranges["test"]

    # Status anchors are column-0 status lines inside %test.
    status_hits: list[tuple[int, re.Match[str]]] = []
    for i in range(t0, t1):
        m = STATUS_RE.match(lines[i])
        if m:
            status_hits.append((i, m))

    blocks: list[Block] = []
    for idx, (s, sm) in enumerate(status_hits, start=1):
        # --- code chunk: contiguous indented lines immediately above status,
        #     mirroring ZTST_getchunk + ZTST_getline (column-0 '#' lines are
        #     skipped by getline even when they sit inside a chunk). ---
        code_idx: list[int] = []
        j = s - 1
        while j >= t0:
            line = lines[j]
            if CODE_RE.match(line):
                code_idx.append(j)
                j -= 1
            elif line.startswith("#"):
                # Column-0 comment: invisible to ztst; skip but keep walking.
                j -= 1
            elif line.strip() == "":
                break
            else:
                # A column-0 expectation/status line from the previous block.
                break
        code_idx.reverse()
        code_lines = [lines[k] for k in code_idx]

        block = Block(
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

        # --- expectation / stdin lines after the status anchor ---
        k = s + 1
        while k < t1:
            line = lines[k]
            if line.strip() == "":
                break
            if line.startswith("#"):
                k += 1
                continue
            if CODE_RE.match(line) or STATUS_RE.match(line) or SECTION_RE.match(line):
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
                block.parse_warnings.append(f"unparsed expectation line {k+1}: {line[:80]!r}")
            k += 1

        blocks.append(block)

    return prep_lines, blocks


# ───────────────────────── feature analysis ───────────────────────────────

# (tag, regex).  Applied to the chunk code + description only (not expected
# output).  These are heuristic multi-label signals for implementers; the
# authoritative per-file block counts and the byte-level fidelity results live
# elsewhere in the matrix.
FEATURE_RULES: list[tuple[str, str]] = [
    ("quoting-ansi-c", r"\$'"),
    ("quoting-double", r'"'),
    ("quoting-single", r"'"),
    ("quoting-backtick", r"`"),
    ("quoting-rcquotes", r"rcquotes"),
    ("quoting-unicode-escape", r"\\u[0-9a-fA-F]{4}|\\x[0-9a-fA-F]{2}|\\M-"),
    ("heredoc", r"<<-?\s*\\?['\"]?[A-Za-z_$]"),
    ("herestring", r"<<<"),
    ("redir-output", r"(?<![0-9A-Za-z_])>{1,2}(?!&|[|!>])|>{1,2}[|!]"),
    ("redir-append", r">>"),
    ("redir-clobber-force", r">!|>\||>>!|>>\||&>!|&>\||>&!|>&\|"),
    ("redir-input", r"(?<![0-9A-Za-z_<])<(?!<|=)"),
    ("redir-readwrite", r"<>"),
    ("redir-fd-dup", r">&[0-9p-]|<&[0-9p-]"),
    # {var}> / {var}< fd allocation and >&$var / <&$var references.
    ("redir-fd-var", r"\{[A-Za-z_][A-Za-z0-9_]*\}\s*[<>]|[<>]&\$[A-Za-z_]"),
    ("redir-close", r">&-|<&-"),
    ("redir-multio", r">\*|cat <[A-Za-z0-9_*{}.,]+ *$|>[A-Za-z0-9_]+ +\|"),
    # =(...) temp-file process substitution; the lookbehind excludes array
    # assignment `name=(...)`, `name+=(...)`, `name[sub]=(...)`.
    ("redir-process-subst-file", r"(?<![A-Za-z0-9_+}\]])=\("),
    ("redir-process-subst", r"<\(|>\("),
    ("redir-nullcmd", r"NULLCMD|READNULLCMD"),
    ("option-noclobber", r"noclobber|clobberempty|CLOBBER"),
    ("coproc", r"\bcoproc\b|>&p|<&p"),
    ("pipe", r"\|[&|]?"),
    # Real subshell: '(' after start/whitespace/separator, not '$(', '((' or 'fn()'.
    ("subshell", r"(?:^|[\s;&|])\((?![()])"),
    ("group-brace", r"(?:^|\s)\{|\}\s*[<>]"),
    ("function-def", r"[A-Za-z_][A-Za-z0-9_-]*\s*\(\s*\)|\bfunction\b|\(\)\s*\{"),
    ("anonymous-function", r"\(\)\s*\{"),
    ("return", r"\breturn\b"),
    ("control-for", r"\bfor\b"),
    ("control-while-until", r"\b(while|until)\b"),
    ("control-repeat", r"\brepeat\b"),
    ("control-case", r"\bcase\b"),
    ("control-if", r"\bif\b|\bthen\b|\bfi\b"),
    ("break-continue", r"\b(break|continue)\b"),
    ("conditional-test", r"\[\[|\]\]|\btest\b|(?:^|\s)\[(?!\w)"),
    ("arith", r"\(\(|\[\s*#"),
    # name=(...) / name[sub]=(...) / name+=(...) array or association literal,
    # plus subscript access and the [@] expansion and += append.
    ("array", r"[A-Za-z_]\w*(?:\[[^\]]*\])?\+?=\s*\(|\[[0-9*@?,_ -]+\]|\+=|\$\{[A-Za-z_]\w*\[@\]\}"),
    ("associative-array", r"typeset -A|\b(assoc|hash)\b=\(|\bh=\("),
    ("typeset", r"\b(typeset|declare|local|integer|float|readonly|export)\b"),
    ("option-set", r"\b(setopt|unsetopt)\b|set -[A-Za-z]*o"),
    ("param-expansion", r"\$\{?[A-Za-z_#?@*!-]"),
    ("param-special", r"\$\?|\$#|\$@|\$\*|\$!|\$\$|\$0|\$[0-9]"),
    ("cmd-subst", r"\$\(|`"),
    # Glob: a literal '*' in code, zsh glob qualifiers, glob options, or a bracket
    # expression carrying glob syntax (character classes / negation / ranges).
    ("glob", r"\*|\(N\)|globassign|nonomatch|extendedglob|\[\s*[:^!]|\[[^\]]*-[^\]]*\]"),
    ("eval", r"\beval\b"),
    ("source", r"(?:^|[\s;&])\. [^&]|\bsource\b"),
    ("builtin-print", r"\bprint\b"),
    ("builtin-echo", r"\becho\b"),
    ("builtin-printf", r"\bprintf\b"),
    ("builtin-read", r"\bread\b"),
    ("builtin-cd-pwd", r"\b(cd|pwd)\b"),
    ("builtin-exec", r"\bexec\b"),
    ("builtin-exit", r"\bexit\b"),
    ("builtin-set-unset", r"\b(set|unset|shift)\b"),
    ("builtin-which", r"\bwhich\b|\bwhence\b"),
    ("builtin-umask", r"\bumask\b"),
    ("builtin-test", r"\btrue\b|\bfalse\b|(?:^|[\s;&]):(?:\s|$)"),
    ("external-coreutils", r"\b(cat|sed|tr|rm|touch|mkdir|ls|mv|cp|chmod|tail|wc|cut|head|sort)\b"),
    ("external-bin-sh", r"/bin/sh\b"),
    ("child-shell", r"ZTST_testdir|ZTST_exe|Src/zsh|zsh -[a-zA-Z]*f?[a-zA-Z]*\s+-?c?|zsh -f"),
    ("module-parameter", r"\$\{?(functions|options|pipestatus|commands|module_path)\b|zmodload"),
    ("introspection-functions", r"\$functions\[|\bwhich\b"),
    ("status-propagation", r"\$\?|pipestatus"),
    ("positional-params", r"set --|\$[0-9]|\$@|\$\*|\$#"),
]

# Mechanism flags used by the exclusion/deferral table.
MECHANISM_RULES: list[tuple[str, str, str]] = [
    ("child-shell", r"ZTST_testdir|Src/zsh|ZTST_exe",
     "Spawns a child zsh (upstream uses $ZTST_testdir/../Src/zsh). Rewritten to "
     "${ZB_ZSH:-/usr/bin/zsh}; the validator exports ZB_ZSH to the shell under test."),
    ("module-parameter", r"\$\{?(functions|options|pipestatus|commands|module_path)\b|zmodload",
     "Uses zsh/parameter introspection ($functions/$options/$pipestatus). "
     "Measured available under plain 'zsh -f' on this host; candidate may defer."),
    ("coproc", r"\bcoproc\b|>&p|<&p",
     "Uses zsh coprocesses (job-control adjacent); non-interactive and deterministic here."),
    ("process-substitution", r"(?<![A-Za-z0-9_+}\]])=\(|<\(|>\(",
     "Uses process/=(...) temp-file substitution (array name=(...) excluded)."),
    ("function-introspection", r"\$functions\[|\bwhich\b",
     "Dumps function source text via $functions[] or which; exact formatting is implementation-specific."),
    ("external-interop", r"/bin/sh\b|\b(sed|tr|cat)\b",
     "Depends on external coreutils or /bin/sh in PATH."),
    ("locale-bytes", r"\\u[0-9a-fA-F]{4}|\\x[0-9a-fA-F]{2}|\\M-|LC_|LANG",
     "Unicode/metafied-byte or locale-sensitive output; validator pins LC_ALL=C/TZ=UTC."),
    ("filesystem-perms", r"\bumask\b|noclobber|readonly",
     "Touches umask/noclobber/readonly filesystem or parameter state."),
]

# Cross-block carried state that a standalone block cannot recreate from its
# own chunk.  Each value is extra setup code run (output suppressed) before the
# target chunk eval.  Every entry is evidence-driven (see matrix notes).
SETUP_OVERRIDES: dict[tuple[str, int], str] = {
    # A03 block 7 relies on block 6 having run `setopt rcquotes` (options persist
    # across ztst chunks because ZTST_testopts is carried between execchunk calls).
    ("A03quoting", 7): "setopt rcquotes",
    # A04 block 7 sets foo=bar and it persists for the whole file; these later
    # blocks expand $foo in unquoted heredocs/herestrings.
    ("A04redirect", 8): "foo=bar",
    ("A04redirect", 11): "foo=bar",
    ("A04redirect", 13): "foo=bar",
    ("A04redirect", 16): "foo=bar",
    ("A04redirect", 17): "foo=bar",
    # A04 block 19 reads ./redir which block 18 just filled with hello/goodbye.
    ("A04redirect", 19): (
        "print hello > redir\n"
        "print goodbye >> redir"
    ),
    # A04 block 40: block 38 did `unset NULLCMD`; it stays unset for block 40,
    # which only sets READNULLCMD.
    ("A04redirect", 40): "unset NULLCMD",
    # A04 block 42: READNULLCMD=cat was set in block 40 and NULLCMD=: in block 41.
    ("A04redirect", 42): "READNULLCMD=cat; NULLCMD=:",
    # A04 block 33 reads $(<foo)/$(<bar) created by block 32's file+pipe multio.
    ("A04redirect", 33): (
        "rm -f foo bar\n"
        "print dont be dont be dont >foo | sed 's/dont/wont/g' >bar"
    ),
    # A04 blocks 36/37 read out1/out2 created by block 35.
    ("A04redirect", 36): (
        "print This is out1 >out1\n"
        "print This is out2 >out2"
    ),
    ("A04redirect", 37): (
        "print This is out1 >out1\n"
        "print This is out2 >out2"
    ),
    # A04 blocks 66 (`which redirfn`) and 69 (`print $functions[redirfn]`)
    # introspect the function defined in block 65.
    ("A04redirect", 66): (
        "redirfn() {\n"
        "  local var\n"
        "  read var\n"
        "  print I want to tell you about $var\n"
        "  print Also, this might be an error >&2\n"
        "} <input2 >output2 2>&1"
    ),
    ("A04redirect", 69): (
        "redirfn() {\n"
        "  local var\n"
        "  read var\n"
        "  print I want to tell you about $var\n"
        "  print Also, this might be an error >&2\n"
        "} <input2 >output2 2>&1"
    ),
}

# The upstream child-shell token is rewritten to a parameterised shell so the
# same extracted case can target /usr/bin/zsh or a future zsh-blood candidate.
CHILD_TOKEN = "$ZTST_testdir/../Src/zsh"
CHILD_REPLACEMENT = '"${ZB_ZSH:-%s}"'


def strip_comments(code: str) -> str:
    """Blank out real ``#`` comments while protecting quotes and ``$#``.

    A ``#`` starts a comment only at the start of a word (line start or after
    whitespace), so the ``#`` in ``$#`` / ``a#b`` is preserved.  Quote state is
    tracked so a ``#`` inside a quoted string is preserved too.  Heredoc bodies
    are not specially parsed; the locked slice has no ``#`` inside a heredoc
    body.  The result is only used for heuristic feature tagging.
    """
    out: list[str] = []
    quote: str | None = None
    i = 0
    n = len(code)
    while i < n:
        c = code[i]
        if quote is not None:
            out.append(c)
            if c == "\\" and quote == '"' and i + 1 < n:
                out.append(code[i + 1])
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c in ("'", '"', "`"):
            quote = c
            out.append(c)
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            out.append(c)
            out.append(code[i + 1])
            i += 2
            continue
        if c == "#" and (i == 0 or code[i - 1] in " \t\n"):
            while i < n and code[i] != "\n":
                i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def analyze(block: Block) -> tuple[list[str], list[str], list[str]]:
    # Feature requirements come from the executable chunk only, with comments
    # stripped.  Descriptions are prose ("error case 0", "if empty ...") and
    # expected-output text carries patterns/metacharacters, so neither is scanned.
    haystack = strip_comments("\n".join(block.code_lines))
    tags: list[str] = []
    for tag, pat in FEATURE_RULES:
        if re.search(pat, haystack, flags=re.MULTILINE):
            tags.append(tag)
    mechanisms: list[str] = []
    mech_notes: list[str] = []
    for name, pat, note in MECHANISM_RULES:
        if re.search(pat, haystack, flags=re.MULTILINE):
            mechanisms.append(name)
            mech_notes.append(note)
    # De-duplicate while preserving order.
    tags = list(dict.fromkeys(tags))
    mechanisms = list(dict.fromkeys(mechanisms))
    return tags, mechanisms, mech_notes


# ───────────────────────── script rendering ────────────────────────────────

def _rewrite_child_shell(code: str, oracle: str) -> str:
    return code.replace(CHILD_TOKEN, CHILD_REPLACEMENT % oracle)


def render_case(block: Block, prep_lines: list[str], oracle: str) -> str:
    tags, mechanisms, _ = analyze(block)
    setup = SETUP_OVERRIDES.get((block.file_stem, block.index), "")

    code = "\n".join(block.code_lines)
    code = _rewrite_child_shell(code, oracle)

    prep = "\n".join(prep_lines).strip("\n")
    stdin_body = "\n".join(block.stdin)

    chunk_delim = "ZB_ZTST_CHUNK_7F3A"
    stdin_delim = "ZB_ZTST_STDIN_9C21"
    # Defensive: delimiters must never collide with case content.
    assert chunk_delim not in code, f"chunk delimiter collision {block.case_id}"
    assert stdin_delim not in stdin_body, f"stdin delimiter collision {block.case_id}"

    header = [
        "#!/usr/bin/env zsh",
        "# AUTO-GENERATED by tools/ztst_matrix.py - do not edit by hand.",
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
    parts.append("zb_cleanup() { command rm -rf \"$zb_scratch\"; }")
    parts.append("trap zb_cleanup EXIT")
    parts.append('cd "$zb_scratch" || exit 91')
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
    parts.append(f"cat >| zb_stdin <<'{stdin_delim}'")
    if stdin_body:
        parts.append(stdin_body)
    parts.append(stdin_delim)
    parts.append("")
    parts.append("# ── upstream test chunk, verbatim indentation preserved ──")
    parts.append("# ztst evals each chunk inside an anonymous function with")
    parts.append("# localloops unset; replicate that scope (typeset becomes local).")
    parts.append("() {")
    parts.append("unsetopt localloops")
    parts.append('eval "$(cat <<\'' + chunk_delim + "'")
    parts.append(code)
    parts.append(chunk_delim)
    parts.append(')"')
    parts.append("} < zb_stdin")
    parts.append("zb_rc=$?")
    parts.append("exit $zb_rc")
    parts.append("")
    return "\n".join(parts)


# ───────────────────────── clean-env runner (mirrors oracle.py) ────────────

def clean_env(home: Path, tmp: Path, shell_under_test: str) -> dict[str, str]:
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(home),
        "ZDOTDIR": str(home),
        "TMPDIR": str(tmp),
        "LC_ALL": "C",
        "LANG": "C",
        "TZ": "UTC",
        "TERM": "dumb",
        # Child-shell blocks spawn the shell under test through this variable.
        "ZB_ZSH": shell_under_test,
    }
    return env


def kill_process_tree(pid: int) -> None:
    """SIGKILL a timed-out case and everything it left behind.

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
            }
        except subprocess.TimeoutExpired:
            kill_process_tree(proc.pid)
            try:
                out, err = proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, err = b"", b""
            return {
                "exit": -9,
                "stdout": out or b"",
                "stderr": err or b"",
                "timed_out": True,
            }


# ───────────────────────── sidecars ────────────────────────────────────────

def sidecar_path_for(script: Path) -> Path:
    return script.with_suffix(".expected.json")


def write_sidecar(block: Block, run: dict[str, Any], oracle: str) -> Path:
    script = CASES_DIR / block.script_name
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
        "ztst": {
            "status": block.status,
            "flags": block.flags,
            "description": block.description,
            "stdout": block.stdout,
            "stderr": block.stderr,
            "stdin": block.stdin,
            "stdout_pattern": block.stdout_pattern,
            "stderr_pattern": block.stderr_pattern,
        },
        "oracle": {
            "shell": oracle,
            "version": zsh_version(oracle),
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


def load_sidecar(block: Block) -> dict[str, Any] | None:
    sp = CASES_DIR / block.sidecar_name
    if not sp.is_file():
        return None
    try:
        return json.loads(sp.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


# ───────────────────────── ztst fidelity comparison ────────────────────────

def expected_bytes(lines: list[str]) -> bytes:
    if not lines:
        return b""
    return ("\n".join(lines) + "\n").encode("utf-8")


def _zsh_pattern_to_regex(pat: str) -> str:
    """Translate the small zsh extendedglob subset used by this slice.

    The two pattern expectations in A04 only use '*' and backslash-escaped
    literals.  We still handle '?' and bracket classes for completeness.
    """
    out = ["^"]
    i = 0
    while i < len(pat):
        c = pat[i]
        if c == "\\" and i + 1 < len(pat):
            nxt = pat[i + 1]
            if nxt in "*?[]\\":
                out.append(re.escape(nxt))
            else:
                out.append(re.escape(nxt))
            i += 2
            continue
        if c == "*":
            out.append(".*")
        elif c == "?":
            out.append(".")
        elif c == "[":
            j = i + 1
            if j < len(pat) and pat[j] == "!":
                j += 1
            if j < len(pat) and pat[j] == "]":
                j += 1
            while j < len(pat) and pat[j] != "]":
                j += 1
            cls = pat[i + 1:j]
            if cls.startswith("!"):
                cls = "^" + cls[1:]
            out.append("[" + cls.replace("\\", "\\\\") + "]")
            i = j + 1
            continue
        else:
            out.append(re.escape(c))
        i += 1
    out.append("$")
    return "".join(out)


def pattern_match_lines(patterns: list[str], actual: bytes) -> tuple[bool, str]:
    actual_lines = actual.decode("utf-8", "replace").splitlines()
    if len(patterns) != len(actual_lines):
        return False, f"line count {len(actual_lines)} != expected {len(patterns)}"
    for i, (pat, got) in enumerate(zip(patterns, actual_lines), start=1):
        rx = _zsh_pattern_to_regex(pat)
        if re.match(rx, got):
            continue
        return False, f"line {i} pattern {pat!r} did not match {got!r}"
    return True, ""


def _q_template_to_regex(template: str) -> str:
    """Turn a ztst ``q`` expected line into a regex.

    The ``q`` flag runs the expected text through ``${(e)...}`` *after* the
    chunk, so ``$var`` / ``${var}`` references are runtime values.  Replace
    those references with a non-greedy wildcard and escape everything else.
    The slice's two q blocks only use simple scalar references.
    """
    out = ["^"]
    i = 0
    while i < len(template):
        c = template[i]
        if c == "$" and i + 1 < len(template):
            nxt = template[i + 1]
            if nxt == "{":
                end = template.find("}", i + 2)
                if end != -1:
                    out.append(".+?")
                    i = end + 1
                    continue
            m = re.match(r"\$[A-Za-z_][A-Za-z0-9_]*", template[i:])
            if m:
                out.append(".+?")
                i += m.end()
                continue
            # Special parameters like $? $# $$ $1.
            m = re.match(r"\$[?#@*!$0-9-]", template[i:])
            if m:
                out.append(".+?")
                i += m.end()
                continue
        out.append(re.escape(c))
        i += 1
    out.append("$")
    return "".join(out)


def q_template_match_lines(templates: list[str], actual: bytes) -> tuple[bool, str]:
    actual_lines = actual.decode("utf-8", "replace").splitlines()
    if len(templates) != len(actual_lines):
        return False, f"line count {len(actual_lines)} != expected {len(templates)}"
    for i, (tpl, got) in enumerate(zip(templates, actual_lines), start=1):
        rx = _q_template_to_regex(tpl)
        if re.match(rx, got):
            continue
        return False, f"line {i} q-template {tpl!r} did not match {got!r}"
    return True, ""


def assess_fidelity(block: Block, sidecar: dict[str, Any]) -> dict[str, Any]:
    ora = sidecar["oracle"]
    actual_exit = int(ora["exit"])
    actual_out = base64.b64decode(ora["stdout_b64"])
    actual_err = base64.b64decode(ora["stderr_b64"])

    status_ok: bool | None = None
    if block.status != "-":
        status_ok = (int(block.status) == actual_exit)

    flags = block.flags
    q_flag = "q" in flags
    out_res: dict[str, Any] = {"mode": "none", "ok": True, "detail": ""}
    if "d" in flags:
        out_res = {"mode": "skipped-d-flag", "ok": True, "detail": ""}
    elif block.stdout_pattern:
        ok, detail = pattern_match_lines(block.stdout, actual_out)
        out_res = {"mode": "pattern", "ok": ok, "detail": detail}
    elif q_flag and block.stdout:
        ok, detail = q_template_match_lines(block.stdout, actual_out)
        out_res = {"mode": "q-template", "ok": ok, "detail": detail}
    elif block.stdout:
        exp = expected_bytes(block.stdout)
        ok = exp == actual_out
        detail = "" if ok else f"expected {exp!r} got {actual_out!r}"
        out_res = {"mode": "literal", "ok": ok, "detail": detail[:500]}
    else:
        ok = actual_out == b""
        out_res = {"mode": "literal-empty", "ok": ok,
                   "detail": "" if ok else f"unexpected stdout {actual_out!r}"[:500]}

    err_res: dict[str, Any] = {"mode": "none", "ok": True, "detail": ""}
    if "D" in flags:
        err_res = {"mode": "skipped-D-flag", "ok": True, "detail": ""}
    elif block.stderr_pattern:
        ok, detail = pattern_match_lines(block.stderr, actual_err)
        err_res = {"mode": "pattern", "ok": ok, "detail": detail}
    elif q_flag and block.stderr:
        # q expectations contain $var references expanded by ztst *after* the
        # chunk in the harness shell; match them as runtime templates.
        ok, detail = q_template_match_lines(block.stderr, actual_err)
        err_res = {"mode": "q-template", "ok": ok, "detail": detail}
    elif block.stderr:
        exp = expected_bytes(block.stderr)
        ok = exp == actual_err
        detail = "" if ok else f"expected {exp!r} got {actual_err!r}"
        err_res = {"mode": "literal", "ok": ok, "detail": detail[:500]}
    else:
        ok = actual_err == b""
        err_res = {"mode": "literal-empty", "ok": ok,
                   "detail": "" if ok else f"unexpected stderr {actual_err!r}"[:500]}

    streams_ok = out_res["ok"] and err_res["ok"] and status_ok is not False
    if q_flag:
        label = "q-match" if streams_ok else "q-mismatch"
    elif block.stdout_pattern or block.stderr_pattern:
        label = "pattern-match" if streams_ok else "mismatch"
    elif streams_ok:
        label = "exact"
    else:
        label = "mismatch"

    return {
        "label": label,
        "status_ok": status_ok,
        "stdout": out_res,
        "stderr": err_res,
        "setup_override": (block.file_stem, block.index) in SETUP_OVERRIDES,
    }


# ───────────────────────── case collection ────────────────────────────────

def collect(ztst_dir: Path) -> tuple[list[tuple[Block, list[str]]], list[str]]:
    collected: list[tuple[Block, list[str]]] = []
    warnings: list[str] = []
    for stem, fid, area in SLICE:
        path = ztst_dir / f"{stem}.ztst"
        if not path.is_file():
            warnings.append(f"missing {path}")
            continue
        prep, blocks = parse_ztst(path, fid, area)
        for b in blocks:
            collected.append((b, prep))
            for w in b.parse_warnings:
                warnings.append(f"{stem}#{b.index}: {w}")
    return collected, warnings


# ───────────────────────── subcommands ─────────────────────────────────────

def cmd_extract(args: argparse.Namespace) -> int:
    ztst_dir = find_ztst_dir(args.ztst_dir)
    oracle = args.oracle
    collected, warnings = collect(ztst_dir)
    CASES_DIR.mkdir(parents=True, exist_ok=True)
    written = 0
    for block, prep in collected:
        script = CASES_DIR / block.script_name
        script.write_text(render_case(block, prep, oracle), encoding="utf-8")
        os.chmod(script, 0o755)
        written += 1
    # Remove stale generated cases for this slice (only files matching prefixes).
    valid_names = {b.script_name for b, _ in collected} | {b.sidecar_name for b, _ in collected}
    for p in CASES_DIR.glob("A0[3467]*"):
        if p.name not in valid_names and (p.suffix == ".sh" or p.name.endswith(".expected.json")):
            p.unlink()
    print(f"extract: {written} cases written to {CASES_DIR}")
    for w in warnings:
        print(f"extract warning: {w}", file=sys.stderr)
    return 0 if not warnings else 0  # warnings are reported, not fatal


def cmd_capture(args: argparse.Namespace) -> int:
    ztst_dir = find_ztst_dir(args.ztst_dir)
    oracle = args.oracle
    if not Path(oracle).is_file():
        print(f"capture: oracle shell not found: {oracle}", file=sys.stderr)
        return 2
    collected, _ = collect(ztst_dir)
    CASES_DIR.mkdir(parents=True, exist_ok=True)
    ok = 0
    for block, prep in collected:
        script = CASES_DIR / block.script_name
        if not script.is_file():
            script.write_text(render_case(block, prep, oracle), encoding="utf-8")
            os.chmod(script, 0o755)
        run = run_case(oracle, script, args.timeout)
        write_sidecar(block, run, oracle)
        if not run["timed_out"]:
            ok += 1
        else:
            print(f"capture TIMEOUT {block.script_name}", file=sys.stderr)
    print(f"capture: {ok}/{len(collected)} cases captured from {oracle} ({zsh_version(oracle)})")
    return 0


def _validate_one(shell: str, block: Block, timeout: float) -> dict[str, Any]:
    script = CASES_DIR / block.script_name
    sidecar = load_sidecar(block)
    if sidecar is None:
        return {"case": block.case_id, "status": "missing-sidecar",
                "fields": ["sidecar"], "detail": ""}
    if not script.is_file():
        return {"case": block.case_id, "status": "missing-script",
                "fields": ["script"], "detail": ""}
    run = run_case(shell, script, timeout)
    ora = sidecar["oracle"]
    exp_exit = int(ora["exit"])
    exp_out = base64.b64decode(ora["stdout_b64"])
    exp_err = base64.b64decode(ora["stderr_b64"])
    fields: list[str] = []
    if run["timed_out"]:
        fields.append("timeout")
    if run["exit"] != exp_exit:
        fields.append("exit")
    if run["stdout"] != exp_out:
        fields.append("stdout")
    if run["stderr"] != exp_err:
        fields.append("stderr")
    status = "pass" if not fields else "fail"
    detail = ""
    if "stdout" in fields:
        detail += f" stdout exp={exp_out[:200]!r} got={run['stdout'][:200]!r}"
    if "stderr" in fields:
        detail += f" stderr exp={exp_err[:200]!r} got={run['stderr'][:200]!r}"
    if "exit" in fields:
        detail += f" exit exp={exp_exit} got={run['exit']}"
    return {
        "case": block.case_id,
        "script": block.script_name,
        "source": f"{block.file_stem}.ztst#{block.index}",
        "status": status,
        "fields": fields,
        "expected_exit": exp_exit,
        "actual_exit": run["exit"],
        "timed_out": run["timed_out"],
        "detail": detail.strip()[:1000],
    }


def cmd_validate(args: argparse.Namespace) -> int:
    ztst_dir = find_ztst_dir(args.ztst_dir)
    shell = args.shell
    if not Path(shell).is_file():
        print(f"validate: shell not found: {shell}", file=sys.stderr)
        return 2
    collected, _ = collect(ztst_dir)
    results = [_validate_one(shell, b, args.timeout) for b, _ in collected]
    passed = sum(1 for r in results if r["status"] == "pass")
    failed = sum(1 for r in results if r["status"] == "fail")
    missing = sum(1 for r in results if r["status"].startswith("missing"))
    is_oracle = Path(shell).resolve() == Path(DEFAULT_ORACLE).resolve() or \
        os.path.realpath(shell) == os.path.realpath(DEFAULT_ORACLE)

    per_file: dict[str, dict[str, int]] = {}
    for (b, _), r in zip(collected, results):
        d = per_file.setdefault(b.file_id, {"total": 0, "pass": 0, "fail": 0, "missing": 0})
        d["total"] += 1
        if r["status"] == "pass":
            d["pass"] += 1
        elif r["status"] == "fail":
            d["fail"] += 1
        else:
            d["missing"] += 1

    for r in results:
        if r["status"] != "pass":
            print(f"  {r['status'].upper():7s} {r['case']} {r.get('detail','')[:160]}")

    print(f"validate: shell={shell} ({zsh_version(shell)}) "
          f"mode={'oracle-self-check' if is_oracle else 'differential'}")
    for fid in sorted(per_file):
        d = per_file[fid]
        print(f"  {fid}: {d['pass']}/{d['total']} pass "
              f"({d['fail']} fail, {d['missing']} missing)")
    print(f"validate: TOTAL {passed}/{len(results)} pass, {failed} fail, {missing} missing")

    report = {
        "schema": "zshblood-ztst-validation/1",
        "shell": str(Path(shell).resolve()),
        "shell_version": zsh_version(shell),
        "mode": "oracle-self-check" if is_oracle else "differential",
        "total": len(results),
        "passed": passed,
        "failed": failed,
        "missing": missing,
        "per_file": per_file,
        "results": results,
    }
    if args.json:
        jp = Path(args.json)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
        print(f"validate: report -> {jp}")
    return 0 if failed == 0 and missing == 0 else 1


# ───────────────────────── matrix generation ───────────────────────────────

def _exclusion_candidates(blocks: list[Block]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for name, pat, note in MECHANISM_RULES:
        ids = [f"{b.file_id}#{b.index}" for b in blocks
               if re.search(pat, "\n".join(b.code_lines), flags=re.MULTILINE)]
        disposition = "keep-extracted"
        if name in ("child-shell", "module-parameter", "coproc",
                    "process-substitution", "function-introspection"):
            disposition = "keep-oracle-case; defer-candidate-feature"
        out.append({
            "category": name,
            "block_count": len(ids),
            "blocks": ids,
            "evidence_regex": pat,
            "reason": note,
            "disposition": disposition,
        })
    # Explicit absence scans for categories that must be zero in this slice.
    absence = [
        ("interactive-zle", r"\bzle\b|\bvared\b|compadd|compinit|read -[ekq]|zpty"),
        ("zmodload-explicit", r"^\s*zmodload\b"),
        ("history", r"\bhistory\b|fc -|print -s"),
        ("completion", r"\bcomp(init|add|def)\b"),
        ("network", r"\bztcp\b|\bzftp\b|/dev/tcp|curl|wget"),
    ]
    for name, pat in absence:
        ids = [f"{b.file_id}#{b.index}" for b in blocks
               if re.search(pat, "\n".join(b.code_lines), flags=re.MULTILINE)]
        out.append({
            "category": name,
            "block_count": len(ids),
            "blocks": ids,
            "evidence_regex": pat,
            "reason": "Absence scan for out-of-v0.1 interactive/module/network mechanisms.",
            "disposition": "none-found" if not ids else "review-required",
        })
    return out


def build_matrix(ztst_dir: Path) -> dict[str, Any]:
    collected, warnings = collect(ztst_dir)
    all_blocks = [b for b, _ in collected]

    validation: dict[str, Any] | None = None
    if DEFAULT_VALIDATION_JSON.is_file():
        try:
            validation = json.loads(DEFAULT_VALIDATION_JSON.read_text("utf-8"))
        except json.JSONDecodeError:
            validation = None
    val_by_case: dict[str, dict[str, Any]] = {}
    if validation:
        for r in validation.get("results", []):
            val_by_case[r["case"]] = r

    files_summary: list[dict[str, Any]] = []
    matrix_blocks: list[dict[str, Any]] = []
    for stem, fid, area in SLICE:
        fb = [b for b in all_blocks if b.file_stem == stem]
        n = len(fb)
        sidecars = sum(1 for b in fb if load_sidecar(b) is not None)
        vpass = sum(1 for b in fb if val_by_case.get(b.case_id, {}).get("status") == "pass")
        fidelities: dict[str, int] = {}
        for b in fb:
            sc = load_sidecar(b)
            fid_label = "no-sidecar"
            fidelity: dict[str, Any] | None = None
            if sc:
                fidelity = assess_fidelity(b, sc)
                fid_label = fidelity["label"]
            fidelities[fid_label] = fidelities.get(fid_label, 0) + 1
            tags, mechanisms, mech_notes = analyze(b)
            vr = val_by_case.get(b.case_id)
            code_text = "\n".join(b.code_lines)
            interactive = bool(re.search(
                r"\bzle\b|\bvared\b|\bcomp(init|add|def)\b|\bzpty\b|"
                r"read -[A-Za-z]*[ekq]|history|fc -[a-zA-Z]*[slw]",
                code_text))
            module_dependent = (
                "module-parameter" in mechanisms
                or bool(re.search(r"^\s*zmodload\b", code_text, re.MULTILINE)))
            matrix_blocks.append({
                "file": fid,
                "file_stem": stem,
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
                "child_shell": "child-shell" in mechanisms,
                "uses_coproc": "coproc" in mechanisms,
                "setup_override": (stem, b.index) in SETUP_OVERRIDES,
                "oracle_sidecar": sc is not None,
                "validation_status": vr["status"] if vr else "not-validated",
                "validation_fields": vr.get("fields", []) if vr else [],
                "fidelity": fidelity,
                "source_lines": [b.code_start_line, b.status_line],
            })
        files_summary.append({
            "file": fid,
            "stem": stem,
            "area": area,
            "title": {"A03": "quoting", "A04": "redirection",
                      "A06": "assignment", "A07": "control"}[fid],
            "blocks": n,
            "sidecars": sidecars,
            "validation_pass": vpass,
            "fidelity": fidelities,
        })

    # Feature tag rollup.
    tag_counts: dict[str, list[str]] = {}
    for mb in matrix_blocks:
        for t in mb["features"]:
            tag_counts.setdefault(t, []).append(f"{mb['file']}#{mb['index']}")
    feature_rollup = [
        {"tag": t, "count": len(ids), "blocks": ids}
        for t, ids in sorted(tag_counts.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]

    exclusions = _exclusion_candidates(all_blocks)

    totals = {
        "blocks": len(all_blocks),
        "sidecars": sum(1 for b in all_blocks if load_sidecar(b) is not None),
        "validation_pass": sum(1 for mb in matrix_blocks if mb["validation_status"] == "pass"),
        "validation_fail": sum(1 for mb in matrix_blocks if mb["validation_status"] == "fail"),
        "setup_overrides": sum(1 for mb in matrix_blocks if mb["setup_override"]),
        "child_shell": sum(1 for b in all_blocks if "child-shell" in analyze(b)[1]),
        "module_parameter": sum(1 for b in all_blocks if "module-parameter" in analyze(b)[1]),
        "coproc": sum(1 for b in all_blocks if "coproc" in analyze(b)[1]),
    }
    fidelity_totals: dict[str, int] = {}
    for mb in matrix_blocks:
        lab = mb["fidelity"]["label"] if mb["fidelity"] else "no-sidecar"
        fidelity_totals[lab] = fidelity_totals.get(lab, 0) + 1

    return {
        "schema": "zshblood-ztst-matrix/1",
        "generated_by": "tools/ztst_matrix.py",
        "ztst_dir": str(ztst_dir),
        "oracle": DEFAULT_ORACLE,
        "oracle_version": zsh_version(DEFAULT_ORACLE),
        "validation_report": str(DEFAULT_VALIDATION_JSON.relative_to(ROOT))
        if DEFAULT_VALIDATION_JSON.is_file() else None,
        "validation_shell": validation.get("shell") if validation else None,
        "validation_mode": validation.get("mode") if validation else None,
        "totals": totals,
        "fidelity_totals": fidelity_totals,
        "files": files_summary,
        "feature_rollup": feature_rollup,
        "exclusion_candidates": exclusions,
        "blocks": matrix_blocks,
        "parse_warnings": warnings,
    }


def _md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def write_matrix_md(matrix: dict[str, Any], out: Path) -> None:
    L: list[str] = []
    add = L.append
    add("# ztst parity matrix - v0.1 mandatory slice (A03/A04/A06/A07)")
    add("")
    add("<!-- AUTO-GENERATED by tools/ztst_matrix.py. Do not edit by hand; run:")
    add("     python3 tools/ztst_matrix.py all -->")
    add("")
    add("This is the implementation-ready block matrix for the locked v0.1 ztst")
    add("slice.  Every upstream block has one standalone reproduction under")
    add("[`tests/ztst_cases/`](../../tests/ztst_cases/) with a zsh-captured")
    add("`.expected.json` sidecar.  The upstream suite is read from")
    add(f"`{matrix['ztst_dir']}` (zsh 5.9.3 reference; never modified, never vendored).")
    add("")
    add("## 1. Summary")
    add("")
    add(f"- Oracle: `{matrix['oracle']}` -> {matrix['oracle_version']}")
    if matrix.get("validation_report"):
        add(f"- Last validation report: [`{matrix['validation_report']}`]"
            f"(validation.json) mode `{matrix.get('validation_mode')}` "
            f"shell `{matrix.get('validation_shell')}`")
    add(f"- Total blocks: **{matrix['totals']['blocks']}**; "
        f"sidecars: **{matrix['totals']['sidecars']}**; "
        f"oracle-validated pass: **{matrix['totals']['validation_pass']}**; "
        f"fail: **{matrix['totals']['validation_fail']}**")
    add(f"- Cross-block carried-state setup overrides: "
        f"**{matrix['totals']['setup_overrides']}** cases "
        f"(see `SETUP_OVERRIDES` in `tools/ztst_matrix.py`)")
    add(f"- Child-shell blocks: **{matrix['totals']['child_shell']}**; "
        f"zsh/parameter introspection blocks: **{matrix['totals']['module_parameter']}**; "
        f"coprocess blocks: **{matrix['totals']['coproc']}**")
    add("")
    add("### Per-file counts")
    add("")
    add("| File | Feature area | Upstream title | Blocks | Cases+sidecars | zsh validate pass | Fidelity breakdown |")
    add("| --- | --- | --- | ---: | ---: | ---: | --- |")
    for f in matrix["files"]:
        fid = f["fidelity"]
        fid_s = ", ".join(f"{k}={v}" for k, v in sorted(fid.items())) or "-"
        add(f"| {f['file']} | {f['area']} | {f['title']} | {f['blocks']} | "
            f"{f['sidecars']} | {f['validation_pass']}/{f['blocks']} | {fid_s} |")
    ft = matrix["fidelity_totals"]
    add(f"| **Total** |  |  | **{matrix['totals']['blocks']}** | "
        f"**{matrix['totals']['sidecars']}** | "
        f"**{matrix['totals']['validation_pass']}/{matrix['totals']['blocks']}** | "
        f"{', '.join(f'{k}={v}' for k,v in sorted(ft.items()))} |")
    add("")
    add("### Fidelity legend")
    add("")
    add("- `exact`: standalone case stdout/stderr/exit byte-match the upstream "
        "`>`/`?`/status expectation (the eval-in-function context preserves "
        "`(eval):N` locations and function-local typeset scope).")
    add("- `pattern-match`: upstream uses `*>`/`*?` extended-glob patterns; the "
        "sidecar holds concrete bytes and the matrix checker applies the zsh "
        "pattern subset (the two A04 fd-error patterns).")
    add("- `q-match`: upstream block carries the `q` flag; expected text contains "
        "`$var` references that ztst expands after the chunk. The checker matches "
        "them as runtime templates against the sidecar's concrete bytes (the two "
        "A04 fd-allocation blocks, where the fd number is inherently dynamic).")
    add("- `mismatch`: extracted case does not yet reproduce the upstream "
        "expectation (needs a setup override or parser fix).")
    add("- `no-sidecar`: run `python3 tools/ztst_matrix.py capture`.")
    add("")
    add("### Candidate (zsh-blood) status")
    add("")
    add("This triage pass does **not** build or run zsh-blood.  On this matrix "
        "branch the candidate status for every block is **blocked / not yet "
        "measured**: the branch base `83a3e33` predates the execution engine on "
        "`main` (`13bfb27`).  Once a candidate binary exists, run:")
    add("")
    add("```sh")
    add("python3 tools/ztst_matrix.py validate --shell /abs/path/to/zsh-blood \\")
    add("  --json docs/ztst/validation-candidate.json")
    add("```")
    add("")
    add("The committed `.expected.json` sidecars are the byte oracle for that run.")
    add("")

    # Feature rollup
    add("## 2. Cross-cutting feature rollup")
    add("")
    add("Counts are multi-label (a block can touch several features). Block ids "
        "use `<FILE>#<index>`.")
    add("")
    add("| Feature tag | Blocks | Block ids |")
    add("| --- | ---: | --- |")
    for fr in matrix["feature_rollup"]:
        ids = ", ".join(fr["blocks"][:40])
        if len(fr["blocks"]) > 40:
            ids += f", … (+{len(fr['blocks'])-40})"
        add(f"| `{fr['tag']}` | {fr['count']} | {ids} |")
    add("")

    # Exclusion candidates
    add("## 3. Exclusion / deferral candidates (evidence-based)")
    add("")
    add("No block is removed from the extracted oracle corpus: every block runs "
        "deterministically under `/usr/bin/zsh` 5.9.3 in a clean environment. "
        "The table below lists mechanisms that are *candidates* for deferral when "
        "implementing the zsh-blood v0.1 gate, with the exact matched blocks and "
        "the reproducible scan regex. `none-found` rows are absence evidence.")
    add("")
    add("| Category | Blocks | Disposition | Evidence / reason | Block ids |")
    add("| --- | ---: | --- | --- | --- |")
    for ex in matrix["exclusion_candidates"]:
        ids = ", ".join(ex["blocks"][:24])
        if len(ex["blocks"]) > 24:
            ids += f", … (+{len(ex['blocks'])-24})"
        add(f"| `{ex['category']}` | {ex['block_count']} | {ex['disposition']} | "
            f"{_md_escape(ex['reason'])} | {_md_escape(ids)} |")
    add("")
    add("### Notes on specific candidate mechanisms")
    add("")
    add("- **Child-shell blocks (11):** A04 #52-#61 (10) and A07 #2 (1) spawn "
        "`$ZTST_testdir/../Src/zsh`. Extracted scripts rewrite that token to "
        "`\"${ZB_ZSH:-/usr/bin/zsh}\"`; the validator exports `ZB_ZSH` to the "
        "shell under test, so a future candidate run exercises the candidate as "
        "both parent and child. Upstream stderr prefixes are `zsh:` because the "
        "child argv[0] basename is `zsh`; a `zsh-blood` child may print a "
        "different program name, which is an expected, documented normalisation.")
    add("- **zsh/parameter introspection:** `$functions[...]`, `$pipestatus` "
        "and `which -x2` are used by A04 #22, #45, #47, #66, #69, #73, #74. "
        "A direct probe (`zsh -f` with clean env) shows `functions`, `options` "
        "and `pipestatus` are populated without an explicit `zmodload` on this "
        "host; the upstream harness itself loads `zsh/parameter`. Function-source "
        "pretty printing is the most implementation-specific output in the slice.")
    add("- **Coprocess:** A04 #25 uses `coproc` + `>&p`/`<&p`; it terminates "
        "within the block and is deterministic, but coprocess/job control can be "
        "deferred past the first v0.1 gate if needed.")
    add("- **Locale/metafied bytes:** A03 #5 and #9 exercise `$'\\M-...'` and "
        "embedded NUL; the validator pins `LC_ALL=C`/`LANG=C`/`TZ=UTC`, matching "
        "`ztst.zsh` (`unset -m LC_*; export LANG=C`). Output is numeric codepoints "
        "and is locale-stable.")
    add("- **Filesystem state:** A04 #76 runs under `umask 0777` but asserts only "
        "heredoc/herestring content, not modes; the validator runs as an "
        "unprivileged user. A04 #34 does `rm -f *` and A06 #76 does `rm -rf "
        "gatest*`, but only inside the script's private `mktemp` scratch dir.")
    add("- **Interactive/ZLE/completion/history/zpty/network:** the absence scans "
        "in the table return 0 blocks for this slice; nothing interactive is "
        "silently excluded because none is present.")
    add("")

    # Per-file detail
    add("## 4. Per-block matrix")
    add("")
    for f in matrix["files"]:
        add(f"### {f['file']} {f['title']} ({f['blocks']} blocks)")
        add("")
        add("| # | Case | ztst | Feature tags | Oracle | Fidelity | Candidate | Notes |")
        add("| ---: | --- | --- | --- | --- | --- | --- | --- |")
        fblocks = [b for b in matrix["blocks"] if b["file"] == f["file"]]
        for b in fblocks:
            case_link = (f"[{b['index']:02d}](../../tests/ztst_cases/{b['script']}) "
                         f"`{b['case_id']}`")
            ztst = f"{b['ztst_status']}" + (f" `{b['ztst_flags']}`" if b["ztst_flags"] else "")
            tags = ", ".join(b["features"][:6])
            if len(b["features"]) > 6:
                tags += ", …"
            oracle = b["validation_status"]
            if b["validation_status"] == "pass":
                oracle = "✅ pass"
            elif b["validation_status"] == "fail":
                oracle = "❌ fail"
            elif b["oracle_sidecar"]:
                oracle = "captured"
            else:
                oracle = "—"
            fid = b["fidelity"]["label"] if b["fidelity"] else "no-sidecar"
            cand = "blocked"
            notes_bits = []
            if b["setup_override"]:
                notes_bits.append("carried-state setup")
            if "child-shell" in b["mechanisms"]:
                notes_bits.append("child-shell")
            if "module-parameter" in b["mechanisms"]:
                notes_bits.append("zsh/parameter")
            if "coproc" in b["mechanisms"]:
                notes_bits.append("coproc")
            if b["stdout_pattern"] or b["stderr_pattern"]:
                notes_bits.append("glob-pattern expected")
            if b["ztst_flags"] == "q":
                notes_bits.append("q-expanded expected")
            notes = "; ".join(notes_bits)
            add(f"| {b['index']} | {case_link} | {ztst} | {_md_escape(tags)} | "
                f"{oracle} | {fid} | {cand} | {_md_escape(notes)} |")
        add("")

    # A01/A05 dependency note
    add("## 5. A01/A05 dependency note (not extracted in this pass)")
    add("")
    add("The slice sits on top of general grammar and execution behaviour owned "
        "by two neighbouring files:")
    add("")
    add("- `A01grammar.ztst` contains **109** blocks covering lexing/grammar "
        "(quoting tokens, operators, compound commands, redirection grammar). "
        "A03 quoting and the parse-time parts of A04/A06/A07 depend on it.")
    add("- `A05execution.ztst` contains **39** blocks covering execution "
        "semantics (simple commands, `$0`, PATH lookup, exit status, aliases). "
        "The runtime parts of redirection/assignment/control depend on it.")
    add("")
    add("These are intentionally not extracted here (outside the locked "
        "A03/A04/A06/A07 slice); they should be triaged by the same tooling in a "
        "later pass. Several A04 child-shell blocks additionally depend on the "
        "CLI/`-c`/stdin entry paths that A05 exercises.")
    add("")

    # Reproduce
    add("## 6. Reproduce")
    add("")
    add("```sh")
    add("cd /var/tmp/zshblood-ztst-matrix   # or this worktree root")
    add("")
    add("# 1) Regenerate scripts + capture zsh sidecars + validate + matrix:")
    add("python3 tools/ztst_matrix.py all")
    add("")
    add("# Individual steps:")
    add("python3 tools/ztst_matrix.py extract")
    add("python3 tools/ztst_matrix.py capture --oracle /usr/bin/zsh")
    add("python3 tools/ztst_matrix.py validate --shell /usr/bin/zsh \\")
    add("  --json docs/ztst/validation.json")
    add("python3 tools/ztst_matrix.py matrix")
    add("")
    add("# Point at a different upstream checkout:")
    add("python3 tools/ztst_matrix.py --ztst-dir /path/to/zsh-5.9.3/Test all")
    add("```")
    add("")
    add("## 7. Limitations")
    add("")
    add("- Sidecars are captured from the standalone extracted scripts, not "
        "copied from upstream `>`/`?` lines; the `fidelity` field/matrix column "
        "is the automated cross-check against the upstream expectation. The two "
        "`q`-flag blocks are matched as runtime templates and the two "
        "`*?`/`*>` blocks as zsh glob patterns; all other blocks are exact "
        "byte/status matches.")
    add("- The runner compares exit code and raw stdout/stderr bytes only; it "
        "does not snapshot filesystem trees (the upstream blocks' file "
        "side-effects are exercised inside private mktemp dirs). "
        "`tools/oracle.py` provides filesystem snapshots for the project corpus.")
    add("- Child-shell blocks are parameterised through `ZB_ZSH`; candidate "
        "stderr program-name prefixes (`zsh:` vs `zsh-blood:`) are a known "
        "normalisation not yet applied.")
    add("- Associative-array and fd-allocation output is deterministic for a "
        "fixed zsh build and clean fd table, but is build/environment specific; "
        "the committed sidecars are from this host's `/usr/bin/zsh` 5.9.3.")
    add("- This matrix branch does not build zsh-blood; candidate status is "
        "recorded as blocked rather than measured.")
    add("")

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), encoding="utf-8")


def cmd_matrix(args: argparse.Namespace) -> int:
    ztst_dir = find_ztst_dir(args.ztst_dir)
    matrix = build_matrix(ztst_dir)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = DOCS_DIR / "matrix.json"
    json_path.write_text(json.dumps(matrix, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")
    md_path = DOCS_DIR / "matrix.md"
    write_matrix_md(matrix, md_path)
    print(f"matrix: {matrix['totals']['blocks']} blocks -> {md_path}")
    print(f"matrix: machine data -> {json_path}")
    print(f"matrix: totals {json.dumps(matrix['totals'])}")
    print(f"matrix: fidelity {json.dumps(matrix['fidelity_totals'])}")
    for w in matrix["parse_warnings"]:
        print(f"matrix warning: {w}", file=sys.stderr)
    return 0


def cmd_all(args: argparse.Namespace) -> int:
    rc = cmd_extract(args)
    if rc:
        return rc
    rc = cmd_capture(args)
    if rc:
        return rc
    vargs = argparse.Namespace(**vars(args))
    vargs.json = str(DEFAULT_VALIDATION_JSON)
    if not hasattr(vargs, "shell") or not vargs.shell:
        vargs.shell = args.oracle
    rc = cmd_validate(vargs)
    if rc:
        # Validation mismatch still allows matrix generation for triage, but
        # surface the failure after writing the matrix.
        cmd_matrix(args)
        return rc
    return cmd_matrix(args)


# ───────────────────────── CLI ─────────────────────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--ztst-dir", default="", help="upstream Test/ directory")
    common.add_argument("--oracle", default=DEFAULT_ORACLE,
                        help="oracle shell used to capture sidecars (default /usr/bin/zsh)")
    common.add_argument("--timeout", type=float, default=10.0,
                        help="per-case timeout seconds (default 10)")

    ap.add_argument("--ztst-dir", default="", help="upstream Test/ directory")
    ap.add_argument("--oracle", default=DEFAULT_ORACLE,
                    help="oracle shell used to capture sidecars (default /usr/bin/zsh)")
    ap.add_argument("--timeout", type=float, default=10.0,
                    help="per-case timeout seconds (default 10)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("extract", parents=[common], help="write standalone .sh cases")
    sub.add_parser("capture", parents=[common],
                   help="capture .expected.json from the oracle")

    pv = sub.add_parser("validate", parents=[common],
                        help="run cases against a shell vs sidecars")
    pv.add_argument("--shell", default=DEFAULT_ORACLE, help="shell under test")
    pv.add_argument("--json", default=str(DEFAULT_VALIDATION_JSON),
                    help="validation report JSON path")

    sub.add_parser("matrix", parents=[common],
                   help="regenerate docs/ztst/matrix.md + matrix.json")
    sub.add_parser("all", parents=[common],
                   help="extract + capture + validate(oracle) + matrix")

    args = ap.parse_args()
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
