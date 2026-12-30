# Review: merged `expand` and `core/env` parity risks

- Date: 2026-12-30
- Worktree: `/var/tmp/zshblood-fuzz-review`, branch `feat/fuzz-review`
- Oracle: `/usr/bin/zsh` -> `zsh 5.9.3 (x86_64-pc-linux-gnu)`
- Reviewer: differential fuzz/review agent (read-only on Blood sources)
- Method: read `expand/src/expand.blood`, `expand/src/arith.blood`,
  `core/src/env.blood` and the shared AST, then probed system zsh 5.9.3 with
  minimal commands. Every zsh output below was measured, not recalled.

## State caveat (important)

This branch contains the expand/env/app/test commits, but the end-to-end
candidate is **not executable yet**:

- `syntax/src/parser.blood` is a stub: `parse` returns an empty `Script`.
- `exec/src/exec.blood` is a stub: `run_script` ignores its input and returns `2`.
- There is no `out/zsh-blood` binary in this worktree.

Therefore the Blood-side statements below are **code-path analysis against the
merged source**, not measured Blood output. The zsh side is measured. Each
finding names the exact function/file and ships a ready differential seed under
`tests/fuzz/` so the integrator can turn it into a pass/fail as soon as the
parser/exec land. No Blood source was modified by this review.

## Summary

| Pri | Finding | Main location | Seed |
| --- | --- | --- | --- |
| P0-1 | Comma subscript ranges `${a[2,3]}` return one element | `expand.blood:352`, `:536-554` | 23, 29 |
| P0-2 | Bare braced array `${a}` returns only the first element | `expand.blood:53-60`, `:483-494` | 54 |
| P0-3 | Unquoted `$@`/`${a[@]}` keep empty fields (zsh drops them) | `expand.blood:610-625`, `:688-713` | 24, 31 |
| P0-4 | Scalar subscripts index characters; code treats scalar as 1-elem array | `expand.blood:63-73`, `:352-366` | 27 |
| P0-5 | `:l`/`:u` modifiers are misrouted into substring and no-op | `expand.blood:425-427`, `:368-395` | 55 |
| P0-6 | Nested expansions inside operator words are not expanded | `expand.blood:397-471` | 18 |
| P0-7 | `${v:=...}` uses unchecked setter: loses export, bypasses readonly | `expand.blood:407`, `:457` vs `env.blood:200-207` | 10, 56 |
| P1-1 | Array slice `${a[@]:1:2}` runs substring on the joined string | `expand.blood:542-553`, `:368-395` | 28 |
| P1-2 | `${#a[sub]}` ignores the subscript | `expand.blood:499-509` | 29 |
| P1-3 | IFS splitting collapses every delimiter; non-whitespace empties lost | `expand.blood:582-608` | 33, 34 |
| P1-4 | expand's `get_scalar` lacks `$` and `!`; duplicates `Env.get_param` | `expand.blood:30-61` vs `env.blood:411-449` | 21 |
| P1-5 | Arithmetic `++`/`--` not implemented | `arith.blood:179-234`, `:458-476` | 37 |
| P1-6 | No function-local scope in `Env` (needed by `local`) | `env.blood:41-56` | 47 |
| P1-7 | `$*` join / quote context unavailable on the `.Var` path | `expand.blood:687-709`, `ast.blood:60` | 25, 31 |
| P1-8 | Assignment value join hardcodes space instead of IFS first char | `expand.blood:781-785` | 54 |
| P1-9 | Associative-array subscripts do not resolve in expand | `expand.blood:63-73`, `:536-554` | 57 |
| P2-1 | `~name`, `~+`, `~-` not resolved | `expand.blood:103-113` | - |
| P2-2 | ANSI-C `\e`, `\u`, `\U` missing | `expand.blood:127-186` | 05 |
| P2-3 | `OCTAL_ZEROES` read by arith but not a known option; `NOUNSET` absent | `arith.blood:105-107`, `env.blood:491-501` | 39 |
| P2-4 | Hyphen option spelling accepted (deliberate superset, zsh rejects) | `env.blood:509-511` | 42 |
| P2-5 | `shift` count is arithmetic; `Env.shift` takes `u64` | `env.blood:348-359` | 30 |
| P2-6 | No `$pipestatus` storage/projection | `env.blood:41-56`, `:411-449` | 49 |
| P2-7 | Arithmetic overflow/shift-width traps; negative exponent returns 0 | `arith.blood:236-321` | 41 |
| P2-8 | `${#s}` is byte length (correct only under `LC_ALL=C`) | `expand.blood:75-84` | 13 |
| P2-9 | Invalid subscript arithmetic silently becomes index 0/empty | `expand.blood:356` | - |
| P2-10 | Two default-IFS definitions can drift | `expand.blood:583-586` vs `env.blood:63` | 32 |
| P2-11 | `${v:?}` default wording differs ("null or not set" vs "not set") | `expand.blood:417-424` | 12 |
| P2-12 | Pattern word in `${v#$pat}` is not expanded (zsh has its own quoting rule) | `expand.blood:428-443` | 15 |

---

## P0 findings

### P0-1 Comma subscript ranges return one element instead of a range

Oracle (measured):

```text
$ zsh -f -c 'a=(one two three); echo "range=[${a[2,3]}]"; echo unq: ${a[2,3]}'
range=[two three]
unq: two three
```

A quoted range joins the selected elements with the first IFS character into
one word; unquoted it yields separate words. `${a[1,-1]}` is the whole array.

Blood path: `expand_param` finds `[`/`]` and calls
`select_subscript(env, vals, "2,3")` (`expand/src/expand.blood:536-554`).
`select_subscript` evaluates the subscript as one arithmetic expression
(`expand.blood:352-366`). The arithmetic parser implements the comma operator
and returns the **last** value (`expand/src/arith.blood:482-487`), so `"2,3"`
evaluates to `3` and the code returns a single element (`three`). There is no
range branch anywhere in the subscript code.

Impact: this is not hypothetical; the existing locked corpus already uses
ranges in `tests/corpus/basic/array_simple.sh` (`${arr[2,3]}`),
`arr_slice.sh` (`${arr[3,5]}`) and `subscript.sh` (`${arr[2,3]}`).

Repro seeds: `tests/fuzz/23_array_range.sh`, `29_array_length_subscript.sh`.

Direction: detect a top-level comma in the subscript (respecting nested
brackets/arithmetic), evaluate both ends, slice the element vector, and let the
existing `separate`/`quoted` machinery join or split it.

### P0-2 Bare braced array `${arr}` returns only the first element

Oracle (measured):

```text
$ zsh -f -c 'arr=(a b c); printf "unq:<%s>\n" ${arr}; printf "q:<%s>\n" "${arr}"'
unq:<a>
unq:<b>
unq:<c>
q:<a b c>
```

Unquoted `${arr}` behaves like `@` (all elements as separate words); quoted
`"${arr}"` behaves like `*` (all elements joined by the first IFS character).

Blood path: for a `${...}` word, `expand_param` reaches `named_expansion`
(`expand.blood:533-534`, `:483-494`), and for a non-`@`/`*` name calls
`get_scalar`. The `Array` arm of `get_scalar` returns `values[0]`
(`expand.blood:56-58`). So `${arr}` yields only `a`.

The `.Var` path (`$arr` without braces) does it differently and correctly for
the unquoted case: it detects the array and pushes every value
(`expand.blood:691-697`). Result: `$arr` and `${arr}` can diverge in the same
shell. Note `core.Env.param_scalar` already implements the correct IFS join
(`core/src/env.blood:475-484`); expand simply does not use `Env.get_param`,
`param_words` or `param_scalar`.

Repro seed: `tests/fuzz/54_array_bare.sh`.

### P0-3 Unquoted `$@` / `${arr[@]}` preserve empty fields; zsh removes them unquoted

Oracle (measured with a field counter):

```text
set -- '' ''
quoted   "$@" -> argc=2  <> <>
unquoted  $@  -> argc=0
set -- a '' b
quoted   "$@" -> argc=3  <a> <> <b>
unquoted  $@  -> argc=2  <a> <b>
```

Quoted `"$@"` / `"${arr[@]}"` must preserve empty elements; **unquoted**
expansion drops null fields (this is empty-field removal, independent of
`SH_WORD_SPLIT`).

Blood path: `append_separate` (`expand.blood:610-625`) pushes every value,
including empty strings, and the final `if active { fields.push(cur) }` keeps
the trailing empty. The `.Param` separate branch (`expand.blood:712-713`) and
the `.Var` `@`/`*` branch (`expand.blood:688-689`) both call it without
consulting `quoted`. The `ParamResult.quoted` flag exists but is ignored on the
`separate` path. The `.Var` AST node has no quote field at all
(`core/src/ast.blood:60`), so the `$@` spelling cannot currently distinguish
`"$@"` from `$@`.

Repro seeds: `tests/fuzz/24_array_at_star_empty.sh`,
`31_positional_at_unquoted.sh`.

Direction: when `separate && !quoted`, omit empty values (and do not let an
empty middle/trailing `cur` create a field); keep current behaviour when
`quoted`. Give `.Var` quote context or route special vars through `.Param`.

### P0-4 Scalar subscripts index characters; code treats a scalar as a 1-element array

Oracle (measured):

```text
$ zsh -f -c 's=hello; echo "[${s[2]}] [${s[-1]}] [${s[2,4]}]"'
[e] [o] [ell]
```

A subscript on a scalar addresses **characters** (1-based, negative from the
end); a range returns the substring.

Blood path: `get_array_values` maps a scalar to the one-element vector
`[value]` (`expand.blood:70`). `select_subscript` then applies 1-based indexing
to that vector (`expand.blood:358-365`): index `2` is out of range and returns
`""`, and `2,4` folds to `4` (P0-1) and is also out of range. So `${s[2]}` is
empty instead of `e`.

Repro seed: `tests/fuzz/27_array_scalar_subscript.sh`.

### P0-5 `${s:l}` / `${s:u}` modifiers are swallowed by the substring branch and no-op

Oracle (measured):

```text
$ zsh -f -c 's=Hello; echo "${s:l} ${s:u}"'
hello HELLO
```

zsh also supports path modifiers `${p:h}` (dirname), `:t` (basename), `:r`
(root without extension), `:e` (extension). Measured on `/a/b/Camel.TXT`:
`/a/b`, `Camel.TXT`, `/a/b/Camel`, `TXT`.

Blood path: after the named operators, any remaining `:` prefix is treated as
substring syntax (`expand.blood:425-427` -> `apply_substring`). For `:l`,
`apply_substring` parses offset text `"l"` as arithmetic; an unset variable
`l` evaluates to `0` (`arith.blood:67-70`), there is no second colon, and it
returns the whole string. No modifier table exists.

Impact: `tests/corpus/basic/param_case.sh` uses `${s:l}` and `${s:u}` and
would silently keep `Hello`.

Repro seed: `tests/fuzz/55_param_modifiers.sh`.

### P0-6 Nested expansions inside operator words are returned literally

Oracle (measured):

```text
$ zsh -f -c 'unset p q; echo "${p:-${q:-deep}}"; q=qv; echo "${p:-${q:-deep}}"'
deep
qv
```

The word after `:-`, `:=`, `:+`, `?`, and the pattern after `#`/`%` undergoes
the normal expansions (including nested `${...}` and `$var`).

Blood path: `apply_param_op` slices the raw body and returns `def`/`alt`/`msg`
directly (`expand.blood:399-469`); `expand_param` does not recursively expand
the returned string. So `${p:-${q:-deep}}` yields the literal text
`${q:-deep}` (or its raw interior), and `${x:-$y}` yields `$y`.

Repro seed: `tests/fuzz/18_param_nested.sh`.

Note for patterns: zsh expands the pattern word but does **not** re-treat
metacharacters produced by expanding a variable as live glob magic in all
cases. Measured: `pat='a*'; v=abcdef; echo "${v#$pat}"` prints `abcdef`
(literal `a*` from the variable), while `echo "${v#a*}"` prints `bcdef`.
Implement nested expansion for default/alternate/assign words first; treat
pattern expansion with explicit ground-truth tests (P2-12).

### P0-7 `${v:=...}` bypasses checked assignment: loses export, bypasses readonly

Oracle (measured):

```text
$ zsh -f -c 'export EV=""; echo "${EV:=x}"; export -p EV'
x
export EV=x
$ zsh -f -c 'readonly RO=""; ( echo "${RO:=x}" ) 2>&1; echo rc=$?'
read-only variable: RO
rc=1
```

An assignment performed by `${name:=word}` / `${name=word}` must preserve the
existing export attribute and must fail on a readonly name.

Blood path: `apply_param_op` calls the unchecked `env.set_scalar(name, def)`
for both colon-equals and plain equals (`expand.blood:407` and `:457`).
`Env.set_scalar` always inserts a **non-exported, non-readonly** scalar
(`core/src/env.blood:106-108`), so it (a) drops `exported=true` and (b) writes
through readonly. The correct checked API already exists:
`Env.assign_scalar` preserves export and rejects readonly
(`core/src/env.blood:200-207`); the expand operator should call that and
propagate `EnvError.ReadonlyVariable` as the zsh diagnostic/status.

Repro seeds: `tests/fuzz/10_param_assign_persistence.sh`,
`56_assign_attributes.sh`.

---

## P1 findings

### P1-1 Array slicing `${a[@]:off:len}` is applied to a joined scalar

Oracle (measured):

```text
$ zsh -f -c 'a=(zero one two three four); printf "<%s>" "${a[@]:1:2}"; echo; printf "<%s>" "${a[@]: -2}"; echo'
<one><two>
<three><four>
```

Blood path: for body `a[@]:1:2`, the subscript branch computes
`selected = select_subscript(env, vals, "@")`, and `@` joins the whole array
with IFS first char (`expand.blood:353-355`); then `:1:2` substring runs on
that single joined string (`expand.blood:550-553`). Field boundaries and the
array offset/length semantics are lost. The slice must operate on the element
vector before joining.

Seed: `tests/fuzz/28_array_slice.sh`.

### P1-2 `${#a[sub]}` ignores the subscript

Oracle (measured):

```text
$ zsh -f -c 'a=(zero one two three); echo "${#a[2]} ${#a[2,3]} ${#a[@]}"'
3 2 4
```

One index gives the **character length of that element**; a range gives the
**number of selected elements**; `@`/`*` give the array count.

Blood path: the leading-`#` branch finds the first `[`, takes the base name and
returns `get_value_len(base)` (`expand.blood:504-508`), which for an array is
always the total element count (`expand.blood:81`).

Seed: `tests/fuzz/29_array_length_subscript.sh`.

### P1-3 IFS splitting treats whitespace and non-whitespace delimiters identically

Oracle (measured):

```text
$ zsh -f -c 'IFS=:; v="::a:b::"; setopt shwordsplit; printf "<%s>" $v; echo'
<><><a><b><><>
```

With a non-whitespace IFS character, every delimiter is a hard separator:
leading, trailing and adjacent delimiters produce empty fields. IFS whitespace
(space/tab/newline) instead collapses runs and ignores leading/trailing
whitespace (measured in seeds 33/34). Mixed IFS applies both rules.

Blood path: `split_ifs_basic` (`expand.blood:582-608`) has one rule for every
IFS byte: skip delimiter unless inside a word, which collapses runs and drops
all leading/trailing empties. It needs the POSIX/zsh distinction between IFS
whitespace and IFS non-whitespace. The `${=name}` force-split flag is also not
parsed (parameter flags are unsupported), so only the `SH_WORD_SPLIT` option
path reaches this code today.

Seeds: `tests/fuzz/33_ifs_nonwhitespace.sh`, `34_ifs_whitespace.sh`.

### P1-4 expand's `get_scalar` omits `$` and `!` and duplicates `Env.get_param`

`expand.get_scalar` handles `? 0 # @ *` and decimal positionals
(`expand.blood:30-52`) but has no arm for `$` (shell PID) or `!` (last
background PID), so `$$`/`$!` fall through to a variable lookup and expand
empty. `core.Env.get_param` already handles both (`env.blood:426-433`), plus
`pipestatus` is still missing there too (P2-6).

Root-cause observation: expand re-implements parameter resolution instead of
projecting through `Env.get_param` / `param_words` / `param_scalar`. That
duplication is the common cause of P0-2, P1-4, P1-8 and the array/assoc
divergence. Consider making expand a consumer of the core projection API.

Measured zsh: `$$` is a numeric PID (seed 21 classifies it with `<->` rather
than printing it, to stay deterministic); `$!` with no background job is `0`.

Seed: `tests/fuzz/21_param_special_status.sh`.

### P1-5 Arithmetic `++` / `--` are not implemented

Oracle (measured):

```text
$ zsh -f -c 'z=0; echo "$((z++)) $z $((++z))"; for ((i=0;i<2;i++)); do echo i=$i; done'
0 1 2
i=0
i=1
```

Blood path: `parse_primary`/`parse_unary` (`arith.blood:179-234`) handle
unary `+ - ! ~` but not prefix/postfix `++`/`--`; `parse_assignment`
(`arith.blood:458-476`) only recognises `=` and the compound operators in
`assignment_op_len` (`arith.blood:424-435`). A C-style `for ((i++))` or
`while ((n++))` will hit "unexpected token". The fuzzer deliberately generates
these forms, so candidate runs will localise the gap.

Seed: `tests/fuzz/37_arith_assign_ops.sh`, `48_control_flow.sh`.

### P1-6 No function-local scope in `Env`

Measured zsh: inside `f() { local l=local; g=global; }`, `l` is unset after
return while `g` persists (seed 47).

Blood state: `Env` is a single flat `vars: Map<str, Variable>`
(`env.blood:41-56`) with no scope stack or save/restore API. The `local`
builtin therefore cannot be implemented correctly by core state alone; exec
would have to snapshot/restore around function calls, which is error-prone for
nested functions and `local x=$(...)` assignments. Recommend explicit scope
frames in core before the function corpus is expected to pass.

Seed: `tests/fuzz/47_function_scope.sh`; existing
`tests/corpus/basic/func_local.sh`, `unset_local.sh`.

### P1-7 Quoted `$*` joining and quote context on the `.Var` path

The `.Param` path implements `"$*"` correctly: quoted `*` joins positional
params with the first IFS character into one word (`expand.blood:487-491`).
But the `.Var` branch treats `@` and `*` identically and always separates
(`expand.blood:688-689`), and `WordPart.Var` carries no quote field
(`ast.blood:60`). If the lexer routes `$*`/`"$*"` to `.Var`, quoted joining
and empty-field rules (P0-3) cannot be honoured. Ensure the parser emits
special parameters as `.Param { quote }`, or add quote context to `.Var`.

Seeds: `tests/fuzz/25_array_star_ifs.sh`, `31_positional_at_unquoted.sh`.

### P1-8 Assignment value joining hardcodes space

`expand_assign_value_mut` joins expanded fields with `" "`
(`expand.blood:781-785`). zsh joins scalar array/`$*` assignment values with
the first character of IFS (measured: `IFS=:; a=(a b c); j=${a}` ->
`j=a:b:c`). Default IFS makes this look correct; custom IFS diverges. Use
`Env.ifs_first` / `Env.joined_positional` semantics.

Seed: `tests/fuzz/54_array_bare.sh` (colon-quoted line).

### P1-9 Associative-array subscripts do not resolve in expand

`get_array_values` returns `[]` for `Variable.Assoc` (`expand.blood:71`), and
the subscript branch (`expand.blood:536-554`) only calls that vector path;
there is no key lookup against the assoc `Map`. `core.Env.get_param` does
project assoc entries (`env.blood:446`), so this is another expand/core
duplication gap.

Measured zsh: `typeset -A m; m=(one 1); echo ${m[one]}` -> `1`.

Seed: `tests/fuzz/57_assoc_array.sh`; existing
`tests/corpus/basic/array_assoc.sh`.

---

## P2 findings

### P2-1 Tilde user expansion is a stub

`expand_tilde` (`expand.blood:103-113`) resolves only the empty name via
`HOME`; for `~root` it returns the literal `~root`. Measured zsh:
`echo ~root` -> `/root`; `~+` -> `$PWD`, `~-` -> `$OLDPWD`. Passwd lookup and
`+/-` are missing. Bare `~` (the locked corpus `tilde_home.sh`) works.

### P2-2 Missing ANSI-C escapes `\e`, `\u`, `\U`

`decode_ansi_c` (`expand.blood:127-186`) handles `\n \t \r \a \b \f \v \\ \'
\" \? \xHH` and up to three octal digits. Unknown escapes fall through to
"drop backslash, keep char". Measured zsh: `$'\e'` is byte `0x1b`;
`$'\u0041\u0042'` -> `AB`; `$'\U00000043'` -> `C`. `\e` is common in prompt/
colour strings. Seed `05_quote_ansi_c_gaps.sh` locks the zsh output.

### P2-3 Option registry omits `OCTAL_ZEROES` (which arith reads) and `NOUNSET`

`arith.blood:105-107` honours `OCTAL_ZEROES`/`octalzeroes`, but
`known_option_names` (`env.blood:491-501`) does not list it, so
`Env.set_option("octalzeroes")` returns `UnknownOption` even though zsh accepts
it. Measured: `echo $((010))` -> `10`; after `setopt octalzeroes` -> `8`.
Add the option to the registry/default table.

Separately, `set -u` / `NOUNSET` is not registered or enforced: measured
`set -u; echo "$nosuch"` -> `nosuch: parameter not set`, rc 1. expand currently
turns unset into empty and drops the field. This is phase-4 per `PLAN.md`, but
the error path is entirely absent.

### P2-4 Hyphen option spelling is an intentional superset (record the divergence)

Measured zsh rejects hyphens:

```text
$ zsh -f -c 'setopt sh-word-split' 2>&1; echo rc=$?
no such option: sh-word-split
rc=1
```

`normalize_option_key` strips `-` (`env.blood:509-511`) and
`core/src/env_tests.blood:314-321` explicitly asserts
`canonical_option("sh-word-split") == Some("SH_WORD_SPLIT")`. The code comment
documents this as a deliberate convenience superset. That is fine, but it is a
**known differential**: seed `42_option_normalization.sh` includes the hyphen
case and will mismatch the candidate by design. Record it in
`tests/corpus/exclusions.json` / `docs/parity.md` rather than "fixing" the
test or the option parser.

### P2-5 `shift` count is arithmetic; `Env.shift` takes `u64`

Measured zsh: `set -- a b c; shift 1+1` removes two; `shift abc` evaluates the
bare name `abc` as arithmetic (unset -> 0) and succeeds as a no-op;
`shift 5` with two params -> rc 1 `shift count must be <= $#`.

`Env.shift(count: u64)` (`env.blood:348-359`) correctly rejects
`count > available` and leaves state untouched, but the builtin must
arithmetic-evaluate its argument (and default to 1). `EnvError.message`
(`env.blood:653`) returns only the tail; exec must add the
`script:shift:LINE:` prefix zsh uses. Seed `30_positional_shift.sh`.

### P2-6 No `$pipestatus` array

Measured: `false | true; echo ${pipestatus[*]}` -> `1 0` (and
`true | false | true` -> `0 1 0`). `Env` has no field for it
(`env.blood:41-56`) and `get_param` has no arm (`env.blood:411-449`). `$?`
(last stage) is represented by `status`; the per-stage array is not. Seed
`49_pipeline_status.sh` records current zsh output.

### P2-7 Arithmetic overflow / shift-width traps and negative exponents

The evaluator uses plain `+ - * << >>` on `i64` (`arith.blood:254-321`). In a
Blood debug build, overflow or a shift of `>= 64` can trap where zsh wraps or
masks; consider `wrapping_*`/masked shifts for C parity (the project already
mandates wrapping ops for overflow parity elsewhere). Also, negative exponent
is hard-coded to `0` (`arith.blood:241`), while zsh 5.9 promotes to floating
point: measured `echo $((2**-1))` -> `0.5`. `PLAN.md` scopes integer semantics
for v0.1, so document this as an intentional gap rather than silently returning
`0`. Negative division/modulo already match zsh truncation (`-7/3=-2`,
`-7%3=-1`). Seed `41_arith_negative.sh`.

### P2-8 `${#s}` is byte length; correct under the locked `LC_ALL=C`

`get_value_len` returns `str.len()` bytes (`expand.blood:80`). zsh counts
characters in a UTF-8 locale (`é` -> 1) but bytes under `LC_ALL=C` (`é` -> 2,
measured). The oracle/fuzzer force `LC_ALL=C`, so harness parity holds today;
this must be revisited in the multibyte stage. Seed `13_param_length.sh`.

### P2-9 Invalid subscript arithmetic is swallowed to index 0

`select_subscript` catches arithmetic parse errors and substitutes `0`
(`expand.blood:356`), which then returns `""`. zsh reports a bad math
expression / invalid subscript and non-zero status. This hides malformed
expressions instead of surfacing them.

### P2-10 Two default IFS definitions

`split_ifs_basic` falls back to `" \t\n"` (`expand.blood:583-586`), while
`core::DEFAULT_IFS` is `" \t\n\0"` (`env.blood:63`). `Env.new` always inserts
IFS (`env.blood:78-81`), so the expand fallback is rarely reached, but the
duplicated constants can drift. Prefer `Env.ifs_value()` (`env.blood:381-386`).

### P2-11 `${v:?}` default message wording

With no message, zsh 5.9.3 prints `name: parameter not set` for both `:?` and
plain `?` (measured). Blood special-cases the colon form to
`"parameter null or not set"` (`expand.blood:421`). The `name: msg` tail for a
supplied message matches. More importantly, expansion errors must be fatal to
the non-interactive shell/subshell (measured rc 1 and the rest of that subshell
skipped); the exec layer must not swallow the `ParseError`. Seed
`12_param_error_fatal.sh`.

### P2-12 Pattern word in prefix/suffix operators is not expanded

`apply_trim` receives the raw pattern substring (`expand.blood:428-443`) and
`glob_match` only understands `*`, `?` and literals (`expand.blood:229-254`):
no `[...]` classes, no extglob, and no expansion of `$pat`. zsh pattern
semantics (including quoting and variable-produced metacharacters) need
ground-truth tests before this is extended. Seeds `15`, `16`.

---

## Verified-correct behaviour (do not regress)

Measured against zsh and consistent with the Blood source:

- **Default IFS bytes**: `${#IFS}` is `4` and `printf %s "$IFS" | od -An -tx1`
  is `20 09 0a 00` (space/tab/newline/NUL), matching `DEFAULT_IFS`
  (`env.blood:63`).
- **Exported arrays are not in `environ`**: `export arr=(x y); printenv arr`
  fails, matching `Env.export_env` skipping non-scalars (`env.blood:285-301`).
- **Option defaults**: `GLOB`/`NOMATCH` on; `SH_WORD_SPLIT`, `RC_QUOTES`,
  `EXTENDED_GLOB`, `NULL_GLOB`, `IGNORE_BRACES` off (`env.blood:537-545`).
- **`NO_` negation and the `NOMATCH` prefix ambiguity**: exact `NOMATCH` stays
  positive while `NO_NOMATCH` negates (`env.blood:551-567`), measured rc 0 for
  both `setopt no_nomatch` and `setopt NO_NOMATCH`.
- **Scalar substring offsets/lengths**, including negative offset, negative
  length and clamping (`apply_substring`, `expand.blood:368-395`): seed 14
  matches zsh.
- **`#`/`##`/`%`/`%%` shortest-vs-longest selection** for simple glob patterns
  (`apply_trim`, `expand.blood:256-316`): seeds 15/16 match.
- **Implemented arithmetic**: precedence, left/right associativity of `**`,
  comma-last, ternary, `0x` and `base#` literals, and negative division/modulo
  (seeds 36-39, 41).
- **Quoted `"$*"` IFS join and quoted `"$@"` empty preservation** on the
  `.Param` path (`named_expansion`, `expand.blood:483-494`).
- **Empty IFS joins `"$*"` with no separator** (`Env.ifs_first` /
  `joined_positional`, seed 35).
- **Bare `~`** expands from `HOME` (`expand_tilde` empty-name arm).

## Integration contract risks (for the exec/app agent)

These are not expand/env bugs but will decide whether the library behaviour
reaches the process correctly:

1. **Use the `_mut` entry points for side effects.** `expand_word`
   (`expand.blood:750-753`) and `eval_arith` (`arith.blood:508-511`) clone the
   env, so `${name:=...}` and `$((x=...))` do not persist through them. Exec
   must call `expand_word_mut` / `expand_words_mut` / `eval_arith_mut` /
   `eval_arith_env`.
2. **Command substitution is intentionally not expanded in expand**
   (`expand.blood:733-735` returns an error for `WordPart.CmdSub`). Exec must
   run `$(...)`/backticks, strip trailing newlines, and substitute the result
   as `Lit`/`Param` before calling the expander. The assignment status of
   `x=$(false)` must become `$?=1` (seed 50).
3. **Expansion `ParseError`s need zsh-compatible handling.** `main.blood`
   catches parse errors only around `syntax.parse` (`app/src/main.blood:250-253`);
   `exec.run_script` is called outside a catch (`app/src/main.blood:259`).
   Fatal expansion errors (`:?`, arithmetic div-zero, readonly assignment) must
   render `script:line: message`, set the right status (1 for expansion/
   readonly/shift/option errors; arithmetic `((0))` status is 1 by design), and
   exit only the current shell/subshell.
4. **`(( expr ))` command status**: zsh returns 0 when the expression is
   non-zero and 1 when it evaluates to 0 (measured seed 36/48); this mapping
   belongs in exec.

---

## Harness and seed corpus delivered

- `tools/fuzz_diff.py` (Python stdlib only): deterministic grammar fuzzer.
  - Flags: `--candidate`, `--oracle`, `--seed`, `--count`, `--timeout`,
    `--json`, `--seeds-dir`, `--save-dir`, `--verbose`, `--no-files`.
  - Reuses `tools/oracle.py` `clean_env`, `normalise_bytes`, `snapshot`,
    `diff_fields`, `first_diff_line`, so sandbox semantics cannot drift; stdin
    is an empty pipe so generated `read` loops cannot hang.
  - 35 grammar kinds across quoting, all listed parameter operators, arrays,
    `@`/`*`, IFS, arithmetic, if/for/while/case, functions, pipelines,
    redirects, command substitution, braces, options, shift/readonly/export and
    glob. A shuffled cyclic deck guarantees every kind appears before repeats.
  - Failing scripts plus `.diff.txt` sidecars are saved under `--save-dir`
    (default: a fresh temp directory); JSON report includes capped outputs and
    first-diff lines.
- `tests/fuzz/01..57_*.sh`: **57 hand-written, deterministic differential
  seeds** (no hardcoded expected output; comparison is against real zsh).
  They set their own positional params/state, isolate fatal errors in
  subshells, avoid raw `$$`/`$RANDOM`/`$SECONDS`/network/`rm -rf`, and use
  bounded loops.

### Measured self-check (system zsh as both shells)

Commands run from `/var/tmp/zshblood-fuzz-review`:

```sh
# Generated grammar cases (required >=200; ran 250):
python3 tools/fuzz_diff.py --candidate /usr/bin/zsh --count 250 --seed 1 \
  --json /tmp/ai-agent/zshblood-fuzz-review/self250.json
# -> fuzz: total=250 mismatch=0 pass=250 timeouts=0
# -> grammar kinds exercised=35/35, exit 0

# Extra seeds for generator stability:
python3 tools/fuzz_diff.py --candidate /usr/bin/zsh --count 200 --seed 7
# -> total=200 mismatch=0
python3 tools/fuzz_diff.py --candidate /usr/bin/zsh --count 200 --seed 12345
# -> total=200 mismatch=0

# Hand-written seed corpus:
python3 tools/fuzz_diff.py --candidate /usr/bin/zsh --count 0 \
  --seeds-dir tests/fuzz --json /tmp/ai-agent/zshblood-fuzz-review/seeds57.json
# -> fuzz: total=57 mismatch=0 pass=57 timeouts=0, exit 0
```

Aggregate: **650 generated cases + 57 seeds, 0 mismatches** across three
generator seeds. Separately, 300 generated scripts were syntax-checked with
`zsh -f -n`: 0 syntax errors, all executed to exit 0 with at least six output
lines (no early top-level abort).

Candidate-path check with a temporary stub that prints the pre-implementation
banner and exits 2 (the real `out/zsh-blood` is not built in this worktree):

```sh
python3 tools/fuzz_diff.py \
  --candidate /tmp/ai-agent/zshblood-fuzz-review/fake-zshblood \
  --count 8 --seed 3 --save-dir /tmp/ai-agent/zshblood-fuzz-review/failures
# -> total=8 mismatch=8 pass=0, exit 1; 8 .sh + 8 .diff.txt saved
```

Missing candidate path exits 2 with an actionable message.

### Reproducing the oracle evidence in this document

```sh
cd /var/tmp/zshblood-fuzz-review
# Any one-liner from this doc, e.g.:
zsh -f -c 'a=(one two three); echo "range=[${a[2,3]}]"'
# Or run the matching seed under the differential harness:
python3 tools/fuzz_diff.py --candidate /usr/bin/zsh --count 0 \
  --seeds-dir tests/fuzz --verbose | rg 'seed/23|seed/54'
```

When the real candidate exists, the intended command is:

```sh
python3 tools/fuzz_diff.py --candidate out/zsh-blood --count 250 --seed 1 \
  --seeds-dir tests/fuzz --save-dir tests/fuzz/failures \
  --json /tmp/ai-agent/zshblood-fuzz-review/candidate.json
```

Expect many mismatches until the parser/exec and the P0 items land; the saved
scripts and the seed numbers above are the ready-made triage queue.
