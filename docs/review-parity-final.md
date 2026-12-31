# Post-v0.1 parity review: prioritized risks

- Date: 2026-12-31
- Worktree: `/var/tmp/zshblood-parity-review2`, branch `feat/parity-review2`
- Reviewed base: `54d5fd9` (the main state with 124/137 corpus cases passing on `/tmp/ai-agent/zsh-oracle-main-124.json`)
- Oracle: `/usr/bin/zsh` -> `zsh 5.9.3 (x86_64-pc-linux-gnu)`
- Scope: read-only review of `core/src`, `syntax/src`, `expand/src`, `exec/src`, `app/src`, plus docs/tests; no Blood code, tools, or tests were modified.
- No Blood build was run (build lock busy). Every Blood path below is source-path analysis against `54d5fd9`; every `zsh` output and status below was measured with `env -i LC_ALL=C PATH=/usr/bin:/bin HOME=<tmp> TZ=UTC zsh -f ...`.

The 13 current corpus failures are mostly the intended builtin-wiring gaps (`alias`, `read`, `getopts`, `setopt`/`unsetopt`, `trap`, `ulimit`, `time`) plus diagnostic/`xtrace` mismatches. Wiring those builtins will expose the deeper issues below: several are structural in the AST, expansion, redirection, pipeline, and scope layers rather than missing dispatch entries.

## Priority summary

| ID | Pri | Finding | Primary area | Affected gates |
| --- | --- | --- | --- | --- |
| P0-1 | P0 | Anonymous function invocation and function-definition redirections are not executed/stored | `syntax/parser`, `core/ast`, `exec` | All 209 extracted cases (wrapper is `() { ... }`), A04#63-68 |
| P0-2 | P0 | Array/scalar/associative subscript assignment model is incomplete | `exec/exec.blood`, `syntax/parser`, `core/env` | A06#1-27, 41-49, 58-60, 69, 79-80, 84-103 |
| P0-3 | P0 | Command substitution status is dropped and capture is fragile | `exec/exec.blood` | A07#13, common assignments/loops |
| P0-4 | P0 | `break`/`continue` ignore arguments, levels, and loop context | `exec/exec.blood` | A07#2-9 |
| P0-5 | P0 | Arithmetic `for ((...))` loop is not implemented; arith lacks `++`/`--` and `[#base]`/`#char` | `syntax/parser`, `expand/arith` | A03#5, A03#9, common scripts |
| P0-6 | P0 | Prefix assignments leak; `typeset` in functions is global; local frames are fragile | `exec/exec.blood`, `exec/builtins_extra.blood` | A06#73, common scripts |
| P0-7 | P0 | Fatal expansion errors are swallowed; nested operator words are not expanded | `exec/exec.blood`, `expand/expand.blood` | `${x:?}`, `${p:-${q:-deep}}`, A03/A06 |
| P0-8 | P0 | Redirection/fd model lacks noclobber, fd variables, persistent dup/read/close, NULLCMD | `exec/exec.blood`, `core/ast` | A04#18-25, 38-49, 63-65, 71-72, 77-78 |
| P0-9 | P0 | Pipelines are sequential in-process capture; compound/function stages, builtin input, state isolation break | `exec/exec.blood` | A04 pipes, A07 state, common scripts |
| P0-10 | P0 | Persistent builtin state/stdin plumbing is absent for `read`, `getopts`, `trap`, `alias` | `exec/builtins_more.blood`, `core/env`, `exec/exec.blood` | A04 read blocks, `options_simple`, `while_read`, `trap_simple`, `alias_simple` |
| P0-11 | P0 | Wrapper/builtin/attribute/option gaps: `emulate`, `integer`, `float`, `typeset -p/-i/-F/-aU`, option registry | `exec/builtins_extra.blood`, `core/env.blood` | All 209 wrappers, A06#37/39/40/45/46/61/62/71/72/74/75/76/79/80 |
| P1-1 | P1 | `[[ ]]`/`case`/glob pattern quoting and options are lost | `exec/exec.blood`, `expand/glob.blood` | A07#15, common scripts |
| P1-2 | P1 | Parameter flags, array slices, and `${#a[sub]}` length are incomplete | `expand/expand.blood`, `exec/exec.blood` | A03#11, A06 output flags, common scripts |
| P1-3 | P1 | ANSI-C escapes `\e`, `\u`, `\U`, `\0`, `\M-` missing or mishandled | `expand/expand.blood`, `syntax/lexer.blood` | A03#5, A03#8, A03#9, A04#10 |
| P1-4 | P1 | Option/emulation gaps: RC_QUOTES, KSH_ARRAYS, GLOB_ASSIGN, CLOBBER_EMPTY, POSIX_BUILTINS, NULLCMD, MULTIOS | `core/env.blood`, `exec/builtins_extra.blood` | A03#6-7, A04#38-61, A04#78, A06#37/57/74-76 |
| P1-5 | P1 | `zsh/parameter` introspection and `which -x2` missing | `exec/exec.blood`, `core/env`, `expand` | A04#22, 45, 47, 66, 69, 70, 73, 74 |
| P1-6 | P1 | Here-document line continuation, multi-heredoc, and fd heredoc semantics | `exec/exec.blood`, `syntax/lexer.blood` | A04#16, 17, 73, 74, 77 |
| P1-7 | P1 | Process substitution and coprocess syntax unsupported | `syntax/parser`, `exec/exec.blood` | A04#25, 50 |
| P1-8 | P1 | `repeat N cmd` without `do`, `select` multi-iteration, case fallthrough | `syntax/parser`, `exec/exec.blood` | A06#71-72, common scripts |
| P1-9 | P1 | Alias expansion is not wired to parsing; aliases never apply | `syntax/lexer`, `syntax/parser`, `exec` | `alias_simple`, common scripts |
| P1-10 | P1 | `.`/`source` PATH search and args; CLI `-o`/`-e`/`-u`/`-x`; POSIX builtin failure semantics | `exec/exec.blood`, `exec/builtins.blood`, `app/main.blood` | A04#52-61, A07#2 |
| P2-1 | P2 | Diagnostic prefix/line/format mismatch (`zsh-blood:` vs `script:line:`, `(eval):N:`) | `app/main.blood`, `exec/exec.blood` | `cmd_notfound`, `quote_d1`, `readonly_sh`, most ztst error blocks |
| P2-2 | P2 | Arithmetic/expansion edge cases (`++`/`--`, negative exponent, NOUNSET, OCTAL_ZEROES, `~user`, pattern classes, byte length) | `expand/arith.blood`, `expand/expand.blood`, `core/env.blood` | Later expansion hardening |
| P2-3 | P2 | Readonly bypass in `env_set_scalar`; `__zshb_*` marker vars; predictable `/tmp` capture; strict UTF-8 source reads | `exec/exec.blood`, `app/main.blood` | Security/edge hardening |
| P2-4 | P2 | `errexit` only enforced at top level; `return` outside function; `shift` arithmetic; `exit` argument parsing | `exec/exec.blood`, `exec/builtins_extra.blood` | A07, common scripts |
| P2-5 | P2 | Later-stage architecture blockers for jobs/signals/ZLE/completion/modules/multibyte | `core`, `exec`, `app` | Roadmap stages |

---

## P0 findings

### P0-1 Anonymous functions are not invoked; function-definition redirections are dropped

Area: `syntax/src/parser.blood:870-881` (`Parser.parse_command`, `t.text == "()"`), `syntax/src/parser.blood:723-734` and `:906-930` (`parse_function_def`), `core/src/ast.blood:96` (`Command.Function`), `exec/src/exec.blood:210-213` (`.Function` arm).

Oracle:

```sh
zsh -f -c '() { echo anon; }'
# stdout: anon
# stderr: (empty), status: 0

zsh -f -c 'printf x > in; f() { cat; } < in; f'
# stdout: x, stderr: (empty), status: 0
```

Why Blood diverges: `Parser.parse_command` maps `() { body }` to `core.Command.Function { name: "", body }`. The `.Function` arm only inserts the body under `env.functions[""]` and returns `er(0)`; it never invokes the anonymous body. Likewise `parse_function_def` and the `name() {` branch in `parse_simple_command` return immediately without parsing trailing redirects, and `Command.Function` has no redirection field at all. Every extracted case under `tests/ztst_cases/` is wrapped in `() { ... } < zb_stdin`, so all 209 blocks would run zero test code (and parse/ignore wrapper redirects). A04#63-65 additionally require anonymous/named function redirections applied per invocation.

Fix: add an `AnonymousCall { body, redirs }` or a general `FunctionDef { name, body, redirs }` plus invoke semantics: `() { ... }` executes immediately with a fresh positional scope (and temp redirects), while `name() { ... } < file` stores redirects on the function definition and applies them each time `name` runs. Parse redirections after any compound body (`}`, `fi`, `done`, `esac`, subshell `)`) into the enclosing command. Confidence: high.

### P0-2 Array/scalar/associative subscript assignment model is incomplete

Area: `exec/src/exec.blood:1303-1371` (`apply_indexed_assignment`), `:1376-1431` (`apply_assignment`), `syntax/src/parser.blood:530-548` (`token_to_assign`), `syntax/src/lexer.blood:914-951` (`is_assignment_word`), `core/src/env.blood:210-262` (`assign_array`/`assign_assoc`).

Oracle:

```sh
zsh -f -c 'array=(1 2 3 4 5); array[1,6]=(42 43); print $array'
# stdout: 42 43, status 0

zsh -f -c 'array=(1 2 3 4 5); array[3]=(42 43); print $array'
# stdout: 1 2 42 43 4 5, status 0

zsh -f -c 's=abc; s[2]="X"; print $s'
# stdout: aXc, status 0

zsh -f -c 'typeset -A h; h=(a 1); h+=(b 2 c 3); print -l $h'
# stdout: 1\n2\n3\n, status 0

zsh -f -c 'typeset -A h; h=(one 1 two 2 odd)'
# stderr: zsh:1: bad set of key/value pairs for associative array
# status: 1
```

Why Blood diverges: `apply_indexed_assignment` only knows two shapes: an assoc literal key with a single scalar RHS, or an array with one arithmetic index replaced by one scalar (`values[uz] = value`, lines 1356-1362). It has no range/subslice RHS, no array RHS insertion, no `a[-n]`/out-of-range insert semantics, no `+=` element append, and no scalar-string subscript assignment. For scalar `s[2]`, `subj`/base is not an array or assoc so it returns `.None`, and `apply_assignment` (1376-1424) treats the whole raw text `s[2]` as an ordinary variable name via `env.assign_scalar`. `h+=(...)` fails because `token_to_assign` splits at the first `=` and produces names like `h[one]+`; `apply_assignment` removes trailing `+` only from the full raw name, and array-literal append uses `env.get_array` (returns `None` for an assoc) and then calls `assign_array` (1362/1402), converting an assoc to an indexed array. `typeset -A h` followed by `h=(a 1)` takes the array-literal path in `apply_assignment` and replaces the assoc with an indexed array. Odd assoc values are never rejected. The corpus `array_assoc.sh` covers only `assoc[key]=value` readback, not these assignment forms.

Fix: introduce a typed LValue (`Scalar`, `ArrayElem`, `ArraySlice`, `AssocElem`, `Assoc`) with subscript parsing separated from arithmetic evaluation; implement zsh array replacement/insert semantics for slice RHS including padding/truncation and negative indices; preserve container kind (`Assoc` RHS must map key/value pairs and reject odd counts); handle `+=` per container (append entries for assoc, list for array, arithmetic/string concat for scalars) and ensure `typeset -A/-a NAME=(...)` passes the array literal to the declaration rather than as a prefix assignment. Confidence: high.

### P0-3 Command substitution status is dropped and capture is fragile

Area: `exec/src/exec.blood:1242-1262` (`run_cmdsub_capture`), `:1070-1099` (`prep_word`), `:1162-1169` (`exec_expand_str`), `:1376-1431` (`apply_assignment`), `:166-196` (`For`).

Oracle:

```sh
zsh -f -c 'x=$(exit 3); echo $?'
# stdout: 3, status: 0

zsh -f -c 'false; for x in $(echo 1 2; (exit 3)); do print $?; done'
# stdout: 3\n0\n, status: 0
```

Why Blood diverges: `run_cmdsub_capture` returns only `str`; it reads the sub-exit status from `run_script_state` into `_` at line 1254. `prep_word` then replaces every `CmdSub` with a single-quoted `Lit` carrying only text. Consequently `apply_assignment` always returns 0 for `x=$(exit 3)`, and `For` expansion never updates `env.status` to the expansion's final substitution status before the first body command. A07#13 (expected `3\n0\n`) directly exercises this. Capture also uses predictable `/tmp/zshb-cap-${pid}-${n}` files, decodes through lossy UTF-8, and never removes the files or checks write errors.

Fix: thread a status/`ExecResult` side channel through word expansion (`ExpandOut { words, status }` or an `ExecContext` field), have command substitutions run in a cloned env with stdout connected to a pipe or a uniquely-created temp file that is closed/unlinked, and update `env.status` per zsh rules (assignment status = last cmdsub status; `for` expansion status visible to first body command then reset by the body). Confidence: high.

### P0-4 `break`/`continue` ignore arguments, loop levels, and outside-loop errors

Area: `exec/src/exec.blood:1543-1549` (`run_simple`), `:166-196` (For loop), `:144-165` (While loop), `exec/src/exec.blood:88-103` (`run_script_state` ignoring flow flags).

Oracle:

```sh
zsh -f -c 'for outer in 0 1; do break 0; done'
# stderr: zsh:break:1: argument is not positive: 0
# status: 1

zsh -f -c 'fn() { continue; }; fn'
# stderr: fn:continue: not in while, until, select, or repeat loop
# status: 1

zsh -f -c 'for outer in 0 1; do for inner in 0 1; do printf "%s%s " $outer $inner; continue 2; echo bad; done; echo mid; done; echo'
# stdout: 00 10 \n (no "bad", no "mid"), status: 0
```

Why Blood diverges: `run_simple` maps `name == "break"` to `er_break()` and `"continue"` to `er_continue()` without inspecting arguments or loop depth. The loop arms only honor one boolean flag, so `continue 2`/`break 2` behave as level 1; `break 0` and negative values do not error; `continue`/`break` outside any loop return the flow flag to top level where `run_script_state` ignores it and returns status 0 with no diagnostic. A07#2-5 and #7-9 fail; A07#6 (break from function inside a loop) happens to propagate the flag into the caller `For` and passes.

Fix: maintain an explicit loop-depth counter in the execution context, evaluate the optional count as arithmetic (zsh rejects non-positive values with `<loc>:break:<line>: argument is not positive: N`), consume/decrement levels in enclosing loop arms, and emit context errors when no enclosing loop exists. Preserve zsh's special rule that a function called inside a loop can propagate `break` to the caller loop. Confidence: high.

### P0-5 Arithmetic `for ((...))` is unimplemented; arithmetic lacks `++`/`--` and base/char output

Area: `syntax/src/parser.blood:977-991` (`parse_for`), `exec/src/exec.blood:166-196` (`For` arm), `expand/src/arith.blood:182-234` (`parse_primary`/`parse_unary`), `:257-321` (mul/add), `:461-492` (`parse_assignment`).

Oracle:

```sh
zsh -f -c 'for ((i=0;i<3;i++)); do echo $i; done'
# stdout: 0\n1\n2\n, status: 0

zsh -f -c 'chars=hi; for ((i=1;i<=$#chars;i++)); do char=$chars[$i]; print $(( [#16] #char )); done'
# stdout: 16#68\n16#69\n, status: 0

zsh -f -c 'z=0; echo "$((z++)) $z $((++z))"'
# stdout: 0 1 2, status: 0
```

Why Blood diverges: `parse_for` treats `for ((...))` as `Command.For { name: arith_expr, words: None }` (line 991). Exec's `For` arm sees `words == None` and iterates `env.positional` (empty), assigning loop variable name equal to the whole expression string; init/condition/increment never run. In addition `arith.blood` has no prefix/postfix `++`/`--` (so the increment cannot parse even if loop orchestration were added), no base output `[#16]`, and no `#char` character code operator. `parse_primary` fails on `[`, and `.Arith` in `exec.blood:222-225` catches failures as `0`, silently producing wrong output. A03#5 and A03#9 depend on all of these.

Fix: add a distinct `ForArith { init, cond, incr, body }` AST/exec path (or explicit marker envelope) that evaluates init once, cond before each iteration, body, then incr even after `continue`; implement `++`/`--`, `#name` char code, and `[#base]` output formatting in arithmetic. Never swallow arithmetic parse errors into `0`. Confidence: high.

### P0-6 Prefix assignments leak; `typeset` in functions leaks global; local scope is incomplete

Area: `exec/src/exec.blood:2064-2081` (`run_builtin_cmd`), `:1557-1573` (function call prefix assignments), `:1455-1516` (`scope_enter`/`scope_record_locals`/`scope_exit`), `exec/src/builtins_extra.blood:990-1119` (`apply_declare`), `exec/src/builtins.blood:123-133` (`typeset`/`local` dispatch).

Oracle:

```sh
zsh -f -c 'FOO=bar echo hi; echo "[$FOO]"'
# stdout: hi\n[]\n, status: 0

zsh -f -c 'g() { echo in=$FOO; }; FOO=bar g; echo "[$FOO]"'
# stdout: in=bar\n[]\n, status: 0

zsh -f -c 'f() { typeset y=in; echo $y; }; y=out; f; echo $y'
# stdout: in\nout\n, status: 0
```

Why Blood diverges: `run_builtin_cmd` applies `sc.assigns` directly to `env` with `env_set_scalar` and never restores (2066-2070). Function calls apply prefix assignments directly to `env` (1565-1567); `scope_exit` restores only names recorded by an explicit `local` call, so `FOO` persists. `typeset`/`declare` inside a function calls `apply_typeset` without `scope_record_locals`, and `apply_declare` always writes globals, whereas zsh makes `typeset` local inside a function by default. A06#73 (`HELLO=universe call` then `call` must see `world`) fails because the temporary prefix assignment leaked. Command prefix assignments also use legacy `expand_word_to_str` rather than `expand_word_mut` (no array/flag handling).

Fix: implement a real scope frame in `core.Env` (or execution context) that snapshots/restores variables for temp command assignments and function locals; make `typeset`/`local` declarations inside functions local unless `-g`; evaluate prefix assignment values through the real expander; ensure prefix assignments do not leak into builtins/functions after return. Remove marker variables from user-visible variable tables. Confidence: high.

### P0-7 Fatal expansion errors are swallowed; nested operator words are not expanded

Area: `exec/src/exec.blood:1122-1124` (`exec_expand_word` catch/fallback), `:624-687` (legacy `expand_param`), `expand/src/expand.blood:554-645` (`apply_param_op`), `:585-593` (`:?` message).

Oracle:

```sh
zsh -f -c 'unset x; echo before; echo ${x:?boom}; echo after'
# stdout: before
# stderr: zsh:1: x: boom
# status: 1

zsh -f -c 'unset p q; echo "[${p:-${q:-deep}}]"'
# stdout: [deep], status: 0
```

Why Blood diverges: `exec_expand_word` wraps `expand.expand_word_mut` in `catch { _ => expand_word_simple(...) }`; the fallback `expand_param` handles raw bodies and prints `zsh-blood: ${name}: $msg` then returns empty string instead of failing the command/shell. `apply_param_op` returns the default/alternate word substring verbatim, without recursively expanding `${...}`/`$var`, so `${p:-${q:-deep}}` yields the literal `${q:-deep}` (or is mishandled by the fallback). `${x:?}` without a message also uses the wrong wording (`parameter null or not set` vs zsh `parameter not set`). Fatal expansion errors must abort the current non-interactive shell/subshell with status 1; the current catch masks them and continues.

Fix: make expansion return `Result` all the way through `exec_expand_word`/`run_simple` with line/location metadata; never fall back to a second partial expander on ParseError; recursively expand operator words with the correct `:-/:=/:+/:?/-/=/+/?#%` quoting semantics (pattern words need explicit quote-aware expansion); match zsh message wording. Confidence: high.

### P0-8 Redirection/fd model is missing core zsh semantics

Area: `core/src/ast.blood:74-79` (`Redirect` has only numeric `fd`), `exec/src/exec.blood:1868-1966` (`make_redir_plan`), `:1821-1866` (`run_exec_builtin`), `:1518-1531` (`run_simple` assignment-only redirs), `:1586-1607` (`apply_redirections_only`), `:1926-1962` (`DupOut`/`DupIn`).

Oracle:

```sh
cd /tmp/zbp4
zsh -f -c 'setopt noclobber; echo old > f; echo new > f; echo "rc=$?"; cat f'
# stderr: zsh:1: file exists: f
# stdout: rc=1\nold\n

zsh -f -c 'exec 3>&1; echo hi >&3'
# stdout: hi\n, status: 0

zsh -f -c 'printf abc >in; exec 3<in; cat <&3'
# stdout: abc, status: 0

zsh -f -c 'unset NULLCMD; >out; echo rc=$?'
# stderr: zsh:1: redirection with no command
# status: 1
```

Why Blood diverges: `make_redir_plan` ignores `CLOBBER`/`NOCLOBBER` (and `CLOBBER_EMPTY`) and always truncates via `prepare_redir_file(path, false)`; `.Read` ignores `r.fd` and always sets stdin, while `exec 3>...` only records a path string for `fd >= 3`; `DupOut` handles only `&1`/`&2`, and `>&3` after `exec 3>&1` falls into the filename branch, creating a file named `&3`; `DupIn` only handles `&0`/`0`, so `<&3` is treated as a path; `{myfd}>log`/`exec {testfd}<<HERE` fd-variable syntax has no AST/exec representation and never sets `myfd`; all-redirection commands ignore `NULLCMD`/`READNULLCMD` and `apply_redirections_only` returns status 0 even when line 1530 discards its error. These cover A04#38-49, #63-65, #71-72, #77-78 and fd-var blocks.

Fix: replace the string-sink planner with a real fd table (map fd -> open file/pipe/dup target, per-command overlays and persistent shell entries), parse `{var}` fd targets into the AST, implement noclobber/clobberempty checks, NULLCMD/READNULLCMD execution of redirection-only commands, and propagate redirection open errors with zsh diagnostics/status. Confidence: high.

### P0-9 Pipelines are sequential buffered capture; compound/function stages, builtin input, and state isolation are wrong

Area: `exec/src/exec.blood:2224-2249` (`run_pipeline`), `:2251-2262` (`run_command_captured`), `:2264-2333` (`run_simple_captured`), `:144-196` loops/list state, `:330-357` env clone used for subshells.

Oracle:

```sh
zsh -f -c '{ echo a; echo b; } | wc -l'
# stdout: 2, status: 0

zsh -f -c 'f() { echo hi; }; f | cat'
# stdout: hi, status: 0

zsh -f -c 'x=before; { x=after; } | cat; echo $x'
# stdout: before, status: 0

zsh -f -c 'echo hi | read x; echo "x=$x"'
# stdout: x=hi, status: 0

zsh -f -c 'yes | head -1'
# stdout: y, status: 0 (must terminate)
```

Why Blood diverges: `run_command_captured` only handles `Command.Simple`; groups, `if`/`while`/`for`, subshells, and pipelines fall back to `run_command` which writes directly to the parent and returns empty bytes, so `{ echo a; echo b; } | wc -l` prints both lines plus `0` instead of `2`. `run_simple_captured` recognizes only `is_builtin`, so function names are spawned as external commands and fail. Builtin stages call `run_builtin_inner` without `stage_input` (no stdin plumbing), and `run_pipeline` executes every stage in the parent env; zsh runs non-last stages in subshells and the last stage in the current shell (measured: first-stage `x=after` does not persist, last-stage `read x` does). Pipeline stages are fully buffered sequentially, so a producer with no consumer like `yes | head -1` never terminates; prefix assignments are explicitly dropped for pipeline externals (`mut_cmd.env = env.export_env()` at 2310), and explicit redirections on non-last stages are ignored (plan.out is not emitted at 2294-2300/2331-2332). A04 pipe blocks and common scripts hit these.

Fix: build a real process pipeline using OS pipes and concurrent child processes (with subshell env for non-last stages and current-env builtins/compound/function support for the last stage); pass stdin as a stream/fd to builtins (`read`) and external children; apply prefix assignments and per-stage redirections before spawn; propagate per-stage statuses into `pipestatus`; preserve output interleaving by connecting fds directly rather than capturing stdout/stderr separately. Confidence: high.

### P0-10 Persistent builtin state and stdin plumbing are missing for `read`, `getopts`, `trap`, `alias`

Area: `exec/src/builtins_more.blood:585-705` (`builtin_read_cfg` returns `remaining`), `:845-904` (`builtin_getopts` takes `mut st: GetoptsState`), `:1394-1685` (`TrapTable`), `:979-1050` (`AliasTable`), `exec/src/exec.blood:15-153` (`run_builtin_inner` has no stdin/state parameters), `core/src/env.blood:41-56` (`Env` has no fd/stdin/getopts/alias/trap state).

Oracle:

```sh
zsh -f -c 'printf "a\nb\n" | while read line; do echo got=$line; done'
# stdout: got=a\ngot=b\n, status: 0

zsh -f -c $'set -- -ab\nwhile getopts ab o; do echo $o; done'
# stdout: a\nb\n, status: 0

zsh -f -c $'trap "echo bye" EXIT; echo hi'
# stdout: hi\nbye\n, status: 0
```

Why Blood diverges: the new builtins are pure helper APIs requiring caller-owned state (`ReadResult.remaining`, `GetoptsState`, `TrapTable`, `AliasTable`), but `run_builtin_inner` has no execution-context argument and there is no persistent shell executor state in `Env` or `exec`. A naive wiring that calls `builtin_read_bytes` on freshly read stdin loses `remaining` and breaks `while read`; a fresh `GetoptsState` resets `st.off = 1` each call, so clustered options like `-ab` repeat the first letter forever. `trap` handlers have no exit hook in `run_script_state`/`app.main`, and `alias`/`unalias` tables are not reachable from the parser/lexer (see P1-9). A04 has 10 blocks tagged `builtin-read`, plus `read_stdin`, `while_read`, `options_simple`, `trap_simple`, `alias_simple`.

Fix: add a persistent `ExecContext`/shell runtime object holding stdin buffers (or streaming fd), per-stream getopts state, trap table, alias table, fd table, loop depth, and options; pass it through builtins and execute EXIT trap on normal script/subshell termination. Confidence: high.

### P0-11 Wrapper/builtin/attribute/option gaps block the 209 extracted cases and A06 attributes

Area: `exec/src/builtins.blood:4-12` (`is_builtin`), `exec/src/builtins_extra.blood:990-1119` (`apply_declare` supports only `-a -A -x -r -i/-g` loosely, no `-p/-F/-U`), `core/src/env.blood:491-545` (`known_option_names` only 7 options), `exec/src/exec.blood:54-65` (`errexit`/options), `exec/src/exec.blood:112` (xtrace absent).

Oracle:

```sh
zsh -f -c 'emulate -R zsh; unsetopt localloops; echo ok'
# stdout: ok, status: 0

zsh -f -c 'integer i=10; i+=20; echo $i'
# stdout: 30, status: 0

zsh -f -c 'typeset -aU u=(a b a c); print -l $u'
# stdout: a\nb\nc\n, status: 0

zsh -f -c 'typeset -A h; h=(a 1); typeset -p h'
# stdout: typeset -A h=( [a]=1 ), status: 0
```

Why Blood diverges: even after `builtins_more` dispatch is wired, `emulate`, `integer`, `float`, `which`, `umask`, and `time` have no implementation anywhere in `src` (grep shows no `emulate`/`integer`/`float` builtin), and `printf` is not in `is_builtin` so zsh builtin semantics such as `printf "%g\n" f` (evaluating parameter `f` as numeric 5.7) fall through to `/usr/bin/printf`. `apply_declare` rejects `-p`/`-F`/`-U` as `bad option` and does not persist integer/float attributes (`core.Variable` has only Scalar/Array/Assoc), so A06#39/40/45/46/61/62/74/79/80 fail; `typeset -p` is used by A06#74 and type introspection `${(t)foo}` by A06#76. `unsetopt localloops` (present in every extracted wrapper) hits `UnknownOption` because `known_option_names` lacks `LOCAL_LOOPS` (and `GLOB_ASSIGN`, `KSH_ARRAYS`, `CLOBBER_EMPTY`, `POSIX_BUILTINS`, `MULTIOS`, etc.), printing `no such option: localloops` to stderr; `emulate -R zsh` prints `zsh-blood: command not found: emulate` to stderr on every block unless implemented. `set -x` stores an option but emits no trace, failing `basic/builtin_set.sh`.

Fix: add missing builtins (`emulate` with at least `-R zsh` no-op/option resets, `integer`/`float` wrappers over typed declarations, `which`, `umask`, `time` keyword, builtin `printf`); extend `Variable` with numeric/unique/attributes or an attribute map; implement `typeset -p` rendering, `-aU`, `-i`, `-F`; register the full option set needed by the slice in `known_option_names` and unify `set -o`/`setopt` option keys; implement `set -x` tracing with zsh location format and `set -u` enforcement. Confidence: high.

---

## P1 findings

### P1-1 `[[ ]]`, `case`, and glob pattern quoting/options are lost

Area: `syntax/src/parser.blood:791-809` (`parse_cond_command` flattens tokens to a raw string), `exec/src/exec.blood:2150-2170` (`run_cond` re-parses and calls `exec_expand_words`), `:198-209` (`Case` expands pattern with `exec_expand_str` then `glob_match`), `:1141-1157` (`exec_expand_word` glob options), `expand/src/glob.blood:342-449` (`expand_glob_opts`).

Oracle:

```sh
cd /tmp/zbp3 && touch a
zsh -f -c '[[ foo = * ]] && echo yes || echo no'
# stdout: yes

zsh -f -c '[[ ax == "a*" ]] && echo yes || echo no'
# stdout: no

zsh -f -c 'case abc in "*") echo lit;; esac'
# stdout: (empty), status: 0

zsh -f -c 'false; for x in NonExistentFilePrefix*(N); do print executed; done'
# stdout: (empty), status: 0
```

Why Blood diverges: `[[ ]]` is serialized back to a command string and re-parsed, then `exec_expand_words` performs pathname expansion and word splitting on operands. In a directory with files, `*` becomes filenames, so `[[ foo = * ]]` is false; quote removal happens in `parse_word_text`/`eval_cond`, so quoted `"a*"` loses literalness and is still treated as a glob pattern. `Case` expands the pattern through `exec_expand_str`, which removes quotes before `glob_match`, making quoted `"*"` match `abc`. Glob has no `GLOB_DOTS`/`NOMATCH` option handling (`exec_expand_word` passes `dotglob: false, nomatch_error: false`), and qualifiers `(N)` are not parsed by `glob.blood` (its scope comment says qualifiers/extglob are excluded), so A07#15 executes once with the literal pattern instead of zero times. `run_cond` also turns syntax errors into false/1 rather than zsh status 2.

Fix: give `Cond`/`Case` typed AST operands retaining quote/pattern flags; expand condition words with no pathname expansion/word splitting (zsh rules), keep quoted pattern characters literal at match time, parse glob qualifiers `(N)`, `(D)`, etc., read `NOMATCH`/`GLOB_DOTS`/`NULL_GLOB`/`EXTENDED_GLOB` from options, and make unmatched globs with NOMATCH a command-fatal error. Confidence: high.

### P1-2 Parameter flags, array slices, and `${#a[sub]}` are incomplete

Area: `expand/src/expand.blood:700-811` (`expand_param`), `:30-84` (`get_scalar`/`get_value_len`), `:467-523` (`apply_single_modifier`/`apply_substring`), `exec/src/exec.blood:1038-1052` (`prep_special_param` handles only `(P)` and `(q)`), `:740-777` (array subscript with rest op).

Oracle:

```sh
zsh -f -c 'a=(zero one two three); printf "<%s>" "${a[@]:1:2}"; echo'
# stdout: <one><two>

zsh -f -c 'a=(zero one two); echo "${#a[2]} ${#a[2,3]}"'
# stdout: 3 2

zsh -f -c 'foo=$'\''one\\two'\''; print -r ${(q+)foo}'
# output: $'one\\two'
```

Why Blood diverges: `prep_special_param` only recognizes `(P)` and `(q)` at the start of `${...}` and returns a literal; `(q+)`, `(q@)`, `(kv)`, `(t)`, `(I)`, `(z)` and flags with arguments are unhandled. `${#a[sub]}` strips at `[` and returns `get_value_len(env, base)` (total count), ignoring subscript/range/character length. For `${a[@]:1:2}` the array subscript branch selects `select_subscript(env, vals, "@")` which joins the array into one scalar, then applies substring syntax to that joined string, losing field boundaries. Also `get_scalar` still lacks `$`/`!` fallback only patched in `exec.init_env`, and `${(P)arr}` indirect array expansion is scalar-only.

Fix: parse zsh parameter flags into a structured list (q/q+/q@/P/k/v/t/I/U/L/z etc.) and implement them in expand rather than special-casing strings in exec; implement array slice offsets/lengths on vectors before joining; compute `${#...}` based on the selector type (element char count for single index, selected count for ranges, array count for @/*). Confidence: high.

### P1-3 ANSI-C and print/printf escape decoding is incomplete

Area: `expand/src/expand.blood:127-186` (`decode_ansi_c`), `syntax/src/lexer.blood:729-764` (`ansi_c_decode`), `exec/src/builtins_extra.blood:192-305` (`escape_one`).

Oracle:

```sh
env -i LC_ALL=C PATH=/usr/bin:/bin zsh -f -c 'printf "%%s" $'\''\u0041\e'\'' | od -An -tx1'
# stdout: 41 1b
zsh -f -c 'print "<\u0041>"; printf "%s\n" $'"'"'<\u0042>'"'"'; print "<\u0043>"; printf "%s\n" $'"'"'<\u0044>'"'"''
# stdout: <A>\n<B>\n<C>\n<D>\n
```

Why Blood diverges: `decode_ansi_c` handles `\n \t \r \a \b \f \v \\ \' \" \? \xHH` and octal, but treats `\e`, `\u`, `\U`, `\M-`, `\C-`, `\0` as unknown escapes by dropping the backslash and keeping the next byte (`\u` becomes `u`, `\e` becomes `e`, `\0` becomes `0`). `lexer.ansi_c_decode` (used for heredoc delimiters and copied logic) is even smaller and lacks `\a`, `\v`, octal, `\e`, `\u`, `\U`. `builtins_extra.escape_one` implements `\e`/`\u`/`\U` for `print`/`echo`, but that does not help `$'...'` decoding in `expand`, and `printf` is currently the external `/usr/bin/printf` rather than a zsh builtin. A03#5/#8/#9 and A04#10 hit these.

Fix: unify one ANSI-C decoder used by lexer/expand/print/printf supporting `\a \b \e \f \n \r \t \v \\ \' \" \? \xHH \uHHHH \UHHHHHHHH \0NNN`, metafied `\M-`/`\C-` under LC_ALL=C, and `posixstrings`; implement zsh builtin `printf` with zsh conversion rules. Confidence: high.

### P1-4 Option and emulation gaps from ztst not covered by the 137 corpus

Area: `core/src/env.blood:491-545` (`known_option_names`, `option_default`), `exec/src/builtins_extra.blood:990-1258` (`apply_declare`/`apply_set`), `syntax/src/parser.blood`/`lexer.blood` (no option-aware parsing), `exec/src/exec.blood:1130-1157`, `:1868-1966`.

Oracle:

```sh
zsh -f -c "print -r ''''"
# with default: empty line; after setopt rcquotes: one quote
zsh -f -c 'setopt ksharrays; a=(first second); a+=last; print -l $a'
# stdout: firstlast
zsh -f -c 'setopt globassign; foo=tmpf*; print $foo'
# stdout: tmpf* (then expands to matching files when they exist)
zsh -f -c 'setopt noclobber clobberempty; : >f; touch f; print Works >f; echo rc=$?'
# stderr: file exists: f, status 1 for overwrite of empty existing file
```

Why Blood diverges: only seven options exist in `known_option_names`; all others produce `no such option`. `RC_QUOTES` is not implemented in quote lexing/parsing (and parsing has no option context, which matters because zsh uses the option at parse time; the extracted A03#7 wrapper `setopt rcquotes` runs before `eval`, so `eval` parse would need current options). `KSH_ARRAYS` changes zero-based indexing and `a+=last` append semantics; `GLOB_ASSIGN` makes unquoted scalar assignments glob-expand; `CLOBBER_EMPTY` permits clobbering empty files under NOCLOBBER; `MULTIOS` is absent (`echo hi >f | cat` must write both file and pipe, A04#32-36); `POSIX_BUILTINS` changes fatal behavior of redirection/special-builtin errors and `.` lookup (A04#52-61); `LOCAL_LOOPS` is unset in every wrapper; `NULLCMD`/`READNULLCMD` redirect-only commands are ignored. `set -o ergonomic` stores raw lowercase keys while `setopt` uses canonical uppercase keys, so option lookup paths are inconsistent.

Fix: create a comprehensive option registry with canonical names, aliases, and defaults; make `set -o`/`setopt` share it; thread option state into lex/parse for RC_QUOTES and alias expansion; implement KSH_ARRAYS, GLOB_ASSIGN, CLOBBER_EMPTY, MULTIOS, NULLCMD/READNULLCMD, and the POSIX_BUILTINS/document failure rules. Confidence: high.

### P1-5 `zsh/parameter` introspection and `which -x2` are missing

Area: `core/src/env.blood:41-56` (`Env` has no `pipestatus`/`functions` introspection), `expand/src/expand.blood:30-61` (`get_scalar`), `exec/src/builtins.blood:4-12` (`is_builtin`, no `which`), `exec/src/exec.blood:210-213` (functions stored as AST only, no source text).

Oracle:

```sh
zsh -f -c 'false | true; echo ${pipestatus[*]}'
# stdout: 1 0
zsh -f -c 'f() { echo hi; }; which -x2 f'
# prints function source representation; $functions[f] contains body text
zsh -f -c 'typeset -A h; print ${(t)h}'
# stdout: association-local (inside function; association outside)
```

Why Blood diverges: `pipestatus` is never stored (P2-6 from earlier review remains), function source text/pretty-printing is not retained in `Env.functions`, `which` is not a builtin, and `${(t)var}` returns empty because parameter flags are unsupported. A04#22, 45, 47, 66, 69, 70, 73, 74 depend on `$pipestatus`, `$functions[...]`, or `which -x2` for exact output.

Fix: record per-pipeline status vectors and project `pipestatus` in `get_param`; store original function source text or a canonical pretty-printer alongside the AST; implement `which`/`functions` introspection; implement `${(t)}` type strings. Confidence: high.

### P1-6 Here-document continuation and fd heredoc semantics

Area: `exec/src/exec.blood:1675-1716` (`expand_heredoc_text`), `:1918-1925` (`HereDoc`/`HereDocStrip`), `syntax/src/lexer.blood:877-913` (`read_heredoc_body`), `syntax/src/parser.blood:81-101` (`pair_heredoc_bodies`).

Oracle:

```sh
zsh -f -c $'foo=bar; cat <<-HERE\n\t$foo\\\n\t$foo\n\tHERE' | od -An -c
# stdout: bar\tbar\n   (backslash-newline removed in unquoted heredoc)
zsh -f -c $'cat <<-HERE\n\ta\\\\\nb\n\tHERE'
# in quoted delimiter body the backslash-newline is preserved
zsh -f -c 'exec {testfd}<<HERE
line1
HERE
cat <&$testfd'
# stdout: line1
```

Why Blood diverges: `expand_heredoc_text` handles backslash quoting only for `$`, backtick, and backslash (1683-1694); a backslash followed by newline is emitted literally instead of joining lines for unquoted heredocs, contrary to A04#16/#17 outputs. `HereDocStrip` tabs are stripped by the lexer (good), but fd-form heredocs (`exec {fd}<<`) require fd-variable support absent from AST; multiple heredocs on one line are parsed into a map keyed by operator position, but `eval "$(functions ...)"` re-evaluation requires function source printing and parser fidelity (A04#73/74). Unquoted heredoc `$name` expansion routes through `exec_expand_str`/assignment semantics rather than strict double-quote rules, and backtick arrays/flags inherit expander gaps.

Fix: implement double-quote-like heredoc expansion (including backslash-newline removal, only for unquoted delimiter), handle fd-var heredoc allocation, ensure heredoc bodies preserve exact newline/tab semantics, and integrate `functions` pretty printing for re-eval round trips. Confidence: high.

### P1-7 Process substitution and coprocess syntax unsupported

Area: `syntax/src/lexer.blood:613-719` (`lex_word` process subst detection returns raw `<(...)`/`>(...)`; parser has no process-substitution AST), `core/src/ast.blood:46-53`, `exec/src/exec.blood` (no `=(...)`/`<( )`/`>( )`/coproc handling; `run_command` has no background job spawn).

Oracle:

```sh
zsh -f -c 'cat =(echo hi)'
# stdout: hi
zsh -f -c 'read x < <(echo procsub); echo x=$x'
# stdout: x=procsub
zsh -f -c 'coproc cat; print hi >&p; read -p x; echo $x'
# stdout: hi
```

Why Blood diverges: lexer keeps `<(`, `>(`, and `=(` text inside words (it has no `=(` special handling at all; `=` is a normal char then `(` operator/compact qualifier logic), parser never creates a process substitution node, and exec has no temporary-file/pipe/background process infrastructure. Coproc `>&p`/`<&p` is treated as ordinary file path. A04#25 and A04#50 are tagged coprocess/process-substitution; both are expected deferral candidates but must be modeled before later parity stages.

Fix: add `WordPart.ProcessSub { kind, body }` and a coprocess job in execution context; implement `=( )` temp file and `<()`/`>()` pipe/`/dev/fd` semantics with cleanup; requires the concurrent process/fd model from P0-9 and job table. Confidence: high.

### P1-8 `repeat N command` without `do`, `select` only one iteration, case fallthrough

Area: `syntax/src/parser.blood:1036-1057` (`parse_repeat` requires `do`), `exec/src/exec.blood:260-326` (`run_select` reads all stdin and breaks after one choice at 322), `syntax/src/parser.blood:1185-1227` (`parse_compound_list_until_case_terminator` only handles `;;`; lexer has no `;&`/`;|` tokens).

Oracle:

```sh
zsh -f -c 'repeat 3 echo hi'
# stdout: hi\nhi\nhi\n, status: 0
zsh -f -c 'printf "1\n2\n" | zsh -f -c "select x in a b; do echo chose=\$x; done"'
# stdout: chose=a\nchose=b\n
zsh -f -c 'case x in x) echo one;& *) echo two;; esac'
# stdout: one\ntwo\n
```

Why Blood diverges: `parse_repeat` fails unless it sees `do`, so A06#71 (`repeat 10 PATH=. echo hello`) and A06#72 fail at eval parse time. `run_select` calls `std.sys.Stdio.read_all_bytes` once, discards everything but the first line, and returns after the first selection (`break` at 322); zsh loops until EOF or `break`, reprinting prompt, and reads line by line. `case` has no fallthrough marker support: lexer tokenizes `;&` as `;` + `&`, parser treats `;` as separator/terminator and loses `;&`/`;|` semantics. The corpus `select_simple.sh` only has `break` on empty stdin, so it does not cover multi-selection; no corpus case covers `repeat N cmd` or `;&`.

Fix: accept both `repeat N cmd` (single command) and `repeat N; do ...; done` in parser; store `Select`/`Repeat` as distinct AST nodes; implement select streaming input loop with prompt/REPLY validation; add `;&` and `;|` tokens and fallthrough execution in `Case`. Confidence: high.

### P1-9 Alias expansion is absent; aliases cannot work even after wiring `alias` builtin

Area: `syntax/src/lexer.blood`, `syntax/src/parser.blood` (no alias table/param anywhere; `syntax.parse(src)` has no env/state argument), `exec/src/exec.blood` (no alias table in Env/context), `exec/src/builtins_more.blood:906-1050` (`AliasTable` helpers are standalone only), `app/src/main.blood:247-260` (parses entire script at once).

Oracle (script file, incremental parse):

```sh
printf 'alias g="echo hi"\ng\n' > /tmp/a.zsh
zsh -f /tmp/a.zsh
# stdout: hi, status: 0
```

Why Blood diverges: main parses the whole source before executing, so even if `alias g=...` defines a table entry at runtime, `g` was already parsed as a simple command word and will be dispatched as command-not-found. There is no alias expansion pass in lexer/parser and no `AliasTable` stored in `Env`/execution context. The main-corpus failure `basic/alias_simple.sh` will remain red after the `alias` builtin is wired unless parser-level alias expansion (with incremental script execution) is added.

Fix: add alias table to shell context; lex/parse incrementally line/command at a time (needed also for eval locations and parse-time options); when in command-word position and not quoted, recursively expand aliases with trailing-space handling and zsh's alias expansion loop policy; make `alias`/`unalias` share that table. Confidence: high.

### P1-10 `.`/`source` PATH search/args, CLI option flags, POSIX builtin failure behavior

Area: `exec/src/builtins.blood:86-108` (`.`/`source`), `:10-41` (`run_builtin_inner` cd/export/etc status handling), `app/src/main.blood:146-227` (`parse_cli` only accepts `-f/-s/-c`), `exec/src/exec.blood:1609-1622` (`shell_resolve_path` uses PWD only).

Oracle:

```sh
zsh -f -o POSIX_BUILTINS -c '. ./missing; echo after'
# stderr: zsh:.:1: no such file or directory: ./missing
# status: 1, no "after"
zsh -f -c '. ./missing; echo after'
# stderr: zsh:.:1: no such file or directory: ./missing
# stdout: after, status: 0
mkdir -p /tmp/lib && printf 'echo sourced=$1\n' > /tmp/lib/s.sh
zsh -f -c 'path=(/tmp/lib $path); . s.sh arg1'
# stdout: sourced=arg1
```

Why Blood diverges: `.` resolves only `<PWD>/<path>` via `shell_resolve_path` (no `PATH` search and no positional-argument binding while sourcing); it prints `zsh-blood: source: cannot open ...` and returns status 1, always continuing subsequent commands. It does not distinguish POSIX_BUILTINS fatal error handling vs default non-posix zsh behavior (A04#52-61). `parse_cli` rejects `-o` (`no such option: -o`), `-e`, `-u`, `-x`, and other zsh flags with usage error, so child-shell tests A04#52-61 cannot launch the candidate as zsh-compatible child and A07#2 uses `-fc` (works) but error location differs. `source` file parse errors do not attach file/line location.

Fix: implement PATH lookup for `.`/`source` (PATH plus current dir rules matching zsh), bind extra args temporarily to positional params and restore, replicate POSIX_BUILTINS special-builtin failure abort, extend CLI short/long option parsing (`-o option`, `+o`, `-e/-u/-x`, `-o` combinations), and align error diagnostics with argv0/script prefixes. Confidence: high.

---

## P2 findings and later-stage risks

### P2-1 Diagnostic prefix, line, and formatting mismatch

Area: `app/src/main.blood:247-256` (parse error prints `zsh-blood: ${e.message}`), `exec/src/exec.blood:1993-2018` (`zsh-blood: command not found`, `redirection failed`), `exec/src/builtins.blood:32-46` (cd message), `:42-58` (readonly prefix), `exec/src/builtins_extra.blood:1190-1258` (set trace absent), `syntax/src/lexer.blood` error messages (`unterminated double quote` etc.).

Oracle/measured reference mismatches from `/tmp/ai-agent/zsh-oracle-main-124.json`:

```text
script.cmd_notfound: reference stderr `<SANDBOX>/script/case.sh:1: command not found: nonexistent_command_abc123`
script.quote_d1:     reference stderr `<SANDBOX>/script/case.sh:2: unmatched "`
script.readonly_sh:  reference stderr `<SANDBOX>/script/case.sh:3: read-only variable: x`
script.builtin_set:  reference stderr `+<SANDBOX>/script/case.sh:2> set +x`
```

Blood currently emits `zsh-blood:` prefixes, no script path/line, different wording (`unterminated double quote`) and no xtrace. For the 209 ztst sidecars every stderr line is compared exactly, including `(eval):N:` locations and builtin-function prefixes like `fn:continue:...` / `(eval):break:2: ...`; without a location model (`script`, `line`, `eval` nesting, function name) nearly every error block will mismatch even after semantics are fixed.

Fix: carry source origin/line/eval nesting in tokens/AST/exec context; render zsh `name:line: message` and `(eval):line: ...` formats; centralize diagnostics; implement xtrace formatting; match exact messages for common builtins (`command not found`, `cd`, `readonly`, unmatched quotes). Confidence: high.

### P2-2 Arithmetic and expansion edge cases

Area: `expand/src/arith.blood` (no `++`/`--`, `parse_pow` returns 0 for negative exponent at 240-244, plain `+ - *` i64 without wrapping helpers), `:101-107` (`OCTAL_ZEROES` read but not in option registry), `core/src/env.blood:491-501` (`NOUNSET` absent), `expand/src/expand.blood:103-113` (`expand_tilde` only `~`/HOME), `:229-316` (`apply_trim` pattern only `*`/`?`, no classes), `:75-84` (byte length), `:554-645` (pattern word not expanded).

Oracle examples:

```sh
zsh -f -c 'echo $((2**-1))'            # 0.5 (Blood 0)
zsh -f -c 'set -u; echo "$nosuch"'      # zsh:1: nosuch: parameter not set; status 1
zsh -f -c 'echo ~root'                  # /root
zsh -f -c 'setopt octalzeroes; echo $((010))' # 8
```

Blood's arithmetic is documented integer-only for v0.1, which is acceptable only if documented as an intentional gap; `set -u`/NOUNSET has no error path at all, `~user`/`~+`/`~-` remain literal, prefix/suffix pattern matching does not support `[...]` classes or variable-expanded pattern quoting, and `${#s}` counts bytes (correct under LC_ALL=C but wrong for later UTF-8 stage). `shift` uses decimal parse rather than arithmetic and ignores a second array-name argument semantics (`apply_shift` treats any non-decimal first arg as array name, but zsh evaluates arithmetic `shift 1+1`). `exit`/`return` parse only decimal (`exit 1+1` fails to 0 in Blood; zsh arithmetic 2). Ensure later stage adds wrapping ops, float promotion, and option registry entries.

### P2-3 Readonly bypass, marker variables, /tmp capture, UTF-8 source restriction

Area: `exec/src/exec.blood:469-476` (`env_set_scalar` resets `readonly: false` and overwrites), uses at `:188` (for loop var), `:2069` (prefix assign), `:308` (select), `exec/src/exec.blood:1171-1180`/`:1242-1262` (`__zshb_*` vars and `/tmp/zshb-cap-*`), `app/src/main.blood:300-320` (`read_text` rejects invalid UTF-8 source/stdin).

Oracle:

```sh
zsh -f -c 'readonly x=1; for x in 2; do :; done; echo $x'
# stderr: zsh:1: read-only variable: x; status 1
zsh -f -c 'x=1; echo ${__zshb_depth-unset}'
# stdout: unset  (internal vars must not be user-visible)
```

Blood's `env_set_scalar` unconditionally overwrites readonly state, so loop variables/select/prefix assignments can clobber `readonly` names instead of failing; internal `__zshb_depth`, `__zshb_locals_*`, `__zshb_cap`, `__zshb_cap_n` live in `env.vars` and are visible to scripts/`set`/parameter expansion; `/tmp/zshb-cap-PID-N` is predictable and never cleaned. The source loader requires valid UTF-8 and fails with `invalid UTF-8`, while zsh under `LC_ALL=C` is byte-oriented (A03 metafied bytes). Move internal state out of user vars, enforce readonly through a single checked assignment API, use secure temp/likely pipe capture, and preserve raw bytes in source/capture.

### P2-4 `errexit` scope, `return`/`exit`, status propagation corners

Area: `exec/src/exec.blood:88-103` (`run_script_state` only checks errexit at top-level), `:106-229` (`run_command` does not check errexit inside functions/lists), `exec/src/builtins.blood:78-84` (`exit`/`return` decimal parse and no outside-function error), `exec/src/builtins_extra.blood:1264-1295` (`shift`).

Oracle:

```sh
zsh -f -c 'set -e; f() { false; echo inside; }; f; echo after'
# stdout: (empty); status: 1 (neither inside nor after prints)
zsh -f -c 'set -e; false | true; echo after'
# stdout: after; status 0
zsh -f -c 'return 3'   # zsh: return: can only return from a function or sourced script; status 1
zsh -f -c 'exit 1+1'; echo $?  # zsh: 2 (arithmetic arg)
```

Blood only checks `errexit_on` after each top-level command in `run_script_state`; a function whose last command succeeds after an internal failure exits normally and prints `inside`/`after`. It does not distinguish commands in condition contexts for `errexit` suppression, `return` at top level runs as a flow flag and returns silently, and `exit`/`return` count arguments not arithmetic values. Pipeline status final-stage matches normal zsh but `pipestatus` missing (P1-5), and `$?` propagation around command substitution/for expansion is wrong (P0-3).

### P2-5 Later-stage architecture blockers (ZLE/completion/modules/signals/multibyte)

Not bug scope of this review, but the current architecture will block those stages unless addressed:

- Process model: `run_pipeline` is sequential buffered capture, `run_external` uses `run_status`/`spawn_io` wait-for-completion, background `&` is ignored in `List` (`exec.blood:124-133`) and `wait` returns 0 without reaping. Job control, signals, `trap` delivery, coproc, process substitution, and real streaming pipes require a fork/spawn/pipe/wait job table and signal handling layer.
- Shell state: `core.Env` is a flat map with positional/options/functions/cwd/pid/last_bg_pid only; no scope stack, no attributes (integer/float/unique/readonly-export variants), no aliases, traps, getopts state, fd table, stdin buffers, job table, or source-location stack. Adding these as ad-hoc marker variables (current `__zshb_*`) will cause visibility/collision bugs and makes nested functions/eval/source hard to restore correctly.
- Parser/AST: whole-script parse at startup with stringly lowering for `[[ ]]`, redirects missing fd-var/heredoc provenance, no distinct `AnonymousCall`, `ForArith`, `Select`, `Repeat`, `CaseFallthrough`, `ProcessSub` nodes, no function source retention. Interactive input (ZLE) needs incremental line/command parsing with continuation prompts and parse-time option/alias state; `eval`/source/diagnostics need origin and line tracking.
- Modules/introspection: no `zmodload` or module namespace; `zsh/parameter` projections (`functions`, `options`, `pipestatus`, `parameters`, `builtins`, `aliases`) are partial or absent; completion (later `Y` stage) needs module/autoload/`compadd`/builtin introspection; ZLE (`X`) needs terminal/raw-mode line editing, keymaps, widget/dispatch inputs not present in `app`/`std.sys`; multibyte stage needs byte-preserving strings plus locale-aware character/cell width (current `str` is UTF-8-lossy in places and `len()` is bytes).
- GPL boundary: continue clean-room for completion functions and never copy the GPL completion library; keep zsh-source as oracle only.

---

## 10 high-value next differential corpus cases

These target the riskiest gaps above; each should be a self-contained script under `tests/corpus/basic/` with no hardcoded expectations (differential oracle).

1. `anon_func_and_def_redirs.sh`
   ```sh
   () { echo anon-inline; }
   printf 'line1\n' > in
   f() { local v; read v; echo "f:$v"; } < in > out
   f
   cat out
   ```
   Covers wrapper blocker P0-1 and function redirection persistence.

2. `array_slice_and_index_assign.sh`
   ```sh
   a=(1 2 3 4 5)
   a[1,6]=(42 43); print $a
   a=(1 2 3 4 5); a[3]=(x y); print $a
   a=(1 2 3 4 5); a[-7]=z; print $a
   a=(1 2 3); a+=(4 5); print $a
   ```
   Covers P0-2 element/range/append assignment and out-of-range behavior.

3. `scalar_assoc_assign.sh`
   ```sh
   s=abc; s[2]=X; print $s
   s=abc; s[-1]=xyz; print $s
   s=abc; s[2,3]=Q; print $s
   typeset -A h; h=(a 1); h+=(b 2 c 3); print -l $h
   typeset -A h; h=(one 1 two 2 odd)
   ```
   Run the odd-key case in a subshell/trap-free way so it does not abort the whole script; split into two cases if fatal status behavior differs.

4. `cmdsub_status_propagation.sh`
   ```sh
   x=$(exit 3); echo "assign=$?"
   false; for y in $(echo 1 2; (exit 3)); do echo "$y:$?"; done
   (exit 4); echo "before=$?"
   ```
   Covers P0-3 and A07#13 behavior.

5. `break_continue_levels.sh`
   ```sh
   for outer in 0 1; do
     echo outer=$outer
     for inner in 0 1; do
       echo inner=$inner
       continue 2
       echo bad
     done
     echo mid
   done
   fn() { continue; }; fn
   ( for x in 1; do break 0; done )
   ```
   Use subshells for the error cases so the script checks diagnostics/status without killing earlier output; covers P0-4.

6. `arith_for_and_base.sh`
   ```sh
   for ((i=0; i<3; i++)); do echo i=$i; done
   c=hi
   for ((j=1; j<=$#c; j++)); do ch=$c[$j]; print $(( [#16] #ch )); done
   z=0; echo "$((z++)) $z $((++z))"
   ```
   Covers P0-5 and A03#5/#9 arithmetic forms.

7. `prefix_assign_and_scope.sh`
   ```sh
   FOO=bar echo "in=$FOO"; echo "out=$FOO"
   g() { echo "g=$FOO"; }; FOO=baz g; echo "after=$FOO"
   f() { typeset y=in; echo "local=$y"; }; y=out; f; echo "global=$y"
   export E=1; h() { echo "$E"; }; E=2 h; h
   ```
   Covers P0-6 and A06#73.

8. `fd_table_and_noclobber.sh`
   ```sh
   echo old > f
   setopt noclobber
   echo new > f; echo "rc=$?"
   cat f
   exec 3>&1; echo via3 >&3
   printf abc > in; exec 4< in; cat <&4
   myfd=; exec {myfd}> log; echo "fd=$myfd"; print msg >&$myfd; cat log
   ```
   Normalize the dynamically allocated fd number by printing only whether it is non-empty if needed; covers P0-8 and A04 blocks.

9. `pipeline_concurrency_semantics.sh`
   ```sh
   { echo a; echo b; } | wc -l
   f() { echo hi; }; f | cat
   x=before; { x=after; } | cat; echo "first=$x"
   echo hi | read x; echo "last=$x"
   echo hi > f | cat; echo "f=$(cat f)"
   printf '1\n2\n' | while read line; do echo "line=$line"; done
   ```
   Exclude `yes | head -1` from the default corpus (it will timeout until real pipes land), or add it as a separate bounded-timeout stress case; covers P0-9/P0-10.

10. `expansion_nested_fatal_flags.sh`
    ```sh
    unset p q; echo "[${p:-${q:-deep}}]"; q=qv; echo "[${p:-${q:-deep}}]"
    a=(zero one two three); printf "<%s>" "${a[@]:1:2}"; echo
    echo "${#a[2]} ${#a[2,3]}"
    foo=$'one\\two'; print -r "${(q+)foo}"
    ( unset x; echo before; echo ${x:?boom}; echo after ) 2>&1
    ```
    Covers P0-7, P1-2, P1-3 and fatal status/diagnostic formatting; the subshell keeps later cases runnable.

## Reproduction notes

All oracle outputs above were obtained with `env -i LC_ALL=C PATH=/usr/bin:/bin HOME=<tmp> TZ=UTC zsh -f -c '<command>'` or a temporary script file. The `/tmp/ai-agent/zsh-oracle-main-124.json` failure set (`alias_simple`, `builtin_set`, `cmd_notfound`, `glob_no_match`, `options_simple`, `quote_d1`, `read_stdin`, `readonly_sh`, `shwordsplit_opt`, `time_sh`, `trap_simple`, `ulimit_sh`, `while_read`) matches the proposed P0/P1/P2 priorities: simple dispatch wiring will clear only `read`/`getopts`/`setopt`/`trap`/`ulimit`/`time` names; alias expansion (P1-9), diagnostics (P2-1), xtrace (P0-11), read stdin state (P0-10), and shell scope/semantics remain structural.
