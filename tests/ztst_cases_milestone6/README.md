# Milestone 6 extracted cases (locale/emulation/startup/hardening)

178 standalone differential cases generated and validated by
`tools/milestone6_matrix.py` against zsh 5.9.3 sidecars:

- `M01locale` (135): 27 locale-sensitive expansions/printf/pattern/ANSI-C
  probes in each of `C`, `POSIX`, `C.UTF-8`, `en_US.UTF-8`, `pl_PL.UTF-8`.
- `M02emulation` (23): `emulate zsh/sh/ksh/csh`, `-R`, `-o`, `+o`, `-c`
  restore, unknown mode diagnostics, KSH_ARRAYS/SH_WORD_SPLIT and options.
- `M03startup` (12): ZDOTDIR startup ordering, `-f`/`-d`/`-n`/interactive
  login, sh/ksh emulation startup, mid-chain `unsetopt RCS`, zwc `.zshenv`.
- `M04hardening` (8): readonly `for`/`select`/prefix/`typeset` assignments,
  hidden internal `__zshb_*` state, `zsh/parameter` options introspection.

Each case has a `.sh` script and a `.expected.json` oracle sidecar with
stdout/stderr/exit/startup-log bytes. Run:

```sh
LOCPATH=/path/to/localedef/locales \
  python3 tools/milestone6_matrix.py validate --shell out/zsh-blood --timeout 10
```

`LOCPATH` is only needed on hosts lacking `pl_PL.UTF-8`/`en_US.UTF-8` system
locales; see `docs/ztst/matrix-milestone6.md` and `docs/parity.md`.
