# zsh-blood agent rules

Read `PLAN.md` and `docs/architecture.md` before editing. The **long-term
parity target is all zsh 5.9.3 features**, delivered in staged wedges. The
current 1.5-day v0.1 target is the bounded non-interactive slice in
`PLAN.md`, not all of zsh yet.

## Scope and stop condition

- v0.1 mandatory slice: `A03` (quoting), `A07` (control), core cases of `A04`
  (redirection) and `A06` (assignment), plus 80+ differential corpus scripts
  in `tests/corpus/`.
- Stretch only after the mandatory gate is green: `B03`, `C01`, `C02`,
  `C04`, `D05`, `D06`, `D08`, `D09`, `D04`.
- Deferred to later parity stages (do not start during the 1.5-day sprint):
  interactive ZLE, completion, history, job control beyond simple traps, zsh
  modules (`zpty`, `pcre`, `datetime`, ...), full sh/ksh emulation, multibyte
  locales. These remain in the final all-features parity roadmap in `PLAN.md`.
- If a test group stalls after two work windows, record it in the exclusion
  list in `docs/parity.md` and move on.

## Licence and reference boundary

- `zsh-source/` is a read-only reference and test oracle under zsh's permissive
  MIT-style licence. Do not copy GPL-only completion functions.
- The implementation was developed against zsh behaviour, documentation, and
  its test suite. Do not claim it is clean-room verified unless a separate
  audit actually establishes that.

## Verification (non-negotiable)

- Oracle first: system `/usr/bin/zsh` 5.9.3 is ground truth. Capture expected
  stdout, stderr, exit status and filesystem results before implementing.
- Never claim parity from a compile or unrelated test. Run
  `python3 tools/oracle.py --shell out/zsh-blood --quick` or the targeted case
  and quote measured pass/fail/skip counts plus the exact failing commands.
- When output differs, find the first differing token/value by inspecting both
  shells. Do not theorize for more than two attempts; extract ground truth.
- Toolchain is Blood **0.0.26** (`export PATH="$HOME/.blood/toolchains/v0.0.26:$PATH"`).
  No toolchain bumps in feature commits.
- Serialize every `blood` command with
  `flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3 env BLOOD_JOBS=1 ...`
  and set `BLOOD_CACHE_DIR=/var/cache/zstd5/zsh-blood-cache`.
  Keep persistent targets/stores under `/var/cache/zstd5/`, never `/tmp`.
  Do not run more than one Blood build at a time on this machine.
- Use `rg`/`fd`/`trash`, never `grep`/`find`/`rm`. Python through `uv` or
  `python3` for stdlib scripts. No secrets.

## File ownership for parallel work

Packages live under `core/`, `syntax/`, `expand/`, `exec/`, `app/` (see
`docs/architecture.md`).

- `tools/`, `tests/corpus/`, `docs/parity.md`: oracle/test agent.
- `syntax/src/*` (`lexer.blood`, `parser.blood`): syntax agent.
- `expand/src/*` (`expand.blood`, `arith.blood`): expansion agent.
- `exec/src/*` (`exec.blood`, `builtins.blood`): execution agent.
- `core/src/*`, `app/src/*`, `docs/architecture.md`, `package.blood`,
  `workspace.blood`: integrator only unless assigned.

Coordinate shared types through `docs/architecture.md` and `src/ast.blood`;
if you must change a shared signature, update the doc and note it in your
handoff.

## Git

- Conventional Commits with footer:
  `Assisted-by: <running harness (model)>` + blank line +
  `Co-authored-by: hakergeniusz-agent <332055881+hakergeniusz-agent@users.noreply.github.com>`.
- Work on a topic branch, never push `main`, never force-push, never merge
  your own PR. Check `git status`/`git log` yourself.
