# zsh-blood

A bounded, clean-room zsh 5.9.3-compatible shell written in Blood.

v0.1 targets non-interactive script execution for the core language subset
described in [PLAN.md](PLAN.md): grammar, quoting, redirections, assignments,
pipelines, control flow, functions, parameter/arithmetic/command/brace
expansion, basic arrays/globbing, and core builtins with byte-identical stdout,
stderr, exit status and filesystem side effects versus system `zsh 5.9.3`.

`zsh-source/` is a pinned reference checkout used only as specification and
test oracle. See [NOTICE](NOTICE) and [LICENSE](LICENSE).

## Build and test

```sh
export PATH="$HOME/.blood/toolchains/v0.0.26:$PATH"
export BLOOD_CACHE_DIR=/var/cache/zstd5/zsh-blood-cache
blood check
blood build zshblood --release -o out/zsh-blood
python3 tools/oracle.py --shell out/zsh-blood --quick
```

All Blood commands on shared machines must be serialized and run low priority:

```sh
flock /tmp/opencode/zsh-blood-build.lock nice -n 19 ionice -c 3 env BLOOD_JOBS=1 blood check
```

## Usage

```sh
out/zsh-blood -c 'echo hello'
out/zsh-blood script.zsh arg1 arg2
```
