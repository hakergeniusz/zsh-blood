# ztst candidate report - extracted standalone cases (A03/A04/A06/A07)

This report is generated from the 209 standalone scripts under
`tests/ztst_cases/` and their zsh 5.9.3 `.expected.json` sidecars.  It
is a pre-final-wiring snapshot for the integrated candidate binary, not
a run of upstream `ztst.zsh` (the candidate cannot run that harness
directly; these are the extracted standalone cases).

- Candidate: `/home/hakergeniusz/Projects/zsh-blood/out/zsh-blood` -> zsh-blood 0.1.0
- Per-case timeout: 2.0s
- Total: **209**; passed: **0**; failed: **209**
- Normalization: only sandbox temp paths (`<SANDBOX>`) and the
  candidate child-shell argv0 diagnostic prefix (`zsh-blood:` -> `zsh:`);
  stdout/stderr/exit are otherwise compared byte-for-byte.

## Summary by source file

| Source | Area | Total | Passed | Failed | Failure categories (primary) |
| --- | --- | ---: | ---: | ---: | --- |
| A03 | quoting | 11 | 0 | 11 | missing builtin/command=8, parse error=3 |
| A04 | redirection | 78 | 0 | 78 | missing builtin/command=76, parse error=2 |
| A06 | assignment | 103 | 0 | 103 | missing builtin/command=103 |
| A07 | control | 17 | 0 | 17 | missing builtin/command=17 |
| **Total** |  | **209** | **0** | **209** | missing builtin/command=204, parse error=5 |

## Failures by category

| Category | Count | A03 | A04 | A06 | A07 |
| --- | ---: | ---: | ---: | ---: | ---: |
| missing builtin/command | 204 | 8 | 76 | 103 | 17 |
| parse error | 5 | 3 | 2 | 0 | 0 |

### Field mismatch counts (a case may fail several fields)

| Field | Count |
| --- | ---: |
| stderr | 209 |
| stdout | 170 |
| exit | 32 |

## Top failures (first 20 of 209)

### parse error (5)

| Case | Source | Description | Detail |
| --- | --- | --- | --- |
| `A03quoting-03-style-quotes` | A03 | $'-style quotes | exit expected=0 actual=1; stdout expected='\'ut queant laxis\'\n"resonare fibris"\n' actual=''; stderr expected='' actual='zsh: unterminated single quote in $(...)\n' |
| `A03quoting-04-style-quotes-with-backslashed-backslashes` | A03 | $'-style quotes with backslashed backslashes | exit expected=0 actual=1; stdout expected="'a \\' is 'a backslash' is 'a \\'\n" actual=''; stderr expected='' actual='zsh: unterminated single quote in $(...)\n' |
| `A03quoting-11-extended-minimal-quoting-of-quotes-and-bac` | A03 | Extended minimal quoting of quotes and backslashes | exit expected=0 actual=1; stdout expected="$'one\\\\two\\n\\'buckle\\'\\tmy\\\\shoe\\n'\n" actual=''; stderr expected='' actual='zsh: unterminated single quote in $(...)\n' |
| `A04redirect-09-here-documents-don-t-perform-shell-expansi` | A04 | Here-documents don't perform shell expansion on the initial word | exit expected=0 actual=1; stdout expected="Here's a funny thing.  Here is a funny thing.\nI went home last night.  There's a funny thing.\nMan walks into a $foo.  Ouch, it's an iron $foo.\n" actual=''; stderr expected='' actual='zsh: unterminated single quote\n' |
| `A04redirect-18-redirection` | A04 | '>&' redirection | exit expected=0 actual=1; stdout expected='hello\ngoodbye\n' actual=''; stderr expected='' actual='zsh: unterminated single quote\n' |

### missing builtin/command (204)

| Case | Source | Description | Detail |
| --- | --- | --- | --- |
| `A03quoting-01-simple-use-of-quotes` | A03 | Simple use of quotes | stdout expected='single  quotes double  quotes backquotes\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A03quoting-02-quoting-inside-quotes` | A03 | Quoting inside quotes | stdout expected='$foo\\\\\\ text$foo\\"`bar`" text`\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A03quoting-05-style-quote-with-metafied-backslash` | A03 | $'-style quote with metafied backslash | stdout expected='16#42\n16#53\n16#5C\n16#4D\n16#42\n16#53\n16#DC\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A03quoting-06-no-rc-quotes-with-single-quotes` | A03 | No RC_QUOTES with single quotes | stdout expected='\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A03quoting-07-yes-rc-quotes-with-single-quotes` | A03 | Yes RC_QUOTES with single quotes | stdout expected="'\n" actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\nzsh: command not found: setopt\n' |
| `A03quoting-08-u-in-both-print-and-printf` | A03 | \u in both print and printf | stdout expected='<A>\n<B>\n<C>\n<D>\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A03quoting-09-embedded-null-characters-in-strings` | A03 | Embedded null characters in $'...' strings. | stdout expected=':\n16#61\n16#62\n16#0\n16#63\n16#64\n:\n16#61\n16#62\n16#64\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A03quoting-10-should-not-be-elided-in-common-with-other` | A03 | $'' should not be elided, in common with other empty quotes | stdout expected='3\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A04redirect-01-and-redirection` | A04 | '>' and '<' redirection | stdout expected='This is file redir\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A04redirect-02-redirection` | A04 | '<>' redirection | stdout expected='This is still file redir\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A04redirect-03-redirection` | A04 | '>\|' redirection | stdout expected='With a bar\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A04redirect-04-redirection` | A04 | '>!' redirection | stdout expected='With a bang\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A04redirect-05-redirection` | A04 | '>>' redirection | stdout expected='Line 1\nLine 2\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A04redirect-06-and-redirection` | A04 | '>>\|' and '>>!' redirection | stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A04redirect-07-here-documents` | A04 | Here-documents | stdout expected='  $foo\nbar\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A04redirect-08-here-documents-stripping-tabs` | A04 | Here-documents stripping tabs | stdout expected='barbar\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A04redirect-10-here-documents-do-perform-expansion-on-the` | A04 | Here-documents do perform $'...' expansion on the initial word | stdout expected='This message is unfathomable.\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A04redirect-11-redirection` | A04 | '<<<' redirection | stdout expected='This is a line with a bar in it\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A04redirect-12-here-strings-with-quoting` | A04 | here-strings with $'...' quoting | stdout expected='a\nb\nc\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| `A04redirect-13-re-evaluation-of-function-output-with-here` | A04 | Re-evaluation of function output with here document, unquoted | stdout expected='First line\nbarbar met celeste  \'but with extra\'  "stuff to test quoting"\nLast line\nFirst line\nbarbar met celeste  \'but with extra\'  "stuff to test quoting"\nLast line\nFirst line\nbarbar met celeste  \'but with extra\'  "stuff to test quoting"\nLast line\n' actual=''; stderr expected='' actual='zsh: command not found: emulate\nzsh: command not found: trap\n' |
| ... |  | (184 more in JSON) |  |

