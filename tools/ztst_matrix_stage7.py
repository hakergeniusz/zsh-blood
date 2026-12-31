#!/usr/bin/env python3
"""Stage-7 ztst extractor / oracle-capture / validator for zsh-blood.

Extracts the interactive / PTY / ZLE / completion ztst categories from the
read-only upstream zsh ``Test/`` directory into standalone reproduction scripts
with oracle-captured sidecars:

  W02jobs, W03jobparameters, X02zlevi, X03zlebindkey, X04zlehighlight,
  Y01completion, Y02compmatch, Y03arguments

Every extracted case starts a private PTY with the available ``zsh/zpty``
module, mirrors the upstream per-file ``%prep`` and small helper harness needed
to drive ZLE/completion, and reproduces one upstream test block.  The upstream
``Test/`` tree is never copied into this repository and never modified.

Subcommands
-----------
extract   parse upstream .ztst files and (re)write .sh cases
capture   run every case with the oracle and (re)write .expected.json
validate  run every case with --shell (twice for determinism) vs sidecar
matrix    write docs/ztst/matrix-stage7.{md,json} and cases README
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
import ztst_matrix_stage6 as s6  # noqa: E402

ROOT = base.ROOT
CASES_DIR = ROOT / "tests" / "ztst_cases_stage7"
DOCS_DIR = ROOT / "docs" / "ztst"
DEFAULT_ORACLE = base.DEFAULT_ORACLE

SLICE: list[tuple[str, str, str, str, str]] = [
    ("W02jobs", "W02", "jobs", "jobs", "interactive job control"),
    ("W03jobparameters", "W03", "jobs", "jobparameters",
     "interactive job control with parameter state"),
    ("X02zlevi", "X02", "zle", "zlevi", "vi mode of ZLE"),
    ("X03zlebindkey", "X03", "zle", "zlebindkey", "bindkey command"),
    ("X04zlehighlight", "X04", "zle", "zlehighlight",
     "region_highlight, true-color and near-color"),
    ("Y01completion", "Y01", "completion", "completion",
     "completion system"),
    ("Y02compmatch", "Y02", "completion", "compmatch",
     "completion system matching control"),
    ("Y03arguments", "Y03", "completion", "arguments", "_arguments"),
]

STEM_BY_FILE: dict[str, tuple[str, str, str, str]] = {
    stem: (fid, area, short, title)
    for stem, fid, area, short, title in SLICE
}

COMPTEST_STEMS = {
    "X02zlevi",
    "X03zlebindkey",
    "Y01completion",
    "Y02compmatch",
    "Y03arguments",
}

# Blocks deliberately not extracted as standalone cases.  Empty unless a block
# cannot be reproduced unattended and deterministically on this host.
EXCLUSIONS: dict[tuple[str, int], dict[str, str]] = {}


def find_ztst_dir(explicit: str = "") -> Path:
    return base.find_ztst_dir(explicit)


def parse_ztst_raw(path: Path, file_id: str, area: str) -> tuple[list[str], list[base.Block]]:
    return s6.parse_ztst_raw(path, file_id, area)


# ───────────────────────── harness / prelude text ──────────────────────────

_ZSH_TEST_LANG_FUNC = r'''ZTST_find_UTF8 () {
  setopt multibyte
  local langs=(en_{US,GB}.{UTF-,utf}8 en.UTF-8
               ${(M)$(locale -a 2>/dev/null):#*.(utf8|UTF-8)})
  for LANG in $langs; do
    if [[ é = ? ]]; then
      echo $LANG
      return
    fi
  done
}
'''

COMPTEST_HARNESS = r'''
# --- stage-7 PTY/completion harness (self-contained) ---
zb_zpty_wait() {
  local zb_pat=$1 zb_timeout=${2:-20} zb_cut=${3:-} zb_chunk zb_buf= zb_start=$SECONDS zb_loops=0
  while (( SECONDS - zb_start < zb_timeout && zb_loops < zb_timeout * 50000 )); do
    (( zb_loops++ ))
    if zpty -r -t zsh zb_chunk 2>/dev/null && [[ -n $zb_chunk ]]; then
      zb_buf+=$zb_chunk
      if [[ $zb_buf == ${~zb_pat} ]]; then
        if [[ -n $zb_cut ]]; then
          if [[ $zb_pat == *"<WIDGET><finish>"* ]]; then
            local zb_pre=${zb_buf%%"<WIDGET><finish>"*}"<WIDGET><finish>"
            local zb_rest=${zb_buf#*"<WIDGET><finish>"}
            zb_buf=$zb_pre${zb_rest%%"$zb_cut"*}$zb_cut
          else
            zb_buf=${zb_buf%%"$zb_cut"*}$zb_cut
          fi
        fi
        zb_log=$zb_buf
        return 0
      fi
    else
      sleep 0.01
    fi
  done
  zb_log=$zb_buf
  return 1
}
zb_zpty_flush() {
  local zb_junk
  while zpty -r -t zsh zb_junk 2>/dev/null; do
    [[ -n $zb_junk ]] || break
  done
}
zpty_flush() { zb_zpty_flush; }
zpty_run() {
  zpty -w zsh "$*"
  zb_zpty_wait '*<PROMPT>*' 20 '<PROMPT>' || {
    print "prompt hasn't appeared."
    return 1
  }
  zb_zpty_flush
}
comptesteval() {
  local zb_eval_file="$zb_scratch/.zb-comptest-eval"
  () {
    setopt localoptions NO_CLOBBER
    print -lr - "$@" >| "$zb_eval_file"
  } "$@"
  zpty -w zsh ". ${(q)zb_eval_file}"
  zb_zpty_wait '*<PROMPT>*' 20 '<PROMPT>' || {
    print "prompt hasn't appeared."
    return 1
  }
  zb_zpty_flush
  return 0
}
zletest() {
  local zb_first=0 zb_input
  for zb_input in "$@"; do
    (( zb_first++ )) && sleep 0.02
    zpty -n -w zsh "$zb_input"
  done
  zpty -n -w zsh $'\C-X'
  zb_zpty_wait '*<WIDGET><finish>*<PROMPT>*' 20 '<PROMPT>' || {
    print "failed to invoke finish widget."
    return 1
  }
  print -lr "${(@)${(@ps:\r\n:)zb_log##*<WIDGET><finish>}[2,-2]}"
}
comptest() {
  local zb_input="$*"
  zpty -n -w zsh "$zb_input"$'\C-Z'
  zb_zpty_wait '*<WIDGET><finish>*<PROMPT>*' 20 '<PROMPT>' || {
    print "failed to invoke finish widget."
    return 1
  }
  local zb_logs zb_part
  setopt localoptions extendedglob
  zb_logs=(${(s:<WIDGET>:)zb_log})
  shift zb_logs
  for zb_part in "$zb_logs[@]"; do
    if [[ "$zb_part" = (#b)*$'<LBUFFER>'(*)$'</LBUFFER>\r\n<RBUFFER>'(*)$'</RBUFFER>'* ]]; then
      print -lr "line: {$match[1]}{$match[2]}"
    fi
    while (( ${(N)zb_part#*(#b)(<LC><(??)><RC>(*)<EC>|<DESCRIPTION>(*)</DESCRIPTION>|<MESSAGE>(*)</MESSAGE>|<COMPADD>(*)</COMPADD>|<INSERT_POSITIONS>(*)</INSERT_POSITIONS>)} )); do
      zb_part="${zb_part[$mend[1]+1,-1]}"
      if (( 0 <= $mbegin[2] )); then
        if [[ $match[2] != TC && $match[3] != \ # ]]; then
          print -lr "$match[2]:{${match[3]%${(%):-%E}}}"
        fi
      elif (( 0 <= $mbegin[4] )); then
        print -lr "DESCRIPTION:{$match[4]}"
      elif (( 0 <= $mbegin[5] )); then
        print -lr "MESSAGE:{$match[5]}"
      elif (( 0 <= $mbegin[6] )); then
        print -lr "COMPADD:{${${match[6]}//[$'\r\n']/}}"
      elif (( 0 <= $mbegin[7] )); then
        print -lr "INSERT_POSITIONS:{${${match[7]}//[$'\r\n']/}}"
      fi
    done
  done
}
comptestinit() {
  setopt extendedglob
  fpath=( /usr/share/zsh/functions/*~*/CVS(/)
          /usr/share/zsh/functions/Completion
          /usr/share/zsh/functions/Completion/*(/) )
  zmodload zsh/zpty || return $?
  comptest_zsh=${ZSH:-${ZB_ZSH:-/usr/bin/zsh}}
  comptest_keymap=e
  local opt
  while getopts vz: opt; do
    case $opt in
      z) comptest_zsh="$OPTARG";;
      v) comptest_keymap="v";;
    esac
  done
  (( OPTIND > 1 )) && shift $(( OPTIND - 1 ))
  export PS1="<PROMPT>"
  zpty -d zsh 2>/dev/null
  zpty zsh "$comptest_zsh -f +Z"
  zb_zpty_wait '*<PROMPT>*' 20 '<PROMPT>' || {
    print "first prompt hasn't appeared."
    return 1
  }
  zb_zpty_flush
  comptesteval \
"export LC_ALL=${ZSH_TEST_LANG:-C}" \
"emulate -R zsh" \
"export ZDOTDIR=$ZTST_testdir" \
"module_path=( $module_path )" \
"fpath=( $fpath )" \
"bindkey -$comptest_keymap" \
'LISTMAX=10000000
stty 38400 columns 80 rows 24 tabs -icanon -iexten
TERM=vt100
KEYTIMEOUT=1
setopt zle
autoload -U compinit
compinit -u
zstyle ":completion:*" completer _expand _complete _ignored
zstyle ":completion:*:default" list-colors "no=<NO>" "fi=<FI>" "di=<DI>" "ln=<LN>" "pi=<PI>" "so=<SO>" "bd=<BD>" "cd=<CD>" "ex=<EX>" "mi=<MI>" "tc=<TC>" "sp=<SP>" "lc=<LC>" "ec=<EC>\n" "rc=<RC>"
zstyle ":completion:*" group-name ""
zstyle ":completion:*:messages" format "<MESSAGE>%d</MESSAGE>
"
zstyle ":completion:*:descriptions" format "<DESCRIPTION>%d</DESCRIPTION>
"
zstyle ":completion:*:options" verbose yes
zstyle ":completion:*:values" verbose yes
setopt noalwayslastprompt listrowsfirst completeinword
zmodload zsh/complist
complete-word-with-report () {
  print -lr "<WIDGET><complete-word>"
  zle complete-word
  print -lr - "<LBUFFER>$LBUFFER</LBUFFER>" "<RBUFFER>$RBUFFER</RBUFFER>"
  zle clear-screen
  zle -R
}
list-choices-with-report () {
  print -lr "<WIDGET><list-choices>"
  zle list-choices
  zle clear-screen
  zle -R
}
comp-finish () {
  print "<WIDGET><finish>"
  zle kill-whole-line
  zle clear-screen
  zle -R
}
zle-finish () {
  local buffer="$BUFFER" cursor="$CURSOR" mark="$MARK"
  (( region_active)) || unset mark
  BUFFER=""
  zle -I
  zle clear-screen
  zle redisplay
  print -lr "<WIDGET><finish>" "BUFFER: $buffer" "CURSOR: $cursor"
  (( $+mark )) && print -lr "MARK: $mark"
  zle accept-line
}
zle -N complete-word-with-report
zle -N list-choices-with-report
zle -N comp-finish
zle -N zle-finish
bindkey "^I" complete-word-with-report
bindkey "^D" list-choices-with-report
bindkey "^Z" comp-finish
bindkey "^X" zle-finish
bindkey -a "^X" zle-finish
'
}
'''


# ───────────────────────── carried-state setup ─────────────────────────────

def _strip_harness_prep(prep: str) -> str:
    """Replace the upstream comptest source line with our embedded harness."""
    out: list[str] = []
    for line in prep.splitlines():
        if re.match(r"^\s*\.\s+\$ZTST_srcdir/comptest\s*$", line):
            out.append("  : # stage-7 embedded PTY/completion harness")
        else:
            out.append(line)
    return "\n".join(out)


def _setup_x02(blocks: list[base.Block], idx: int) -> str:
    carried: list[str] = []
    for b in blocks:
        if b.index >= idx:
            break
        for raw in b.code_lines:
            line = raw.strip()
            if line.startswith("zpty_run ") and "bindkey" in line:
                carried.append("  " + line)
            elif "setopt overstrike" in line and line.startswith("zpty_run"):
                carried.append("  zpty_run 'setopt overstrike'")
    return "\n".join(carried)


def _setup_x03(blocks: list[base.Block], idx: int) -> str:
    if idx == 5:
        return "  bindkey -N testmap emacs"
    return ""


def _setup_y01(blocks: list[base.Block], idx: int) -> str:
    # Transient blocks whose comptesteval mutations are fully reverted inside
    # the block itself (or which have no later observable state).
    skip = {9, 13, 20, 25, 30}
    carried: list[str] = []
    for b in blocks:
        if b.index >= idx:
            break
        if b.index in skip:
            continue
        for raw in b.code_lines:
            line = raw.strip()
            if line.startswith("comptesteval "):
                carried.append("  " + line)
    return "\n".join(carried)


def _setup_y02(blocks: list[base.Block], idx: int) -> str:
    carried: list[str] = []
    for b in blocks:
        if b.index >= idx:
            break
        for raw in b.code_lines:
            line = raw.strip()
            if not line:
                continue
            if re.match(r"^(test_code|comptest)\b", line):
                continue
            if line.startswith("#"):
                continue
            carried.append(raw)
    return "\n".join(carried)


def _setup_y03(blocks: list[base.Block], idx: int) -> str:
    carried: list[str] = []
    for b in blocks:
        if b.index >= idx:
            break
        for raw in b.code_lines:
            line = raw.strip()
            if line.startswith("comptesteval "):
                carried.append("  " + line)
    return "\n".join(carried)


SETUP_BUILDERS = {
    "X02zlevi": _setup_x02,
    "X03zlebindkey": _setup_x03,
    "Y01completion": _setup_y01,
    "Y02compmatch": _setup_y02,
    "Y03arguments": _setup_y03,
}


def setup_for(stem: str, blocks: list[base.Block], idx: int) -> str:
    fn = SETUP_BUILDERS.get(stem)
    if fn is None:
        return ""
    return fn(blocks, idx)


# ───────────────────────── script rendering ────────────────────────────────

def _write_text_raw(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8", "surrogateescape"))


def render_case(block: base.Block, prep_lines: list[str], all_blocks: list[base.Block],
                oracle: str, ztst_dir: Path) -> str:
    tags, mechanisms, _ = s6.analyze(block)
    code = "\n".join(block.code_lines)
    prep = _strip_harness_prep("\n".join(prep_lines)).strip("\n")
    setup = setup_for(block.file_stem, all_blocks, block.index)

    chunk_delim = "ZB_ZTST_CHUNK_7F3A"
    assert chunk_delim not in code, f"chunk delimiter collision {block.case_id}"

    header = [
        "#!/usr/bin/env zsh",
        "# AUTO-GENERATED by tools/ztst_matrix_stage7.py - do not edit by hand.",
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
        f"# pty: {'comptest/zle' if block.file_stem in COMPTEST_STEMS else 'job/zpty'}",
        "#",
        "# Standalone reproduction.  Runs the upstream chunk through eval so",
        "# zsh error locations stay '(eval):N', exactly like Test/ztst.zsh.",
        "# All filesystem work and the PTY child happen in a private mktemp dir.",
    ]

    parts: list[str] = ["\n".join(header), ""]
    parts.append("emulate -R zsh")
    parts.append("setopt extendedglob nonomatch")
    parts.append('zb_scratch=$(mktemp -d "${TMPDIR:-/tmp}/zb-ztst-XXXXXX") || exit 90')
    parts.append(
        "zb_cleanup() { zmodload zsh/zpty 2>/dev/null; zpty -d 2>/dev/null; "
        "command chmod -R u+rwx \"$zb_scratch\" 2>/dev/null; "
        "command rm -rf \"$zb_scratch\" 2>/dev/null; }"
    )
    parts.append("trap zb_cleanup EXIT")
    parts.append("ZB_ZSH=${ZB_ZSH:-%s}" % shlex.quote(oracle))
    parts.append("export ZB_ZSH")
    parts.append('zb_tree="$zb_scratch/zb-tree"')
    parts.append('mkdir -p "$zb_tree/Test" "$zb_tree/Src" || exit 91')
    parts.append('ln -s "$ZB_ZSH" "$zb_tree/Src/zsh" || exit 91')
    parts.append('ZTST_testdir="$zb_tree/Test"')
    parts.append("ZTST_srcdir=%s" % shlex.quote(str(ztst_dir)))
    parts.append("ZTST_verbose=0")
    parts.append('cd "$ZTST_testdir" || exit 91')
    parts.append("exec {ZTST_fd}>/dev/null")
    parts.append("unset -m 'LC_*'")
    parts.append("export LANG=C")
    parts.append("zmodload zsh/parameter 2>/dev/null")
    parts.append("")
    parts.append(_ZSH_TEST_LANG_FUNC.rstrip())
    parts.append("")
    if block.file_stem in COMPTEST_STEMS:
        parts.append(COMPTEST_HARNESS.strip("\n"))
        parts.append("")
    parts.append("# --- %prep (ztst suppresses prep output) ---")
    parts.append("{")
    if prep.strip():
        parts.append(prep)
    parts.append("} >/dev/null 2>&1")
    parts.append("")
    if setup.strip():
        parts.append("# --- carried-state setup (cross-block dependency; see matrix) ---")
        parts.append("{")
        parts.append(setup)
        parts.append("} >/dev/null 2>&1")
        parts.append("")
    parts.append("# --- upstream test chunk, verbatim indentation preserved ---")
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
    parts.append("} < /dev/null")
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
        "harness": "zpty" if block.file_stem not in COMPTEST_STEMS else "zpty+comptest",
        "source": {
            "file": f"{block.file_stem}.ztst",
            "block": block.index,
            "status_line": block.status_line,
            "code_start_line": block.code_start_line,
        },
        "ztst": s6.json_safe({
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

JOB_PID_RE = re.compile(r"(?m)^(\[\d+\][ \t]+(?:[+-][ \t]+)?)[0-9]+\b")
JOBSTATE_PID_RE = re.compile(r"(?<=:)[0-9]+(?==)")
SOLO_PID_RE = re.compile(r"(?m)^[0-9]+$")
JOB_PID_CTX_RE = re.compile(r"(?<=[ \t])[0-9]{4,}(?= (?:running|done|suspended|terminated|termination|hangup|interrupt|kill)\b)")


def normalize_stream(data: bytes, shell: str) -> str:
    text = s6.normalize_stream(data, shell)
    text = JOB_PID_RE.sub(r"\1<PID>", text)
    text = JOBSTATE_PID_RE.sub("<PID>", text)
    text = SOLO_PID_RE.sub("<PID>", text)
    text = JOB_PID_CTX_RE.sub("<PID>", text)
    text = text.replace("\r", "")
    return text


# ───────────────────────── fidelity (upstream expectation) ────────────────

def _zsh_pattern_to_regex7(pat: str) -> str:
    """Convert a ztst extendedglob expectation line to a regex.

    Stage-7 needs extendedglob repeat operators (``#`` zero-or-more and ``##``
    one-or-more) and POSIX bracket classes such as ``[[:space:]]`` used by the
    interactive job-control suites.
    """
    tokens: list[str] = []
    i = 0
    n = len(pat)

    def apply_repeat(kind: str) -> None:
        if not tokens:
            tokens.append(re.escape(kind))
            return
        atom = tokens.pop()
        tokens.append("(?:" + atom + ")" + ("+" if kind == "##" else "*"))

    while i < n:
        c = pat[i]
        if c == "\\":
            if i + 1 < n:
                tokens.append(re.escape(pat[i + 1]))
                i += 2
            else:
                tokens.append(re.escape("\\"))
                i += 1
            continue
        if c == "*":
            tokens.append(".*")
            i += 1
            continue
        if c == "?":
            tokens.append(".")
            i += 1
            continue
        if c == "#":
            if i + 1 < n and pat[i + 1] == "#":
                apply_repeat("##")
                i += 2
            else:
                apply_repeat("#")
                i += 1
            continue
        if c == "[":
            if pat.startswith("[[:", i):
                end = pat.find(":]]", i + 3)
                if end != -1:
                    name = pat[i + 3:end]
                    posix = {
                        "space": r"\s",
                        "digit": r"\d",
                        "alpha": r"[A-Za-z]",
                        "alnum": r"[A-Za-z0-9]",
                        "upper": r"[A-Z]",
                        "lower": r"[a-z]",
                        "blank": r"[ \t]",
                    }
                    tokens.append(posix.get(name, "."))
                    i = end + 3
                    continue
            j = i + 1
            if j < n and pat[j] in "!^":
                j += 1
            if j < n and pat[j] == "]":
                j += 1
            while j < n and pat[j] != "]":
                j += 1
            if j >= n:
                tokens.append(re.escape(c))
                i += 1
                continue
            cls = pat[i + 1:j]
            if cls.startswith("!"):
                cls = "^" + cls[1:]
            tokens.append("[" + cls.replace("\\", "\\\\") + "]")
            i = j + 1
            continue
        if c == "<" and i + 1 < n:
            j = i + 1
            if pat[j] == "-" and j + 1 < n and pat[j + 1] == ">":
                tokens.append("[0-9]+")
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
                    tokens.append("[0-9]+")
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
                tokens.append("(?:" + "|".join(
                    _zsh_pattern_to_regex7(a) for a in alts) + ")")
                i = j + 1
                continue
            tokens.append(re.escape(c))
            i += 1
            continue
        tokens.append(re.escape(c))
        i += 1
    return "".join(tokens)


def pattern_match_lines_s7(patterns: list[str], actual: bytes) -> tuple[bool, str]:
    text = actual.decode("utf-8", "replace")
    if text.endswith("\n"):
        actual_lines = text[:-1].split("\n")
    else:
        actual_lines = text.split("\n")
    if len(patterns) != len(actual_lines):
        return False, f"line count {len(actual_lines)} != expected {len(patterns)}"
    for i, (pat, got) in enumerate(zip(patterns, actual_lines), start=1):
        if re.fullmatch(_zsh_pattern_to_regex7(pat), got):
            continue
        return False, f"line {i} pattern {pat!r} did not match {got!r}"
    return True, ""


def assess_fidelity(block: base.Block, sidecar: dict[str, Any]) -> dict[str, Any]:
    res = s6.assess_fidelity(block, sidecar)
    if res["label"] == "mismatch" and (block.stdout_pattern or block.stderr_pattern):
        ora = sidecar["oracle"]
        actual_exit = int(ora["exit"])
        actual_out = base64.b64decode(ora["stdout_b64"])
        actual_err = base64.b64decode(ora["stderr_b64"])
        status_ok = (block.status == "-" or int(block.status) == actual_exit)
        out_ok = True
        err_ok = True
        if block.stdout_pattern and "d" not in block.flags:
            out_ok, _ = pattern_match_lines_s7(block.stdout, actual_out)
        if block.stderr_pattern and "D" not in block.flags:
            err_ok, _ = pattern_match_lines_s7(block.stderr, actual_err)
        if status_ok and out_ok and err_ok:
            res = dict(res)
            res["label"] = "pattern-match"
            res["setup_override"] = (block.file_stem, block.index) in s6.SETUP_OVERRIDES or (
                block.file_stem in SETUP_BUILDERS and bool(
                    setup_for(block.file_stem, [], block.index)))
    return res


# ───────────────────────── case collection ────────────────────────────────

def collect(ztst_dir: Path) -> tuple[list[tuple[base.Block, list[str], list[base.Block]]],
                                     list[tuple[base.Block, dict[str, str]]],
                                     list[str]]:
    extracted: list[tuple[base.Block, list[str], list[base.Block]]] = []
    excluded: list[tuple[base.Block, dict[str, str]]] = []
    warnings: list[str] = []
    for stem, fid, area, _short, _title in SLICE:
        path = ztst_dir / f"{stem}.ztst"
        if not path.is_file():
            warnings.append(f"missing {path}")
            continue
        prep, blocks = parse_ztst_raw(path, fid, area)
        for b in blocks:
            for w in b.parse_warnings:
                warnings.append(f"{stem}#{b.index}: {w}")
            ex = EXCLUSIONS.get((stem, b.index))
            if ex is not None:
                excluded.append((b, ex))
            else:
                extracted.append((b, prep, blocks))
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
                f"stdout {act_out[:160]!r}->{extra_out[:160]!r} "
                f"stderr {act_err[:160]!r}->{extra_err[:160]!r}")
            break
    if not deterministic:
        fields.append("nondeterministic")
    status = "pass" if not fields else "fail"
    detail = ""
    if "stdout" in fields:
        detail += f" stdout exp={exp_out[:300]!r} got={act_out[:300]!r}"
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
        "detail": detail.strip()[:1500],
    }


def run_validation(shell: str, timeout: float,
                   extracted: list[tuple[base.Block, list[str], list[base.Block]]],
                   cases_dir: Path, repeat: int = 2) -> dict[str, Any]:
    results = [
        validate_one(shell, b, timeout, cases_dir, repeat)
        for b, _prep, _blocks in extracted
    ]
    passed = sum(1 for r in results if r["status"] == "pass")
    failed = sum(1 for r in results if r["status"] == "fail")
    missing = sum(1 for r in results if r["status"].startswith("missing"))
    det_pass = sum(1 for r in results if r.get("deterministic"))
    det_fail = sum(1 for r in results if not r.get("deterministic"))
    per_file: dict[str, dict[str, int]] = {}
    for (b, _prep, _blocks), r in zip(extracted, results):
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
        "schema": "zshblood-ztst-validation-stage7/1",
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


# ───────────────────────── subcommands ─────────────────────────────────────

def _clean_generated(cases_dir: Path, valid: set[str]) -> None:
    prefixes = tuple(stem + "-" for stem, *_rest in SLICE)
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
    for block, prep, blocks in extracted:
        script = cases_dir / block.script_name
        _write_text_raw(script, render_case(block, prep, blocks, args.oracle, ztst_dir))
        os.chmod(script, 0o755)
    valid = {b.script_name for b, _p, _bs in extracted} | {
        b.sidecar_name for b, _p, _bs in extracted}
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
    for idx, (block, prep, blocks) in enumerate(extracted, start=1):
        script = cases_dir / block.script_name
        if not script.is_file():
            _write_text_raw(script, render_case(block, prep, blocks, oracle, ztst_dir))
            os.chmod(script, 0o755)
        run = run_case(oracle, script, args.timeout)
        write_sidecar(block, run, oracle, cases_dir)
        if not run["timed_out"]:
            ok += 1
        else:
            print(f"capture TIMEOUT {block.script_name}", file=sys.stderr)
        if idx % 25 == 0 or idx == len(extracted):
            print(f"capture: {idx}/{len(extracted)} ...", flush=True)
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
            print(f"  {r['status'].upper():7s} {r['case']} {r.get('detail','')[:200]}")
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
    for stem, fid, area, short, title in SLICE:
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
            tags, mechanisms, _ = s6.analyze(b)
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
                "pty_harness": ("comptest/zle" if stem in COMPTEST_STEMS
                                else "job/zpty"),
                "setup_override": bool(setup_for(stem, parsed, b.index).strip()),
                "excluded": ex is not None,
                "exclusion": ex,
                "oracle_sidecar": sc is not None,
                "validation_status": vr["status"] if vr else (
                    "excluded" if ex else "not-validated"),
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
        "schema": "zshblood-ztst-matrix-stage7/1",
        "generated_by": "tools/ztst_matrix_stage7.py",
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
        "blocks": matrix_blocks,
        "parse_warnings": warnings,
    }


def _md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def write_matrix_md(matrix: dict[str, Any], out: Path) -> None:
    L: list[str] = []
    add = L.append
    add("# ztst parity matrix - stage 7 (interactive / PTY / ZLE / completion)")
    add("")
    add("<!-- AUTO-GENERATED by tools/ztst_matrix_stage7.py. Do not edit by hand; run:")
    add("     python3 tools/ztst_matrix_stage7.py all -->")
    add("")
    add("Implementation-ready block matrix for the stage-7 interactive/PTY ztst")
    add("slice. Every extracted upstream block has one standalone reproduction under")
    add("[`tests/ztst_cases_stage7/`](../../tests/ztst_cases_stage7/) with a")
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
    add("`exact` = byte/status match; `q-match` = upstream `q`-flag template")
    add("matched against concrete sidecar bytes; `pattern-match` = zsh glob")
    add("pattern expectation; `f-xfail` = upstream `f`-flag expected-failure")
    add("block where the oracle differs from the deliberately-buggy expected")
    add("output; `f-unexpected-match` = `f`-flag block that unexpectedly")
    add("matches; `mismatch` = standalone chunk differs from the upstream")
    add("expectation (for example interactive output timing or upstream-only")
    add("build state).")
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
            ids += f", ... (+{len(fr['blocks'])-30})"
        add(f"| `{fr['tag']}` | {fr['count']} | {ids} |")
    add("")
    add("## 3. Exclusion candidates")
    add("")
    if matrix["exclusion_candidates"]:
        add("These upstream blocks are not committed as standalone cases. Exact")
        add("block IDs and reasons:")
        add("")
        add("| Block | File | Ztst | Description | Category | Reason |")
        add("| --- | --- | --- | --- | --- | --- |")
        for ex in matrix["exclusion_candidates"]:
            ztst = ex["ztst_status"] + (
                f" `{ex['ztst_flags']}`" if ex["ztst_flags"] else "")
            add(f"| `{ex['block_id']}` (upstream #{ex['index']}) | "
                f"{ex['file_stem']}.ztst | {ztst} | "
                f"{_md_escape(ex['description'])} | `{ex['category']}` | "
                f"{_md_escape(ex['reason'])} |")
    else:
        add("None. Every upstream block in the stage-7 slice runs unattended")
        add("and deterministically under `/usr/bin/zsh` 5.9.3 with the PTY harness.")
    add("")
    add("## 4. Cross-block carried-state setup")
    add("")
    add("Replayed with output suppressed after `%prep` and before the chunk:")
    add("")
    add("| Block | Setup kind |")
    add("| --- | --- |")
    for mb in matrix["blocks"]:
        if not mb["setup_override"]:
            continue
        if mb["file_stem"] == "X02zlevi":
            kind = "prior persistent `zpty_run` bindkey/setopt state replayed in the PTY"
        elif mb["file_stem"] == "X03zlebindkey":
            kind = "prior outer-shell keymap (`testmap`) recreated"
        elif mb["file_stem"] == "Y01completion":
            kind = "prior persistent `comptesteval` state replayed in the completion PTY"
        elif mb["file_stem"] == "Y02compmatch":
            kind = "prior outer-shell matcher/list variable assignments replayed"
        elif mb["file_stem"] == "Y03arguments":
            kind = "prior persistent `comptesteval` option/style state replayed"
        else:
            kind = "carried state"
        add(f"| `{mb['file']}#{mb['index']}` | {kind} |")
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
                f"[{b['index']:02d}](../../tests/ztst_cases_stage7/{b['script']}) "
                f"`{b['case_id']}`")
            tags = ", ".join(b["features"][:6])
            if len(b["features"]) > 6:
                tags += ", ..."
            oracle = "pass" if b["validation_status"] == "pass" else (
                "fail" if b["validation_status"] == "fail" else
                ("captured" if b["oracle_sidecar"] else "-"))
            det = "pass" if b.get("deterministic") else (
                "fail" if b.get("deterministic") is False else "-")
            fid = b["fidelity"]["label"] if b["fidelity"] else "no-sidecar"
            notes_bits = []
            if b["setup_override"]:
                notes_bits.append("carried-state setup")
            if b["pty_harness"]:
                notes_bits.append(f"pty={b['pty_harness']}")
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
    add("cd /var/tmp/zshblood-next-stage7")
    add("python3 tools/ztst_matrix_stage7.py all")
    add("")
    add("# Individual steps:")
    add("python3 tools/ztst_matrix_stage7.py extract")
    add("python3 tools/ztst_matrix_stage7.py capture --oracle /usr/bin/zsh")
    add("python3 tools/ztst_matrix_stage7.py validate --shell /usr/bin/zsh")
    add("python3 tools/ztst_matrix_stage7.py matrix")
    add("```")
    add("")
    add("## 7. Harness, normalization and limitations")
    add("")
    add("- Every script creates a private `mktemp -d` scratch tree with")
    add("  `zb-tree/Test` (the fake `ZTST_testdir`) and `zb-tree/Src/zsh`")
    add("  symlinked to `${ZB_ZSH:-/usr/bin/zsh}` so upstream")
    add("  `$ZTST_testdir/../Src/zsh` invocations run the shell under test.")
    add("- Job suites (`W02`, `W03`) and `X04zlehighlight` use their upstream")
    add("  `zsh/zpty` helpers from `%prep` directly. `X02`, `X03`, `Y01`, `Y02`")
    add("  and `Y03` embed a self-contained reimplementation of the upstream")
    add("  `comptest` driver (`comptestinit`, `compteval`, `comptest`, `zletest`,")
    add("  `zpty_run`) with bounded 20s zpty waits, `sleep 0.01` polling, and no")
    add("  external display or user zshrc. Installed system completion functions")
    add("  under `/usr/share/zsh/functions` are referenced by absolute path.")
    add("- `ZTST_srcdir` points at the read-only upstream `Test/` directory.")
    add("  Upstream `comptest` is never sourced or vendored; the `. $ZTST_srcdir/comptest`")
    add("  prep line is replaced by a no-op and the embedded compatible harness is used.")
    add("- `EXIT` trap tears down the PTY (`zpty -d`) and removes the scratch")
    add("  directory; each validation run additionally enforces a per-case")
    add("  timeout and kills the process group on timeout.")
    add("- Validation runs each extracted case `--repeat` times (default 2) in")
    add("  a clean environment with private HOME/TMPDIR/work directories and")
    add("  requires every repeat to match on exit status and normalized")
    add("  stdout/stderr, in addition to matching the oracle sidecar.")
    add("- Normalization collapses random sandbox/mktemp paths to `<SANDBOX>`, zsh")
    add("  mktemp suffixes to `<MKTEMP>`, `nosuchcommand<pid>` to")
    add("  `nosuchcommand<PID>`, job/process ids in job notifications, `jobs -l`/")
    add("  `jobs -p` output and `$jobstates` to `<PID>`, the resolved shell path")
    add("  to `<SHELL>`, and carriage returns (`\\r`) emitted by the terminal.")
    add("- The targeted tests set `stty 38400 columns 80 rows 24 tabs -icanon")
    add("  -iexten`, `TERM=vt100` (comptest) or `TERM=xterm-256color` (X04)")
    add("  inside the PTY; no host terminal or display is used.")
    add("- Fidelity against upstream expectation text is reported separately in")
    add("  section 1. Interactive suites use glob expectations (`*>`); the stage-7")
    add("  fidelity matcher handles extendedglob `#`/`##` repeats and POSIX bracket")
    add("  classes such as `[[:space:]]`. Fidelity totals: 292 `exact`, 14")
    add("  `pattern-match` (`W02`/`W03` job output with PID/glob patterns), 7")
    add("  `f-xfail` (`Y02` blocks carrying the upstream `f` expected-failure flag),")
    add("  and 1 `mismatch`: `Y01#9` (custom description formatting). On this host")
    add("  zsh 5.9.3 emits terminal SGR escapes plus NUL padding on the description")
    add("  line instead of the `~`/`F123` text in upstream's glob pattern; the")
    add("  captured bytes are still deterministic and oracle validation passes.")
    add("- Validation passes on exact oracle-captured bytes regardless of upstream")
    add("  pattern fidelity. Job-suite oracle sidecars contain real process ids and")
    add("  the completion sidecars contain terminal control sequences; the shared")
    add("  normalizer collapses only the random PIDs/paths/CR bytes described above.")
    add("")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), encoding="utf-8")


def write_readme(matrix: dict[str, Any], out: Path) -> None:
    t = matrix["totals"]
    lines = [
        "# Extracted ztst cases - stage 7 (interactive / PTY / ZLE / completion)",
        "",
        "One standalone reproduction script per extracted upstream `Test/*.ztst`",
        "block from the zsh 5.9.3 interactive/PTY suites, plus a",
        "`<case>.expected.json` sidecar captured from the system oracle",
        "`/usr/bin/zsh` 5.9.3.",
        "",
        "**These files are generated. Do not edit them by hand.** Regenerate from",
        "the read-only upstream checkout with:",
        "",
        "```sh",
        "python3 tools/ztst_matrix_stage7.py all",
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
    ]
    if t["excluded"]:
        lines += [
            f"{t['excluded']} excluded blocks are documented with exact IDs and",
            "reasons in `docs/ztst/matrix-stage7.md` (section 3):",
            "",
        ]
        by_cat: dict[str, list[str]] = {}
        for ex in matrix["exclusion_candidates"]:
            by_cat.setdefault(ex["category"], []).append(ex["block_id"])
        for cat in sorted(by_cat):
            lines.append(f"- `{cat}` ({len(by_cat[cat])}): " + ", ".join(by_cat[cat]))
        lines.append("")
    else:
        lines += [
            "No blocks were excluded: every upstream block in the stage-7 slice",
            "runs unattended and deterministically under `/usr/bin/zsh` 5.9.3.",
            "",
        ]
    lines += [
        "## How a script stays self-contained",
        "",
        "- Starts with `emulate -R zsh`, clears `LC_*` and exports `LANG=C`,",
        "  matching upstream `Test/ztst.zsh`.",
        "- Creates a private `mktemp -d` scratch tree with `zb-tree/Test` as",
        "  `ZTST_testdir` and `zb-tree/Src/zsh` symlinked to",
        "  `${ZB_ZSH:-/usr/bin/zsh}`; the `EXIT` trap tears down the PTY and",
        "  removes the scratch directory.",
        "- Replays the file's `%prep` section with output suppressed and embeds",
        "  a self-contained `zsh/zpty` / `comptest`-compatible harness (bounded",
        "  20s waits, `sleep 0.01` polling, clean temp files) for ZLE and",
        "  completion suites. Upstream `comptest` is never sourced or vendored.",
        "- Replays cross-block carried state from `tools/ztst_matrix_stage7.py`",
        "  (`SETUP_BUILDERS`): prior persistent PTY bindings/options for `X02`,",
        "  the `testmap` keymap for `X03#5`, prior persistent `comptesteval`",
        "  state for `Y01`/`Y03`, and prior matcher/list variables for `Y02`.",
        "- Embeds the upstream chunk verbatim (indentation/tabs and raw bytes",
        "  preserved) and evaluates it in the ztst-like function stack",
        "  (`zb_test` -> `zb_exec` -> anonymous function with `localloops`",
        "  unset).",
        "- Points `ZTST_fd` at `/dev/null` and `ZTST_srcdir` at the read-only",
        "  upstream `Test/` directory.",
        "",
        "## Validation",
        "",
        "```sh",
        "python3 tools/ztst_matrix_stage7.py validate --shell /usr/bin/zsh",
        "```",
        "",
        f"Oracle self-check: **{t['validation_pass']}/{t['extracted']} pass**",
        f"({t['validation_fail']} fail); repeat-run determinism: "
        f"**{t['determinism_pass']}/{t['extracted']} pass** "
        f"({t['determinism_fail']} fail, repeat={t['repeat']}). Validation",
        "normalizes only random sandbox/mktemp paths to `<SANDBOX>`, zsh",
        "mktemp file suffixes to `<MKTEMP>`, `nosuchcommand<pid>` to",
        "`nosuchcommand<PID>`, job/process ids to `<PID>`, and terminal CR bytes.",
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
    json_path = DOCS_DIR / "matrix-stage7.json"
    json_path.write_text(json.dumps(matrix, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")
    md_path = DOCS_DIR / "matrix-stage7.md"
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
    common.add_argument("--timeout", type=float, default=30.0,
                        help="per-case timeout seconds (default 30)")
    common.add_argument("--repeat", type=int, default=2,
                        help="repeat each validation case for determinism (default 2)")
    common.add_argument("--cases-dir", default=str(CASES_DIR),
                        help="output cases directory")
    ap.add_argument("--ztst-dir", default="", help="upstream Test/ directory")
    ap.add_argument("--oracle", default=DEFAULT_ORACLE,
                    help="oracle shell used to capture sidecars (default /usr/bin/zsh)")
    ap.add_argument("--timeout", type=float, default=30.0,
                    help="per-case timeout seconds (default 30)")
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
                        help="regenerate docs/ztst/matrix-stage7.{md,json} and README")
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
