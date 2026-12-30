# Continuous integration

CI is defined in [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).
It is deliberately split into a required gate and a non-blocking parity
snapshot while the shell is still being implemented.

## Jobs

| Job | Blocks merge? | What it does |
| --- | --- | --- |
| `blood` | Yes | Installs pinned Blood 0.0.26, runs `blood check` and `blood test`, builds `app.main` release to `out/zsh-blood`, uploads the binary artifact. |
| `oracle` | Yes | Installs zsh + Python, fetches the pinned zsh source tree for the ztst harness, and validates the test harness against real zsh. |
| `parity` | No | Downloads the candidate binary and runs the full differential corpus plus the A03 ztst smoke against it. Every candidate command is `continue-on-error: true`; JSON reports and a step summary record the measured pass count. |

The required gate is therefore **Blood build/tests plus the oracle harness
self-check against real zsh**. Candidate-shell parity is recorded, never
required red, until `docs/parity.md` shows the locked slice is green. Do not add
the `parity` check as a required status check before then.

The workflow also sets:

- `concurrency` cancellation per branch/PR ref,
- top-level `permissions: contents: read` (no secrets are used),
- `timeout-minutes` on every job (30/15/20),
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

### Caching

Two caches are used:

1. `~/.blood/toolchains/v0.0.26`, keyed by version + pinned SHA-256. On a hit
   the download and extraction are skipped.
2. `BLOOD_CACHE_DIR=$HOME/.cache/blood` (Blood's default cache root, which is
   `/home/runner/.cache/blood` on the hosted runner: objects, workspace
   database and package cache), keyed by `workspace.blood` and all
   `**/package.blood` manifests, with a versioned restore prefix. The path is
   exported from `$HOME` via `GITHUB_ENV` rather than hardcoded.

`check`/`test`/`build` do not currently create a project-local `.blood/` store
in this repository (the entry in `.gitignore` is defensive). If a future
Blood version does create one, add that path to the `blood` job cache.

### Bumping Blood

Blood is not a Dependabot ecosystem. To bump:

1. Read the new release notes and `SHA256SUMS.txt`.
2. Update `BLOOD_VERSION`, `BLOOD_SHA256` and the toolchain cache `key` in
   `.github/workflows/ci.yml`.
3. Keep `workspace.blood` `toolchain:` in sync (toolchain bumps are separate
   source changes per `AGENTS.md`; update CI in the same PR as the bump).
4. Re-run the local checks below and confirm the `blood` job on the PR.

## zsh oracle and ztst harness

The `oracle` job installs the distro zsh with apt and uses `/usr/bin/zsh` as
both candidate and oracle for the self-check:

```sh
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

The full 137-case zsh-vs-zsh self-check takes only a few seconds, so it is
part of the required `oracle` job.

## Artifacts

- `zsh-blood-linux-x86_64`: the release binary from the `blood` job (14 days).
- `oracle-selfcheck-reports`: full zsh-vs-zsh JSON report (14 days).
- `parity-reports`: candidate oracle and ztst JSON plus logs (30 days).

## Running the same checks locally

With the pinned toolchain on `PATH` (see `README.md`):

```sh
export PATH="$HOME/.blood/toolchains/v0.0.26:$PATH"
export BLOOD_CACHE_DIR=/var/cache/zstd5/zsh-blood-cache   # host convention
export ZSH_SOURCE_DIR=/path/to/zsh-5.9.3                  # for ztst

blood check
blood test
blood build app.main --release -o out/zsh-blood

python3 tools/oracle.py --shell /usr/bin/zsh --oracle /usr/bin/zsh --quick
tools/check.sh /usr/bin/zsh
python3 tools/oracle.py --shell /usr/bin/zsh --oracle /usr/bin/zsh \
  --json selfcheck-full.json
```

A `Makefile` wraps the same commands:

```sh
make check       # blood check
make test        # blood test
make build       # release build to out/zsh-blood
make oracle      # quick differential corpus (CANDIDATE/REFERENCE overridable)
make ztst        # A03 ztst smoke (ZTST_FILES overridable)
make selfcheck   # required oracle gate against /usr/bin/zsh
make parity      # non-blocking candidate JSON reports under reports/
make clean       # remove out/ and reports/
```

On the shared development host, serialize every Blood command with the
`flock` wrapper from `AGENTS.md` and use `BLOOD_JOBS=1`; CI uses
`BLOOD_JOBS=2` on a dedicated runner.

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

## Remaining uncertainty

- The workflow was validated with `actionlint` and by executing every
  embedded shell block and underlying command locally, but it has **not**
  run on a real GitHub-hosted runner: this worktree has no git remote and
  pushing was explicitly out of scope. The first PR run is the first true
  end-to-end run.
- `ubuntu-latest` mapped to Ubuntu 26.04 when this file was written (runner
  image metadata, 2026-12-30), with clang 20/21/22 and Python 3.14
  preinstalled. GitHub can move the `latest` label; pin `ubuntu-26.04` in
  the three jobs if exact reproducibility matters more than image updates.
- Asset names and checksum behavior were confirmed for Blood 0.0.26 only.
