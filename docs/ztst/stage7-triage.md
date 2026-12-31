# Stage 7 baseline triage (W02/W03/X02-X04/Y01-Y03)

Measured on branch `feat/stage7-baseline` from `main` `09c6d42` (2026-12-31)
with a fresh Blood 0.0.26 release binary (`out/zsh-blood`, sha256
`d30974545ac0e3e9c45df90f05cc4d639f14706034c3c18178a58f0dae39da55`):

```sh
python3 tools/ztst_candidate_report.py \
  --candidate "$PWD/out/zsh-blood" \
  --cases-dir tests/ztst_cases_stage7 \
  --timeout 15 --jobs 8 \
  --json docs/ztst/candidate-report-stage7.json \
  --markdown docs/ztst/candidate-report-stage7.md
```

Full per-case results are in
[`candidate-report-stage7.json`](candidate-report-stage7.json) (and the
readable summary in [`candidate-report-stage7.md`](candidate-report-stage7.md)).

## Per-file baseline

| File | Area | Passed / total | Primary failure categories | Root cause at baseline |
| --- | --- | ---: | --- | --- |
| W02 | jobs | 0/11 | missing builtin/command=11 | missing `zsh/zpty` (`zpty_start`... undefined) |
| W03 | jobparameters | 0/3 | missing builtin/command=3 | missing `zsh/zpty` (`zpty_start`... undefined) |
| X02 | zlevi | 0/94 | timeout=94 | missing `zsh/zpty`; 88 blocks time out in suppressed carried-state `zpty_run` setup |
| X03 | zlebindkey | 0/9 | missing builtin/command=4, timeout=4, stdout mismatch=1 | missing `zsh/zpty`; X03-06 also fails the multibyte skip path (`ZTST_find_UTF8` empty, exit 1) |
| X04 | zlehighlight | 0/12 | missing builtin/command=12 | missing `zsh/zpty` (`zpty_start`... undefined) |
| Y01 | completion | 0/30 | timeout=30 | missing `zsh/zpty`; 27 blocks time out in suppressed carried-state setup |
| Y02 | compmatch | 0/58 | timeout=58 | missing `zsh/zpty`; `zpty` wait loops time out at 15s |
| Y03 | arguments | 0/97 | timeout=97 | missing `zsh/zpty`; 91 report `tst_arguments`/`zpty` command-not-found, 6 time out in suppressed setup |
| **Total** |  | **0/314** | timeout=283, missing builtin/command=30, stdout mismatch=1 | 314/314 require `zmodload zsh/zpty` |

All-category failure tags (a case can carry more than one): exit 314/314,
stdout 314/314, timeout 283/314, stderr 192/314.

## Why all 314 fail at the current baseline

1. **`zsh/zpty` is not implemented.** Every extracted stage-7 script probes
   `zmodload zsh/zpty` in its `%prep` guard. The candidate's known module list
   (`core/src/modules.blood`) has no `zpty`, and there is no `zpty` builtin, so
   the probe fails and the harness helpers (`zpty_start`/`zpty_input`/
   `zpty_line`/`zpty_stop` for W/X04, `comptestinit` for X/Y) are never
   defined.
   - W02/W03/X04 fail immediately with exit 127 and
     `command not found: zpty_start` / `zpty_input` / `zpty_line` /
     `zpty_stop`.
   - X/Y run `zb_zpty_wait`, whose body calls `zpty -r -t` and loops until its
     internal 20s limit. The reporter's 15s per-case timeout kills them first;
     122 cases (88 X02, 27 Y01, 6 Y03, 1 X03) have empty captured stderr
     because the generated carried-state block or wait redirects stderr to
     `/dev/null`.
2. **Downstream interactive layers are also still missing.** Once `zsh/zpty`
   lands, these corpora additionally exercise: `bindkey` and keymaps
   (`X03`), ZLE widgets/vi editing and `zle` builtins (`X02`),
   `region_highlight`/highlight attributes (`X04`), interactive job
   notifications and `$jobstates`/`$jobtexts`/`$jobdirs` inside the PTY child
   (`W02`/`W03`), and full compsys (`zstyle`, `complist`, `_arguments`,
   completion widgets, `compadd`/`compset` option subsets and menu state) for
   `Y01`-`Y03`.
3. **One non-zpty mismatch:** `X03zlebindkey-06` has `ZSH_TEST_LANG` empty in
   the candidate, takes the `ZTST_skip` branch, and exits 1 with no stdout
   instead of 0 (`ZTST_find_UTF8` multibyte probe mismatch).

The extracted scripts and sidecars themselves were not modified: the corpus
remains oracle-validated 314/314 and deterministic 314/314 under
`/usr/bin/zsh` 5.9.3. No extraction defect was found; all failures are
candidate-side missing features.
