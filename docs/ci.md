# Continuous integration

CI is defined in [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).
It is deliberately split into a required gate and a non-blocking parity
snapshot while the shell is still being implemented. Since the 2026-12-31
refresh it covers the whole workspace (including the `completion` and
`lineedit` packages), every extracted ztst corpus (mandatory, next,
A01-A05, stage 3-7), and the PTY/REPL smoke tests.

## Jobs

| Job | Blocks merge? | What it does |
| --- | --- | --- |
| `blood` | Yes | Installs pinned Blood 0.0.26, runs `blood check` and `blood test` (all seven workspace packages), builds `app.main` release to `out/zsh-blood`, builds the standalone `lineedit` demo binary, uploads both as artifacts. |
| `oracle` | Yes | Installs zsh + Python, fetches the pinned zsh source tree for the ztst harness, then validates every harness against real zsh: the reporter self-test, the quick and full differential corpus self-checks, `tools/check.sh`, and all eight extracted-corpus matrix self-checks (mandatory, next, A01-A05, stage 3, 4, 5, 6, 7). |
| `parity` | No | Downloads the candidate binary and the lineedit demo, runs the five PTY/REPL smoke tests, the full differential corpus, the A03 ztst smoke, the extracted-case candidate reports (mandatory/next/A01-A05) and the stage 3-6 candidate validations. Every candidate command is `continue-on-error: true`; JSON reports, PTY logs and a step summary record the measured numbers. |

The required gate is therefore **Blood build/tests plus the full oracle
harness self-check against real zsh** (differential corpus + every extracted
ztst corpus). Candidate-shell parity is recorded, never required red, until
`docs/parity.md` shows the locked slice is green. Do not add the `parity`
check as a required status check before then.

The workflow also sets:

- `concurrency` cancellation per branch/PR ref,
- top-level `permissions: contents: read` (no secrets are used),
- `timeout-minutes` on every job (30/45/45),
- `BLOOD_JOBS=2` for predictable CI memory use.

## Blood toolchain pin

Blood is installed from the official
[`anomalyco/blood` v0.0.26 release](https://github.com/anomalyco/blood/releases/tag/v0.0.26),
never `latest`.

- Asset: `blood-0.0.26-linux-x86_64.tar.gz`
- SHA-256: `48d8559540831112ae35d5699db990eec5176566eee8e3ac29505fd34e62c1e6`
- The release also ships `SHA256SUMS.txt`. The install step verifies the
  tarball against that file **and** against the hash pinned in the workflow,
  then extracts it into `~/.blood/toolchains/v0.0.26`.
- The archive has no top-level directory: `blood`, `blood-dev` and
  `std-store/` are at its root, so it is extracted directly into the version
  prefix. This matches the local layout under
  `~/.blood/toolchains/v0.0.26`.
- `BLOOD_TOOLCHAIN=local` prevents any interactive toolchain switch/download in
  CI; the installed binary is already the version pinned in
  `workspace.blood`.

Blood 0.0.26 lowers to LLVM IR and drives `clang` for IR-to-object and
`ld.lld` for the final link (observed from the real build). The `blood` job
therefore installs `build-essential`, `clang` and `lld` with apt even though
the hosted image already contains a recent clang.

### Standalone lineedit demo

The `lineedit` PTY smoke test needs a standalone `lineedit` binary, but Blood
0.0.26 refuses `blood build lineedit.main` inside the workspace:

```text
[check] rejected service_wiring: a non-root package's `main` cannot carry
`needs` as a binary entry (lineedit.main)
```

The `blood` job therefore mirrors the standalone-copy flow measured in
[`lineedit/README.md`](../lineedit/README.md): copy `lineedit/package.blood`,
`lineedit/src`, `completion/package.blood` and `completion/src` into a scratch
workspace with a generated `workspace.blood` (toolchain from `BLOOD_VERSION`),
build `lineedit.main` there, and upload the binary as
`lineedit-demo-linux-x86_64` for the `parity` job.

### Caching

Two caches are used:

1. `~/.blood/toolchains/v0.0.26`, keyed by version + pinned SHA-256. On a hit
   the download and extraction are skipped.
2. `BLOOD_CACHE_DIR=$HOME/.cache/blood` (Blood's default cache root, which is
   `/home/runner/.cache/blood` on the hosted runner: objects, workspace
   database and package cache), keyed by `workspace.blood` and all
   `**/package.blood` manifests, with a versioned restore prefix. The path is
   exported from `$HOME` via `GITHUB_ENV` rather than hardcoded. The
   standalone lineedit demo build reuses the same toolchain and cache.

`check`/`test`/`build` do not currently create a project-local `.blood/` store
in this repository (the entry in `.gitignore` is defensive). If a future
Blood version does create one, add that path to the `blood` job cache.

### Bumping Blood

Blood is not a Dependabot ecosystem. To bump:

1. Read the new release notes and `SHA256SUMS.txt`.
2. Update `BLOOD_VERSION`, `BLOOD_SHA256` and the toolchain cache `key` in
   `.github/workflows/ci.yml` (the standalone demo workspace picks the version
   up from `BLOOD_VERSION` automatically).
3. Keep `workspace.blood` `toolchain:` in sync (toolchain bumps are separate
   source changes per `AGENTS.md`; update CI in the same PR as the bump).
4. Re-run the local checks below and confirm the `blood` job on the PR.

## zsh oracle and ztst harness

The `oracle` job installs the distro zsh with apt and uses `/usr/bin/zsh` as
both candidate and oracle for every self-check. It also gates on
`zmodload zsh/zpty` (the stage-7 corpus drives its PTY children through
zsh's own `zpty` module) so a runner image that ever drops the module fails
loudly instead of producing 314 cryptic case errors.

```sh
python3 tools/ztst_candidate_report.py --self-test
python3 tools/oracle.py --shell /usr/bin/zsh --oracle /usr/bin/zsh --quick
tools/check.sh /usr/bin/zsh
python3 tools/oracle.py --shell /usr/bin/zsh --oracle /usr/bin/zsh \
  --json reports/selfcheck-full.json
```

`tools/check.sh` also runs `tools/ztst.py`, which needs zsh's upstream
`Test/` directory. That tree is not vendored, so the workflow downloads the
pinned zsh 5.9.3 source tarball:

- URL: `https://www.zsh.org/pub/zsh-5.9.3.tar.xz` with a SourceForge mirror
  fallback,
- SHA-256: `460a07591097aab196da8befad6941e9495bd8412d1470e2fc3fac6b74d40c26`,
- extracted under `$RUNNER_TEMP/zsh-source/zsh-5.9.3`, with
  `ZSH_SOURCE_DIR` exported for later steps.

### Extracted-corpus harness self-checks

Every committed sidecar must reproduce under `/usr/bin/zsh` before the
`parity` job quotes candidate numbers measured against it. The `oracle` job
runs all eight matrix validators (JSON reports land in `reports/`):

```sh
python3 tools/ztst_matrix.py           validate --shell /usr/bin/zsh --json reports/oracle-ztst-mandatory.json
python3 tools/ztst_matrix_next.py      validate --shell /usr/bin/zsh --json reports/oracle-ztst-next.json
python3 tools/ztst_matrix_a01_a05.py   validate --shell /usr/bin/zsh --json reports/oracle-ztst-a01-a05.json
python3 tools/ztst_matrix_stage3.py    validate --shell /usr/bin/zsh --json reports/oracle-ztst-stage3.json
python3 tools/ztst_matrix_stage4.py    validate --shell /usr/bin/zsh --json reports/oracle-ztst-stage4.json
python3 tools/ztst_matrix_stage5.py    validate --shell /usr/bin/zsh --json reports/oracle-ztst-stage5.json
python3 tools/ztst_matrix_stage6.py    validate --shell /usr/bin/zsh --json reports/oracle-ztst-stage6.json
python3 tools/ztst_matrix_stage7.py    validate --shell /usr/bin/zsh --json reports/oracle-ztst-stage7.json
```

Stage 7 is the heavy one (314 PTY cases, each started twice for
determinism): ~4 min on this dev host, and the reason the `oracle` job has a
45-minute budget.

## Candidate parity snapshot (non-blocking)

The `parity` job runs the candidate binary through the same harnesses plus
the PTY/REPL smoke tests. All candidate steps are `continue-on-error`.

PTY/REPL smoke tests (real terminal sessions via Python `pty`; fonts and
display servers are not needed):

```sh
timeout 180 python3 app/tests/pty_smoke.py out/zsh-blood            # PTY SMOKE OK
timeout 180 python3 app/tests/pty_completion.py out/zsh-blood       # PTY COMPLETION OK
timeout 180 python3 app/tests/pty_job_control.py out/zsh-blood      # pty_job_control: OK
timeout 180 python3 app/tests/pty_job_control_polish.py out/zsh-blood  # PTY JOB CONTROL POLISH OK
timeout 180 python3 lineedit/tests/pty_smoke.py out/lineedit-demo   # PTY SMOKE OK
```

Extracted-case candidate reports and stage validations:

```sh
python3 tools/ztst_candidate_report.py --candidate out/zsh-blood --timeout 2
python3 tools/ztst_candidate_report.py --candidate out/zsh-blood \
  --cases-dir tests/ztst_cases_next --timeout 2
python3 tools/ztst_candidate_report.py --candidate out/zsh-blood \
  --cases-dir tests/ztst_cases_a01_a05 --timeout 10
python3 tools/ztst_matrix_stage3.py validate --shell out/zsh-blood --timeout 10
python3 tools/ztst_matrix_stage4.py validate --shell out/zsh-blood --timeout 10
python3 tools/ztst_matrix_stage5.py validate --shell out/zsh-blood --timeout 10
python3 tools/ztst_matrix_stage6.py validate --shell out/zsh-blood --timeout 5
```

**Stage 7 candidate parity is deliberately not run in CI.** The 314-case
interactive corpus is heavy (PTY per case, determinism repeat). Its baseline
is now recorded: **0/314** candidate pass on `main` `09c6d42` at timeout 15
with `--jobs 8`, all blocked by the missing `zsh/zpty` module (see
`docs/parity.md`, `docs/ztst/stage7-triage.md`, and
`docs/ztst/candidate-report-stage7.{json,md}`). Run it manually when
measuring stage-7 parity:

```sh
python3 tools/ztst_candidate_report.py --candidate "$PWD/out/zsh-blood" \
  --cases-dir tests/ztst_cases_stage7 --timeout 15 --jobs 8
python3 tools/ztst_matrix_stage7.py validate --shell "$PWD/out/zsh-blood"
```

`tools/ztst_candidate_report.py` maps the stage-7 `W02`/`W03`/`X02`-`X04`/
`Y01`-`Y03` sources and supports `--jobs` for bounded parallel runs; each case
still runs in its own sandbox and process group.

## Artifacts

- `zsh-blood-linux-x86_64`: the release binary from the `blood` job (14 days).
- `lineedit-demo-linux-x86_64`: the standalone lineedit demo binary from the
  `blood` job (14 days).
- `oracle-selfcheck-reports`: zsh-vs-zsh JSON reports - differential corpus
  plus all eight extracted-corpus matrix validations (14 days).
- `parity-reports`: candidate oracle/ztst/reports JSON, stage validation
  JSON and PTY logs (30 days).

## Running the same checks locally

With the pinned toolchain on `PATH` (see `README.md`):

```sh
export PATH="$HOME/.blood/toolchains/v0.0.26:$PATH"
export BLOOD_CACHE_DIR=/mnt/remote-cache/blood-cache   # host convention
export ZSH_SOURCE_DIR=/path/to/zsh-5.9.3                  # for ztst

blood check
blood test
blood build app.main --release -o out/zsh-blood

python3 tools/oracle.py --shell /usr/bin/zsh --oracle /usr/bin/zsh --quick
tools/check.sh /usr/bin/zsh
python3 tools/oracle.py --shell /usr/bin/zsh --oracle /usr/bin/zsh \
  --json selfcheck-full.json
```

A `Makefile` wraps the common commands:

```sh
make check       # blood check
make test        # blood test
make build       # release build to out/zsh-blood
make oracle      # quick differential corpus (CANDIDATE/REFERENCE overridable)
make oracle-full # full differential corpus (CANDIDATE/REFERENCE overridable)
make ztst        # A03 ztst smoke (ZTST_FILES overridable)
make selfcheck   # required oracle gate against /usr/bin/zsh
make check-sh    # tools/check.sh against $(ZSH)
make parity      # non-blocking candidate JSON reports under reports/
make clean       # remove out/ and reports/
```

On the shared development host, serialize every Blood command with the
`flock` wrapper from `AGENTS.md` and use `BLOOD_JOBS=1`; CI uses
`BLOOD_JOBS=2` on a dedicated runner. The standalone lineedit demo build
follows the same rule (see [`lineedit/README.md`](../lineedit/README.md)).

## Verification recorded when this workflow was added

Measured on 2026-12-30 in the `/var/tmp/zshblood-ci` worktree:

- `blood check`: `ok: check`.
- `blood test` at branch base `83a3e33`: 99/99 passed.
- `blood build app.main --release -o out/zsh-blood`: success, 192 KB PIE.
- Oracle self-check `--quick`: 24/24 passed (1 excluded).
- Full oracle self-check: 137/137 passed (2 excluded), exit 0.
- `tools/check.sh /usr/bin/zsh`: oracle 24/24 plus A03 ztst 11/11, exit 0.
- Candidate parity at `83a3e33`: 0/137 passed, 137 failed (135 gate
  failures); candidate A03 ztst classified as error because the in-progress
  shell does not yet accept the harness's `+Z` argument. This is why `parity`
  is non-blocking.
- The Blood install script was exercised both ways: a cache-miss path using
  the real release bytes (checksum verified, extracted, `--version` OK) and a
  cache-hit path. The exact zsh-source fetch block and the parity summary
  heredoc were also executed outside GitHub Actions.
- Static validation: `python3 -c "import yaml"` parse of both YAML files and
  `actionlint` 1.7.12 with no findings.

Branch drift note: while this work was in progress, local `main` advanced
from `83a3e33` to `b862d35` (exec engine and `exec_tests.blood`). On
`b862d35`, `blood check` is clean, `blood test` reports 111/111 passed, and
the release build succeeds (627 KB). The `feat/ci` branch was intentionally
left containing only the CI-file changes; rebase or merge current `main`
before opening the PR so the GitHub merge ref exercises the newer code.

## Verification recorded for the 2026-12-31 refresh

Measured on this host (zsh 5.9.3 at `/usr/bin/zsh`, Python 3.14.10, Blood
0.0.26, `nice -n 19 ionice -c 3`) in the `/var/tmp/zshblood-ci-refresh`
worktree at `main` `1ebf798`:

- All eight extracted-corpus harness self-checks pass zsh-vs-zsh (exit 0):
  mandatory 3.0 s, next 6.5 s, A01-A05 16.7 s, stage 3 21.5 s, stage 4
  13.1 s, stage 5 0.6 s, stage 6 24.9 s, stage 7 235.3 s (~5.4 min total;
  the `oracle` job budget is 45 min for hosted-runner headroom).
- `zmodload zsh/zpty` verified against the distro zsh (the stage-7 gate in
  the `oracle` job).
- `blood build lineedit.main` from the workspace root is refused by Blood
  0.0.26 (quoted error above); the standalone-copy flow from
  `lineedit/README.md` builds `out/lineedit-demo` (368 KB ELF PIE) and
  `lineedit/tests/pty_smoke.py` prints `PTY SMOKE OK` (exit 0) against it.
  The exact CI step script (heredoc workspace generation included) was
  extracted from the workflow YAML and executed successfully.
- The parity summary heredoc was executed with synthetic reports matching
  the real tool JSON schemas, and with missing reports / missing PTY
  markers: it renders totals and degrades gracefully in both cases.
- Static validation: `yaml.safe_load` parse of `.github/workflows/ci.yml`
  (pyyaml 6.0.5), `bash -n` on all 40 run blocks, `git diff --check`, and
  an existence check of every script/tool/corpus path referenced by the
  workflow.
- The app PTY test commands are quoted from `docs/parity.md`, measured
  passing at `main` `1a51237`; the tree is identical since (`1a51237..1ebf798`
  is docs-only), so no new candidate build was run for this CI-only change.
- GitHub-side state verified read-only: the `CI` workflow is active on
  `hakergeniusz/zsh-blood` with 22 historical runs (latest `success` on
  `main`), which is why the README badge is accurate.

## Remaining uncertainty

- The workflow was validated with `pyyaml`, `bash -n`, direct execution of
  every new/changed shell block and the underlying commands locally, but it
  has **not** run on a real GitHub-hosted runner: pushing was explicitly out
  of scope. The first PR run is the first true end-to-end run of the new
  steps.
- `ubuntu-latest` mapped to Ubuntu 26.04 when this file was written (runner
  image metadata, 2026-12-30), with clang 20/21/22 and Python 3.14
  preinstalled. GitHub can move the `latest` label; pin `ubuntu-26.04` in
  the three jobs if exact reproducibility matters more than image updates.
- Asset names and checksum behavior were confirmed for Blood 0.0.26 only.
- Hosted-runner wall time for the new steps is unmeasured; the local
  zsh-vs-zsh totals (~6 min) and the 45-minute budgets leave wide margins,
  but the first PR run should be watched.