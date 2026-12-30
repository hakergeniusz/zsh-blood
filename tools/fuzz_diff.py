#!/usr/bin/env python3
"""Deterministic differential fuzzer for zsh-blood against system zsh.

The generator builds *small, deterministic* zsh scripts from a constrained
grammar that covers the v0.1 surface:

* ``echo`` / ``print`` / ``printf`` and quoting (single, double, ANSI-C,
  backslash, adjacent concatenation),
* scalar/array variables and positional parameters,
* parameter expansion operators (``:- := :+ :? - = + ? # ## % %%``, length,
  substring, substitution, subscripts, ranges, ``@``/``*``),
* arithmetic expansion (precedence, assignment operators, ternary, comma),
* indexed arrays, ``$@``/``$*`` empty-field handling and IFS splitting,
* ``if`` / ``for`` / ``while`` / ``case``, functions, pipelines,
  redirections, command substitution and brace expansion,
* option normalisation, ``shift`` errors, readonly/export semantics.

Every generated script is hermetic: it runs in a fresh sandbox with the same
clean environment and path/home/tmp normalisation as ``tools/oracle.py``
(the sandbox helpers are imported from that module so the two harnesses can
never drift apart).  Scripts never use the network, ``rm -rf``, unbounded
loops, background jobs, ``$$``/``$RANDOM``/``$SECONDS`` or other sources of
run-to-run nondeterminism.

The same script is executed by the reference shell (``/usr/bin/zsh``) and the
candidate shell (``out/zsh-blood`` by default).  Exit status, stdout bytes,
stderr bytes, timeout state and the resulting file tree are compared exactly
(after the unavoidable sandbox-path normalisation).

Self-check (must report 0 mismatches)::

    python3 tools/fuzz_diff.py --candidate /usr/bin/zsh --count 220 \\
        --seed 1 --json /tmp/fuzz-zsh.json

Candidate run (expected to fail until the exec/syntax packages land)::

    python3 tools/fuzz_diff.py --candidate out/zsh-blood --count 200 \\
        --seed 1 --save-dir tests/fuzz/failures --json /tmp/fuzz-cand.json

Hand-written seed corpus under ``tests/fuzz/``::

    python3 tools/fuzz_diff.py --candidate /usr/bin/zsh --count 0 \\
        --seeds-dir tests/fuzz --json /tmp/fuzz-seeds.json

Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

# Reuse the exact sandbox/normalisation/snapshot logic of tools/oracle.py so
# the fuzzer and the corpus oracle share one definition of "same run".
TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import oracle  # noqa: E402  (import after sys.path insertion)

REPO_ROOT = TOOLS_DIR.parent
DEFAULT_SEEDS_DIR = REPO_ROOT / "tests" / "fuzz"
DEFAULT_CANDIDATE = REPO_ROOT / "out" / "zsh-blood"
DEFAULT_ORACLE = "/usr/bin/zsh" if Path("/usr/bin/zsh").is_file() else "zsh"

# Output embedded in the JSON report is capped so a runaway script cannot
# produce a gigabyte report; full bytes are still compared on every run.
REPORT_CAP = 12_000

# ──────────────────────────────────────────────────────────────────────────
# Sandbox execution (mirrors oracle.run_one, but stdin is an empty pipe so a
# generated `read` can never hang waiting on the harness's stdin).
# ──────────────────────────────────────────────────────────────────────────


def run_shell(shell: str, script_text: str, timeout: float) -> dict[str, Any]:
    """Run ``shell -f case.sh`` in a fresh sandbox; return normalised result."""
    with tempfile.TemporaryDirectory(prefix="zshblood-fuzz-") as td:
        root = Path(td)
        work = root / "work"
        home = root / "home"
        script_dir = root / "script"
        work.mkdir()
        home.mkdir()
        script_dir.mkdir()
        script_path = script_dir / "case.sh"
        script_path.write_text(script_text, encoding="utf-8")

        cmd = [shell, "-f", str(script_path)]
        timed_out = False
        try:
            proc = subprocess.run(
                cmd,
                cwd=work,
                env=oracle.clean_env(home),
                input=b"",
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

        out = oracle.normalise_bytes(out_raw, work, home, root)
        err = oracle.normalise_bytes(err_raw, work, home, root)
        files = oracle.snapshot(work, work, home, root)
        return {
            "exit": code,
            "stdout": out,
            "stderr": err,
            "files": files,
            "timed_out": timed_out,
        }


# ──────────────────────────────────────────────────────────────────────────
# Constrained grammar generator
# ──────────────────────────────────────────────────────────────────────────

# Plain words contain no shell metacharacters, so an unquoted expansion of a
# literal stays one word.
PLAIN_WORDS = [
    "alpha", "beta", "gamma", "delta", "epsilon", "foo", "bar", "baz",
    "hello", "world", "one", "two", "three", "four", "five", "red", "blue",
    "green", "item", "value", "key", "name", "data", "first", "second",
]

# Already-encoded single words (the Python string is the exact zsh source).
QUOTED_WORDS = [
    "'hello world'",
    "'a  b   c'",
    "'no-special-chars'",
    r"'dollar $HOME literal'",
    r"'back \ slash'",
    "'quote \" double'",
    r"'it'\''s'",
    "''",
    '""',
    '"double  spaces"',
    '"mix $str end"',
    r'"quote \"inside\""',
    r'"back \\ slash"',
    r'"dollar \$str literal"',
    r"$'line1\nline2\tend'",
    r"$'esc\x41\x42'",
    r"$'oct\101\102'",
    r"$'cr\r tab\t bell\a'",
]

# Tricky but valid literal values assigned during setup (raw zsh source after =).
SETUP_LINES = [
    "str=hello",
    "word=world",
    "blank=",
    "spaced='a b  c'",
    "colstr='aa:bb:cc'",
    "numstr=12345",
    "pstr='/usr/local/bin/zsh'",
    "arr=(alpha beta gamma delta epsilon)",
    "mix=(one '' 'two words' four)",
    "nums=(10 20 30 40)",
    "av=3",
    "bv=5",
    "cv=2",
]

# A tiny deterministic output helper: prints a tag then every argument
# wrapped in <...> so empty fields and field boundaries are visible.
SHOW_FN = (
    "show() { printf '%s' \"$1\"; shift; "
    "for __w in \"$@\"; do printf ' <%s>' \"$__w\"; done; printf '\\n'; }"
)


def _param(body: str) -> str:
    return "${" + body + "}"


def _arith(expr: str) -> str:
    return "$((" + expr + "))"


class Generator:
    """Build one small script from grammar check-kinds using a seeded RNG."""

    def __init__(self, rng: random.Random, index: int, seed: int) -> None:
        self.r = rng
        self.index = index
        self.seed = seed
        self.lines: list[str] = [
            "# Generated by tools/fuzz_diff.py "
            f"seed={seed} index={index:04d}. Deterministic; do not edit.",
            SHOW_FN,
            *SETUP_LINES,
        ]
        self.tagn = 0
        self.varn = 0
        self.kinds: list[str] = []

    # -- basic helpers -----------------------------------------------------

    def emit(self, line: str) -> None:
        self.lines.append(line)

    def tag(self) -> str:
        self.tagn += 1
        return "t%02d" % self.tagn

    def uniq(self, prefix: str) -> str:
        self.varn += 1
        return "%s%d" % (prefix, self.varn)

    def show(self, *words: str) -> None:
        t = self.tag()
        if words:
            self.emit("show " + t + " " + " ".join(words))
        else:
            self.emit("show " + t)

    def word_plain(self) -> str:
        return self.r.choice(PLAIN_WORDS)

    def word_any(self) -> str:
        """One shell word: literal, quoted, variable or expansion."""
        choice = self.r.randrange(10)
        if choice < 3:
            return self.word_plain()
        if choice < 5:
            return self.r.choice(QUOTED_WORDS)
        if choice < 7:
            return _param(self.r.choice(["str", "word", "spaced", "colstr",
                                          "numstr", "pstr", "blank"]))
        if choice < 8:
            return _arith(self.arith_expr())
        if choice < 9:
            return '"$(echo %s)"' % self.word_plain()
        return self.r.choice(["{a,b,c}", "{1..4}", "pre-{x,y}-post"])

    # -- arithmetic (fully parenthesised => no precedence/division hazards) -

    def arith_atom(self) -> str:
        if self.r.random() < 0.5:
            return str(self.r.randrange(0, 10))
        return self.r.choice(["av", "bv", "cv"])

    def arith_positive(self) -> str:
        return str(self.r.randrange(1, 6))

    def arith_expr(self, depth: int = 0) -> str:
        if depth >= 2 or self.r.random() < 0.45:
            return self.arith_atom()
        op = self.r.choice(["+", "-", "*", "/", "%", "<<", ">>",
                            "<", ">", "==", "!=", "&", "|", "^", "&&", "||"])
        left = self.arith_expr(depth + 1)
        if op in ("/", "%"):
            right = self.arith_positive()
        elif op in ("<<", ">>"):
            right = str(self.r.randrange(0, 4))
        else:
            right = self.arith_expr(depth + 1)
        if op in ("<", ">", "==", "!=", "&&", "||"):
            return "(" + left + " " + op + " " + right + ")"
        return "(" + left + " " + op + " " + right + ")"

    # -- check kinds -------------------------------------------------------

    def k_echo_words(self) -> None:
        words = [self.word_any() for _ in range(self.r.randrange(1, 4))]
        self.show(*words)

    def k_print(self) -> None:
        t = self.tag()
        kind = self.r.randrange(3)
        if kind == 0:
            self.emit("print -r -- %s '%s'" % (t, self.r.choice(PLAIN_WORDS)))
        elif kind == 1:
            # Default print interprets backslash escapes; -r does not.
            self.emit("print %s 'a\\tb\\nc'" % t)
        else:
            self.emit("printf '%s=[%%s]\\n' %s \"$str\"" % (t, t))

    def k_quoting(self) -> None:
        self.show(self.r.choice(QUOTED_WORDS))
        if self.r.random() < 0.5:
            self.show(r"'adjacent'" + '"concat"')

    def k_param_default(self) -> None:
        var = self.r.choice(["str", "blank", "no_such_a", "no_such_b"])
        op = self.r.choice([":-", "-"])
        dflt = self.r.choice(["def", "fallback", ""])
        self.show(_param(var + op + dflt))

    def k_param_assign(self) -> None:
        v = self.uniq("pa")
        op = self.r.choice([":=", "="])
        self.emit("unset %s" % v)
        self.show(_param(v + op + "setv"))
        self.show(_param(v))
        # Empty-but-set distinguishes ':' and non-colon forms.
        self.emit("%s=''" % v)
        self.show(_param(v + "=keep"))
        self.show(_param(v + ":=colon"))

    def k_param_alternate(self) -> None:
        var = self.r.choice(["str", "blank", "no_such_c"])
        op = self.r.choice([":+", "+"])
        alt = self.r.choice(["yes", "alt", ""])
        self.show(_param(var + op + alt))

    def k_param_error(self) -> None:
        v = self.uniq("pe")
        t = self.tag()
        # Fatal expansion errors only kill the subshell, parent continues.
        self.emit("( show %s " % t + _param(v + ":?boom-msg") + " )")
        self.show("rc=$?")
        t2 = self.tag()
        self.emit("( show %s " % t2 + _param(v + "?plain-msg") + " )")
        self.show("rc=$?")

    def k_length(self) -> None:
        body = self.r.choice([
            "#str", "#spaced", "#colstr", "#arr", "#mix", "#nums",
            "#arr[@]", "#arr[*]", "#mix[@]", "#@", "#",
        ])
        self.show(_param(body))

    def k_substring(self) -> None:
        off = self.r.choice(["0", "1", "2", "3", "10", "-1", "-2", "-3"])
        if self.r.random() < 0.5:
            self.show(_param("str:" + off))
        else:
            ln = self.r.choice(["1", "2", "3", "100"])
            self.show(_param("str:" + off + ":" + ln))

    def k_strip(self) -> None:
        var = self.r.choice(["pstr", "colstr", "str"])
        op = self.r.choice(["#", "##", "%", "%%"])
        pat = self.r.choice(["*", "a*", "*/", "/*", "*:*", "l*", "*o", "z*"])
        self.show(_param(var + op + pat))

    def k_substitute(self) -> None:
        var = self.r.choice(["str", "colstr", "pstr"])
        mode = self.r.choice(["/", "//", "/#", "/%"])
        # Keep the pattern free of the '/' delimiter so the composed
        # ${var<sep>pat/repl} word is unambiguous.
        old = self.r.choice(["l", "o", "a", ":", "z", "r"])
        new = self.r.choice(["L", "0", "X", "_"])
        self.show(_param(var + mode + old + "/" + new))

    def k_array_index(self) -> None:
        idx = self.r.choice(["1", "2", "3", "5", "-1", "-2", "0", "9"])
        self.show(_param("arr[" + idx + "]"))

    def k_array_range(self) -> None:
        rng = self.r.choice(["1,3", "2,4", "1,-1", "2,3"])
        # Quoted range joins with IFS first char into one word.
        self.show('"' + _param("arr[" + rng + "]") + '"')
        # Unquoted range yields separate words.
        self.show(_param("arr[" + rng + "]"))

    def k_array_at(self) -> None:
        style = self.r.choice([
            '"${arr[@]}"', '"${arr[*]}"', "${arr[@]}", "${arr[*]}",
            '"${mix[@]}"', "${mix[@]}", '"${mix[*]}"',
        ])
        self.show(style)

    def k_array_slice(self) -> None:
        off = self.r.choice(["0", "1", "2", "-2"])
        ln = self.r.choice(["1", "2", "3"])
        self.show('"' + _param("arr[@]:" + off + ":" + ln) + '"')
        self.show(_param("arr[@]:" + off + ":" + ln))

    def k_array_len_sub(self) -> None:
        self.show(_param("#arr[2]"))
        self.show(_param("#arr[1,3]"))

    def k_array_append(self) -> None:
        v = self.uniq("aa")
        self.emit("%s=(x y)" % v)
        self.emit("%s+=(z w)" % v)
        self.show('"' + _param(v + "[@]") + '"')
        self.show(_param("#" + v))

    def k_positional(self) -> None:
        t = self.tag()
        args = self.r.choice([
            "alpha beta gamma",
            "one '' 'two words' four",
            "p1 p2",
        ])
        self.emit("( set -- %s" % args)
        self.emit("  show %s \"$#\" \"$1\" \"$2\" \"$@\" \"$*\" )" % t)
        t2 = self.tag()
        self.emit("( set -- a b c d; shift %s; show %s \"$#\" \"$@\" )"
                  % (self.r.choice(["1", "2", "1+1"]), t2))

    def k_ifs(self) -> None:
        sep = self.r.choice([":", ",", "|", ""])
        t = self.tag()
        self.emit("( IFS='%s'; set -- aa bb cc; show %s \"$*\" \"$1\" )"
                  % (sep, t))
        t2 = self.tag()
        self.emit("( IFS=':'; v='::a:b::'; setopt shwordsplit; "
                  "show %s $v )" % t2)

    def k_wordsplit(self) -> None:
        t = self.tag()
        self.emit("( setopt shwordsplit; v='a b  c'; show %s $v )" % t)
        t2 = self.tag()
        self.emit("( v='x:y:z'; IFS=:; show %s ${=v} )" % t2)

    def k_arith(self) -> None:
        self.show(_arith(self.arith_expr()))
        v = self.uniq("m")
        self.emit("%s=4" % v)
        op = self.r.choice(["+=", "-=", "*=", "/=", "%="])
        self.emit("(( %s %s 2 ))" % (v, op))
        self.show(_param(v))
        # Post-increment returns the old value; the variable updates after.
        p = self.uniq("p")
        self.emit("%s=0" % p)
        self.show(_arith(p + "++"))
        self.show(_param(p))

    def k_if(self) -> None:
        t = self.tag()
        lhs = self.r.choice(["$str", "$blank", "hello", "abc"])
        rhs = self.r.choice(["hello", "world", "abc", ""])
        op = self.r.choice(["=", "!="])
        self.emit('if [ "%s" %s "%s" ]; then' % (lhs, op, rhs))
        self.emit("  show %s then-%s" % (t, self.r.randrange(1000)))
        self.emit("else")
        self.emit("  show %s else-%s" % (t, self.r.randrange(1000)))
        self.emit("fi")

    def k_for(self) -> None:
        t = self.tag()
        kind = self.r.randrange(3)
        if kind == 0:
            self.emit("for __i in alpha beta gamma; do")
            self.emit("  show %s \"$__i\" \"$str\"; done" % t)
        elif kind == 1:
            self.emit("for __i in {1..3}; do show %s n$__i; done" % t)
        else:
            self.emit("for (( __i=0; __i<3; __i++ )); do")
            self.emit("  show %s c$__i; done" % t)

    def k_while(self) -> None:
        t = self.tag()
        v = self.uniq("w")
        self.emit("%s=0" % v)
        self.emit("while (( %s < 3 )); do" % v)
        self.emit("  show %s \"$%s\"" % (t, v))
        self.emit("  (( %s++ )); done" % v)

    def k_case(self) -> None:
        t = self.tag()
        word = self.r.choice(["hello", "help", "world", "other"])
        self.emit("case %s in" % word)
        self.emit("  hel*) show %s glob-h ;;" % t)
        self.emit("  help|world) show %s multi ;;" % t)
        self.emit("  *) show %s fallback ;;" % t)
        self.emit("esac")

    def k_function(self) -> None:
        fn = self.uniq("fn")
        t = self.tag()
        self.emit("%s() { show %s \"$#\" \"$1\" \"$2\" \"$@\"; }" % (fn, t))
        self.emit("%s alpha 'b c' '' delta" % fn)
        t2 = self.tag()
        rc = self.r.choice(["0", "1", "3"])
        rf = self.uniq("rf")
        self.emit("%s() { return %s; }; %s; show %s rc=$?"
                  % (rf, rc, rf, t2))

    def k_pipeline(self) -> None:
        t = self.tag()
        self.emit("printf 'alpha\\nbeta\\n' | tr 'a-z' 'A-Z' | "
                  "while IFS= read -r __line; do show %s \"$__line\"; done" % t)
        t2 = self.tag()
        self.show('"$(echo hello | tr a-z A-Z)"')

    def k_redirect(self) -> None:
        n = self.tagn + 1
        fname = "rf_%02d.txt" % n
        self.emit("echo line-one > %s" % fname)
        self.emit("echo line-two >> %s" % fname)
        t = self.tag()
        self.emit("while IFS= read -r __l; do show %s \"$__l\"; done < %s"
                  % (t, fname))
        outf = "ro_%02d.out" % n
        errf = "re_%02d.err" % n
        self.emit("( echo out-%02d; echo err-%02d >&2 ) > %s 2> %s"
                  % (n, n, outf, errf))
        t2 = self.tag()
        self.show('"$(cat %s)"' % outf, '"$(cat %s)"' % errf)

    def k_cmdsub(self) -> None:
        t = self.tag()
        v = self.uniq("cs")
        self.emit('%s="$(echo sub-value)"' % v)
        self.show('"$%s"' % v)
        self.show('"$(echo nested-$(echo deep))"')
        self.show('"`echo backtick`"')
        t2 = self.tag()
        self.emit("( false ); show %s status=$?" % t2)

    def k_brace(self) -> None:
        self.show("{a,b,c}")
        self.show("pre-{x,y}-post")
        self.show("{1..5}")
        if self.r.random() < 0.5:
            self.show("{1..9..2}")

    def k_option(self) -> None:
        t = self.tag()
        opt = self.r.choice(["SH_WORD_SPLIT", "shwordsplit", "ShWordSplit",
                             "NO_NOMATCH", "no_nomatch", "GLOB"])
        self.emit("( setopt %s ) 2>opt_%s.err; show %s rc=$?"
                  % (opt, self.uniq("o"), t))
        t2 = self.tag()
        self.emit("( setopt definitely_bogus_option ) 2>bogus.err; "
                  "show %s rc=$?" % t2)
        t3 = self.tag()
        # zsh rejects hyphens in option names; record the measured behaviour.
        self.emit("( setopt sh-word-split ) 2>hyphen.err; show %s rc=$?" % t3)

    def k_readonly(self) -> None:
        v = self.uniq("ro")
        t = self.tag()
        self.emit("( readonly %s=1; %s=2 ) 2>ro_%s.err; show %s rc=$?"
                  % (v, v, self.uniq("e"), t))
        t2 = self.tag()
        self.emit("( readonly %s; unset %s ) 2>rou.err; show %s rc=$?"
                  % (v, v, t2))

    def k_export(self) -> None:
        v = self.uniq("EV").upper()
        t = self.tag()
        self.emit("export %s=exported-value" % v)
        self.show('"$%s"' % v)
        # printenv is an external coreutils binary on the locked PATH.
        self.show('"$(printenv %s)"' % v)

    def k_glob(self) -> None:
        d = self.uniq("gd")
        self.emit("mkdir -p %s" % d)
        self.emit(": > %s/a.txt" % d)
        self.emit(": > %s/b.txt" % d)
        t = self.tag()
        self.show("%s/*.txt" % d)
        t2 = self.tag()
        # No-match glob is an error in the default NOMATCH shell.
        self.emit("( echo %s/*.zzz ) 2>nomatch.err; show %s rc=$?" % (d, t2))

    def k_special(self) -> None:
        t = self.tag()
        # Never print $$ raw (PID differs per run); classify it instead.
        self.emit('case $$ in <->) show %s pid-numeric;; *) show %s pid-other;; esac'
                  % (t, t))
        t2 = self.tag()
        self.show('"$?"', '"$#"', '"$!"')

    # Ordered registry: the deck cycles through all of these so a run of
    # sufficient count exercises every grammar area.
    KINDS: list[tuple[str, Callable[["Generator"], None]]] = [
        ("echo_words", k_echo_words),
        ("print", k_print),
        ("quoting", k_quoting),
        ("param_default", k_param_default),
        ("param_assign", k_param_assign),
        ("param_alternate", k_param_alternate),
        ("param_error", k_param_error),
        ("length", k_length),
        ("substring", k_substring),
        ("strip", k_strip),
        ("substitute", k_substitute),
        ("array_index", k_array_index),
        ("array_range", k_array_range),
        ("array_at", k_array_at),
        ("array_slice", k_array_slice),
        ("array_len_sub", k_array_len_sub),
        ("array_append", k_array_append),
        ("positional", k_positional),
        ("ifs", k_ifs),
        ("wordsplit", k_wordsplit),
        ("arith", k_arith),
        ("if", k_if),
        ("for", k_for),
        ("while", k_while),
        ("case", k_case),
        ("function", k_function),
        ("pipeline", k_pipeline),
        ("redirect", k_redirect),
        ("cmdsub", k_cmdsub),
        ("brace", k_brace),
        ("option", k_option),
        ("readonly", k_readonly),
        ("export", k_export),
        ("glob", k_glob),
        ("special", k_special),
    ]

    def build(self, deck: "KindDeck", checks: int) -> tuple[str, list[str]]:
        for _ in range(checks):
            name, fn = deck.next()
            self.kinds.append(name)
            fn(self)
        return "\n".join(self.lines) + "\n", self.kinds


class KindDeck:
    """Shuffled cyclic deck of grammar kinds (coverage before repeats)."""

    def __init__(self, rng: random.Random) -> None:
        self.r = rng
        self.deck: list[tuple[str, Callable[["Generator"], None]]] = []
        self.cursor = 0

    def next(self) -> tuple[str, Callable[["Generator"], None]]:
        if self.cursor >= len(self.deck):
            self.deck = list(Generator.KINDS)
            self.r.shuffle(self.deck)
            self.cursor = 0
        item = self.deck[self.cursor]
        self.cursor += 1
        return item


def generate_case(master: random.Random, seed: int, index: int) -> tuple[str, list[str]]:
    # A per-case RNG keeps each script stable even if the master deck order
    # changes; the deck itself is shared to guarantee cross-case coverage.
    case_rng = random.Random(master.randrange(1 << 30))
    gen = Generator(case_rng, index, seed)
    checks = case_rng.randrange(9, 14)
    deck = _SHARED_DECK  # set by generate_batch
    return gen.build(deck, checks)


_SHARED_DECK: KindDeck | None = None


def generate_batch(seed: int, count: int) -> list[dict[str, Any]]:
    global _SHARED_DECK
    master = random.Random(seed)
    _SHARED_DECK = KindDeck(master)
    cases: list[dict[str, Any]] = []
    for i in range(count):
        text, kinds = generate_case(master, seed, i)
        cases.append({
            "id": "gen-%04d" % i,
            "origin": "generated",
            "index": i,
            "script": text,
            "kinds": kinds,
        })
    return cases


# ──────────────────────────────────────────────────────────────────────────
# Seed corpus
# ──────────────────────────────────────────────────────────────────────────


def load_seed_cases(seeds_dir: Path) -> list[dict[str, Any]]:
    if not seeds_dir.is_dir():
        raise FileNotFoundError("seeds directory not found: %s" % seeds_dir)
    cases: list[dict[str, Any]] = []
    for path in sorted(seeds_dir.glob("*.sh")):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        cases.append({
            "id": "seed/" + path.name,
            "origin": "seed",
            "index": len(cases),
            "script": text,
            "path": str(path),
            "kinds": [],
        })
    return cases


# ──────────────────────────────────────────────────────────────────────────
# Comparison / reporting
# ──────────────────────────────────────────────────────────────────────────


def cap(data: bytes) -> str:
    text = data.decode("utf-8", "replace")
    if len(text) > REPORT_CAP:
        return text[:REPORT_CAP] + "\n... <truncated %d chars>" % (
            len(text) - REPORT_CAP)
    return text


def script_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def compare_case(case: dict[str, Any], oracle_shell: str,
                 candidate: str, timeout: float) -> dict[str, Any]:
    ref = run_shell(oracle_shell, case["script"], timeout)
    cand = run_shell(candidate, case["script"], timeout)
    fields = oracle.diff_fields(ref, cand)
    result: dict[str, Any] = {
        "id": case["id"],
        "origin": case["origin"],
        "index": case.get("index"),
        "script_sha256": script_hash(case["script"]),
        "kinds": case.get("kinds", []),
        "mismatch": bool(fields),
        "diff_fields": fields,
        "reference": {
            "exit": ref["exit"],
            "timed_out": ref["timed_out"],
            "stdout": cap(ref["stdout"]),
            "stderr": cap(ref["stderr"]),
        },
        "candidate": {
            "exit": cand["exit"],
            "timed_out": cand["timed_out"],
            "stdout": cap(cand["stdout"]),
            "stderr": cap(cand["stderr"]),
        },
        "stdout_first_diff": oracle.first_diff_line(ref["stdout"], cand["stdout"]),
        "stderr_first_diff": oracle.first_diff_line(ref["stderr"], cand["stderr"]),
    }
    if "files" in fields:
        result["file_diff"] = oracle.file_diff(ref["files"], cand["files"])
    return result


def save_failure(case: dict[str, Any], result: dict[str, Any],
                 save_dir: Path, candidate: str, oracle_shell: str) -> tuple[Path, Path]:
    save_dir.mkdir(parents=True, exist_ok=True)
    safe_id = case["id"].replace("/", "_")
    script_path = save_dir / ("%s.sh" % safe_id)
    report_path = save_dir / ("%s.diff.txt" % safe_id)
    script_path.write_text(case["script"], encoding="utf-8")
    lines = [
        "case: %s" % case["id"],
        "candidate: %s" % candidate,
        "oracle: %s" % oracle_shell,
        "diff fields: %s" % ",".join(result["diff_fields"]),
        "reference exit: %s" % result["reference"]["exit"],
        "candidate exit: %s" % result["candidate"]["exit"],
        "",
        "── reference stdout ──",
        result["reference"]["stdout"],
        "── candidate stdout ──",
        result["candidate"]["stdout"],
        "── reference stderr ──",
        result["reference"]["stderr"],
        "── candidate stderr ──",
        result["candidate"]["stderr"],
        "",
        "reproduce:",
        "  %s -f %s" % (oracle_shell, script_path),
        "  %s -f %s" % (candidate, script_path),
    ]
    if result.get("stdout_first_diff"):
        lines += ["", "stdout first diff: %r" % result["stdout_first_diff"]]
    if result.get("stderr_first_diff"):
        lines += ["", "stderr first diff: %r" % result["stderr_first_diff"]]
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return script_path, report_path


# ──────────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────────


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Deterministic differential fuzzer for zsh-blood.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--candidate", default=str(DEFAULT_CANDIDATE),
                    help="candidate shell (default: out/zsh-blood)")
    ap.add_argument("--oracle", default=DEFAULT_ORACLE,
                    help="reference shell (default: /usr/bin/zsh)")
    ap.add_argument("--seed", type=int, default=1,
                    help="master RNG seed (default 1)")
    ap.add_argument("--count", type=int, default=200,
                    help="number of generated cases (default 200; 0 disables)")
    ap.add_argument("--seeds-dir", default="",
                    help="also run every top-level *.sh in this directory "
                         "(e.g. tests/fuzz)")
    ap.add_argument("--timeout", type=float, default=5.0,
                    help="per-shell-run timeout seconds (default 5)")
    ap.add_argument("--json", default="", help="write JSON report to this path")
    ap.add_argument("--save-dir", default="",
                    help="save failing scripts + diffs here (default: a "
                         "fresh temp directory)")
    ap.add_argument("--verbose", action="store_true",
                    help="print every case, not just failures")
    ap.add_argument("--no-files", action="store_true",
                    help="do not compare the resulting file tree "
                         "(still compares exit/stdout/stderr)")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    candidate = str(Path(args.candidate).expanduser())
    oracle_shell = shutil.which(args.oracle) or args.oracle
    candidate_resolved = shutil.which(candidate) or (
        candidate if Path(candidate).is_file() else "")

    if not Path(oracle_shell).is_file():
        print("fuzz: oracle shell not found: %s" % oracle_shell, file=sys.stderr)
        return 2
    if not candidate_resolved or not Path(candidate_resolved).is_file():
        print("fuzz: candidate shell not found: %s" % args.candidate,
              file=sys.stderr)
        print("fuzz: build out/zsh-blood or pass --candidate /usr/bin/zsh "
              "for the harness self-check.", file=sys.stderr)
        return 2
    candidate = str(Path(candidate_resolved).resolve())
    oracle_shell = str(Path(oracle_shell).resolve())

    cases: list[dict[str, Any]] = []
    if args.count > 0:
        cases.extend(generate_batch(args.seed, args.count))
    if args.seeds_dir:
        seeds_dir = Path(args.seeds_dir)
        if not seeds_dir.is_absolute():
            seeds_dir = (Path.cwd() / seeds_dir).resolve()
        try:
            seed_cases = load_seed_cases(seeds_dir)
        except FileNotFoundError as exc:
            print("fuzz: %s" % exc, file=sys.stderr)
            return 2
        # Seeds run first so their ids sort naturally in the report.
        cases = seed_cases + cases

    if not cases:
        print("fuzz: no cases (--count 0 and no --seeds-dir)", file=sys.stderr)
        return 2

    save_dir: Path | None = Path(args.save_dir) if args.save_dir else None
    results: list[dict[str, Any]] = []
    mismatch = 0
    timeouts = 0
    kinds_seen: set[str] = set()
    generated = [c for c in cases if c["origin"] == "generated"]
    seeds = [c for c in cases if c["origin"] == "seed"]

    print("fuzz: oracle=%s candidate=%s seed=%d generated=%d seeds=%d"
          % (oracle_shell, candidate, args.seed, len(generated), len(seeds)))

    for pos, case in enumerate(cases):
        result = compare_case(case, oracle_shell, candidate, args.timeout)
        if args.no_files and "files" in result["diff_fields"]:
            result["diff_fields"] = [f for f in result["diff_fields"]
                                     if f != "files"]
            # Recompute mismatch after dropping the files field.
            result["mismatch"] = bool(result["diff_fields"])
        if case.get("kinds"):
            kinds_seen.update(case["kinds"])
        if result["candidate"]["timed_out"] or result["reference"]["timed_out"]:
            timeouts += 1

        if result["mismatch"]:
            mismatch += 1
            if save_dir is None:
                save_dir = Path(tempfile.mkdtemp(prefix="zshblood-fuzz-fail-"))
            sp, rp = save_failure(case, result, save_dir, candidate, oracle_shell)
            result["saved_script"] = str(sp)
            result["saved_report"] = str(rp)
            print("FAIL [%s] %s -> %s"
                  % (",".join(result["diff_fields"]), case["id"], sp))
            fd = result.get("stdout_first_diff")
            if fd:
                print("   stdout line %s ref=%r cand=%r"
                      % (fd["line"], fd["reference"][:160],
                         fd["candidate"][:160]))
            sd = result.get("stderr_first_diff")
            if sd:
                print("   stderr line %s ref=%r cand=%r"
                      % (sd["line"], sd["reference"][:160],
                         sd["candidate"][:160]))
        elif args.verbose:
            print("PASS %s" % case["id"])

        results.append(result)
        if (pos + 1) % 25 == 0:
            print("  ... %d/%d processed, %d mismatches"
                  % (pos + 1, len(cases), mismatch), file=sys.stderr)

    total = len(cases)
    print("fuzz: total=%d mismatch=%d pass=%d timeouts=%d"
          % (total, mismatch, total - mismatch, timeouts))
    if generated:
        print("fuzz: grammar kinds exercised=%d/%d"
              % (len(kinds_seen), len(Generator.KINDS)))
    if mismatch and save_dir is not None:
        print("fuzz: failing scripts + diffs saved under %s" % save_dir)

    report = {
        "schema": "zshblood-fuzz-report/1",
        "seed": args.seed,
        "oracle": oracle_shell,
        "candidate": candidate,
        "counts": {
            "total": total,
            "generated": len(generated),
            "seeds": len(seeds),
            "mismatch": mismatch,
            "pass": total - mismatch,
            "timeouts": timeouts,
        },
        "grammar_kinds_total": len(Generator.KINDS),
        "grammar_kinds_seen": sorted(kinds_seen),
        "normalisations": oracle.NORMALISATIONS,
        "save_dir": str(save_dir) if save_dir else "",
        "results": results,
    }
    if args.json:
        json_path = Path(args.json)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False)
                             + "\n", encoding="utf-8")
        print("fuzz: JSON report -> %s" % json_path)

    return 1 if mismatch else 0


if __name__ == "__main__":
    raise SystemExit(main())
