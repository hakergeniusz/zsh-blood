# ztst candidate report - extracted standalone ztst cases

This report is generated from the 314 standalone scripts and
their zsh 5.9.3 `.expected.json` sidecars in the selected cases directory.
It is a differential snapshot for the candidate binary, not a run of
upstream `ztst.zsh` (the candidate cannot run that harness directly;
these are the extracted standalone cases).

- Candidate: `/var/tmp/zshblood-stage7-baseline/out/zsh-blood` -> zsh-blood 0.1.0
- Per-case timeout: 15.0s
- Total: **314**; passed: **0**; failed: **314**
- Normalization: only sandbox temp paths (`<SANDBOX>`, collapsing
  duplicate/mis-prefixed entries in the runner+mktemp path chain to one
  marker) and the candidate child-shell argv0 diagnostic prefix
  (`zsh-blood:` -> `zsh:`); stdout/stderr/exit are otherwise compared
  byte-for-byte.

## Summary by source file

| Source | Area | Total | Passed | Failed | Failure categories (primary) |
| --- | --- | ---: | ---: | ---: | --- |
| W02 | jobs | 11 | 0 | 11 | missing builtin/command=11 |
| W03 | jobparameters | 3 | 0 | 3 | missing builtin/command=3 |
| X02 | zlevi | 94 | 0 | 94 | timeout=94 |
| X03 | zlebindkey | 9 | 0 | 9 | missing builtin/command=4, timeout=4, stdout mismatch=1 |
| X04 | zlehighlight | 12 | 0 | 12 | missing builtin/command=12 |
| Y01 | completion | 30 | 0 | 30 | timeout=30 |
| Y02 | compmatch | 58 | 0 | 58 | timeout=58 |
| Y03 | arguments | 97 | 0 | 97 | timeout=97 |
| **Total** |  | **314** | **0** | **314** | timeout=283, missing builtin/command=30, stdout mismatch=1 |

## Failures by category

| Category | Count | W02 | W03 | X02 | X03 | X04 | Y01 | Y02 | Y03 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| timeout | 283 | 0 | 0 | 94 | 4 | 0 | 30 | 58 | 97 |
| missing builtin/command | 30 | 11 | 3 | 0 | 4 | 12 | 0 | 0 | 0 |
| stdout mismatch | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |

### Field mismatch counts (a case may fail several fields)

| Field | Count |
| --- | ---: |
| exit | 314 |
| stdout | 314 |
| timeout | 283 |
| stderr | 192 |

## Top failures (first 20 of 314)

### timeout (283)

| Case | Source | Description | Detail |
| --- | --- | --- | --- |
| `X02zlevi-01-change-last-character-in-buffer` | X02 | change last character in buffer | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: good\nCURSOR: 4\n' actual=''; stderr expected='' actual='(eval):105: command not found: zpty\n(eval):107: command not found: zpty\n' |
| `X02zlevi-02-change-forward-to-matching-bracket` | X02 | change forward to matching bracket | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: chg\nCURSOR: 3\n' actual=''; stderr expected='' actual='(eval):105: command not found: zpty\n(eval):107: command not found: zpty\n' |
| `X02zlevi-03-delete-backwards-to-matching-bracket` | X02 | delete backwards to matching bracket | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: s\nCURSOR: 0\n' actual=''; stderr expected='' actual='(eval):105: command not found: zpty\n(eval):107: command not found: zpty\n' |
| `X02zlevi-04-delete-empty-line` | X02 | delete empty line | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: one\nCURSOR: 0\n' actual=''; stderr expected='' actual='(eval):105: command not found: zpty\n(eval):107: command not found: zpty\n' |
| `X02zlevi-05-yank-and-paste-blank-line` | X02 | yank and paste blank line | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: 1\n2\n3\nCURSOR: 5\n' actual=''; stderr expected='' actual='(eval):105: command not found: zpty\n(eval):107: command not found: zpty\n' |
| `X02zlevi-06-swap-case-on-a-blank-line` | X02 | swap case on a blank line | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: i\n\nCURSOR: 2\n' actual=''; stderr expected='' actual='(eval):80: command not found: zpty\n' |
| `X02zlevi-07-replace-character-when-at-end-of-buffer-or` | X02 | replace character when at end of buffer or newline | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: ok\nwxrd\ne\nCURSOR: 9\n' actual='' |
| `X02zlevi-08-replace-acts-like-insert-at-newline` | X02 | replace acts like insert at newline | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: oreplace\ntwo\nCURSOR: 8\n' actual='' |
| `X02zlevi-09-join-lines-with-line-count` | X02 | join lines with line count | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: one two three\n four\nCURSOR: 7\n' actual='' |
| `X02zlevi-10-join-more-lines-than-possible` | X02 | join more lines than possible | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: one two\nCURSOR: 3\n' actual='' |
| `X02zlevi-11-don-t-indent-blank-lines` | X02 | don't indent blank lines | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: \tif\n\n\tfi\nCURSOR: 1\n' actual='' |
| `X02zlevi-12-additional-indentation` | X02 | additional indentation | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: \t\ti\nCURSOR: 2\n' actual='' |
| `X02zlevi-13-indent-with-one-character-on-final-line` | X02 | indent with one character on final line | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: \tone\n\tx\nCURSOR: 1\n' actual='' |
| `X02zlevi-14-yank-left-moves-the-cursor` | X02 | yank left moves the cursor | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: one two\nCURSOR: 4\n' actual='' |
| `X02zlevi-15-yank-right-leaves-the-cursor` | X02 | yank right leaves the cursor | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: one two\nCURSOR: 0\n' actual='' |
| `X02zlevi-16-yank-up-line-moves-cursor-up-but-not-to-bu` | X02 | yank up line moves cursor up but not to buffer start | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: short\nand longer\nCURSOR: 4\n' actual='' |
| `X02zlevi-17-yank-down-line-leaves-the-cursor` | X02 | yank down line leaves the cursor | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: one\ntwo\nCURSOR: 2\n' actual='' |
| `X02zlevi-18-yank-up-clears-lastcol` | X02 | yank up clears lastcol | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: long\n  s\nlong\nCURSOR: 2\n' actual='' |
| `X02zlevi-19-yank-up-honours-lastcol` | X02 | yank up honours lastcol | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: long\ns\nCURSOR: 2\n' actual='' |
| `X02zlevi-20-delete-up-clears-lastcol` | X02 | delete up clears lastcol | timed out after 15.0s; exit expected=0 actual=-9; stdout expected='BUFFER: long\nlong\nCURSOR: 0\n' actual='' |
| ... |  | (263 more in JSON) |  |

### missing builtin/command (30)

| Case | Source | Description | Detail |
| --- | --- | --- | --- |
| `W02jobs-01-job-notification-with-no-long-list-jobs` | W02 | job notification with no_long_list_jobs | exit expected=0 actual=127; stdout expected='[1] 4189890\n[1]  + done       :\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_input\n(eval):5: command not found: zpty_stop\n' |
| `W02jobs-02-job-notification-with-long-list-jobs` | W02 | job notification with long_list_jobs | exit expected=0 actual=127; stdout expected='[1] 4189912\n[1]  + 4189912 done       :\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_input\n(eval):5: command not found: zpty_stop\n' |
| `W02jobs-03-running-job-with-no-hup-no-check-jobs` | W02 | running job with no_hup + no_check_jobs | exit expected=0 actual=127; stdout expected='[1] 4189932\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_stop\n' |
| `W02jobs-04-running-job-with-no-check-jobs` | W02 | running job with no_check_jobs | exit expected=0 actual=127; stdout expected='[1] 4190691\nzsh: warning: 1 jobs SIGHUPed\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_stop\n' |
| `W02jobs-05-running-job-with-check-jobs-no-check-runni` | W02 | running job with check_jobs + no_check_running_jobs | exit expected=0 actual=127; stdout expected='[1] 4191141\nzsh: warning: 1 jobs SIGHUPed\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_stop\n' |
| `W02jobs-06-running-job-with-check-jobs-check-running` | W02 | running job with check_jobs + check_running_jobs | exit expected=0 actual=127; stdout expected='[1] 4191425\nzsh: you have running jobs.\nzsh: warning: 1 jobs SIGHUPed\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_stop\n' |
| `W02jobs-07-jobs-misc-with-multiple-running-jobs` | W02 | `jobs` (misc.) with multiple running jobs | exit expected=0 actual=127; stdout expected='[1] 4191607\n[2] 4191608\n[3] 4191609\n[1]    running    sleep 5\n[2]  - running    sleep 4\n[3]  + running    sleep 3\nzsh: warning: 3 jobs SIGHUPed\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_stop\n' |
| `W02jobs-08-jobs-l-and-jobs-p-with-running-job` | W02 | `jobs -l` and `jobs -p` with running job | exit expected=0 actual=127; stdout expected='[1] 4191949\n[1]  + 4191949 running    sleep 3\n[1]  + 4191949 running    sleep 3\nzsh: warning: 1 jobs SIGHUPed\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_input\n(eval):5: command not found: zpty_sto |
| `W02jobs-09-jobs-d-with-running-job` | W02 | `jobs -d` with running job | exit expected=0 actual=127; stdout expected='[1] 4192114\n[1]  + running    sleep 3\n(pwd : <SANDBOX>/zb-tree/Test)\nzsh: warning: 1 jobs SIGHUPed\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_stop\n' |
| `W02jobs-10-jobs-r-and-jobs-s-with-running-job` | W02 | `jobs -r` and `jobs -s` with running job | exit expected=0 actual=127; stdout expected='[1] 4192310\n[1]  + running    sleep 3\n[1]  + running    sleep 3\n-\nzsh: warning: 1 jobs SIGHUPed\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_input\n(eval):5: command not found: zpty_input\n(eval):6: |
| `W02jobs-11-various-kill-signals-with-multiple-running` | W02 | various `kill` signals with multiple running jobs | exit expected=0 actual=127; stdout expected='[1] 4192322\n[2] 4192323\n[3] 4192324\n[4] 4192326\n[4]  + terminated  sleep 7\n[3]  + hangup     sleep 8\n[2]  + interrupt  sleep 9\n[1]  + killed     sleep 10\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_line\n(eval):4: command not found: zp |
| `W03jobparameters-01-jobstate-for-running-job-in-main-shell-and` | W03 | $jobstate for running job in main shell and subshell | exit expected=0 actual=127; stdout expected='[1] 4192344\nrunning:+:4192344=running\nrunning:+:4192344=running\nzsh: warning: 1 jobs SIGHUPed\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_input\n(eval):5: command not found: zpty_input\n(eval):6: co |
| `W03jobparameters-02-jobstate-shows-one-job-started-in-main-she` | W03 | $jobstate shows one job started in main shell or one started in subshell | exit expected=0 actual=127; stdout expected='[1] 4192538\nmain\nrunning:+:4192538=running\nsub\nrunning::4192541=running\nzsh: warning: 1 jobs SIGHUPed\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_input\n(eval):5: command not found: zpty_input\n(e |
| `W03jobparameters-03-jobstate-shows-no-job-started-in-main-shel` | W03 | $jobstate shows no job started in main shell but one started in subshell | exit expected=0 actual=127; stdout expected='main\nsub\nrunning::4192721=running\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_input\n(eval):5: command not found: zpty_stop\n' |
| `X03zlebindkey-03-bindkey-output` | X03 | bindkey output | exit expected=0 actual=127; stdout expected='"^Xy" "bar"\n"^Xy" undefined-key\n' actual=''; stderr expected='' actual='(eval):1: command not found: bindkey\n(eval):2: command not found: bindkey\n(eval):3: command not found: bindkey\n(eval):4: command not found: bindkey\n' |
| `X03zlebindkey-04-creating-keymaps-from-existing-keymaps` | X03 | creating keymaps from existing keymaps | exit expected=0 actual=127; stdout expected='"^Xy" "foo"\n"^Xy" "bar"\n"^Xy" "foo"\n"^Xy" "bar"\n"^Xy" "foo"\n' actual=''; stderr expected='' actual='(eval):1: command not found: bindkey\n(eval):2: command not found: bindkey\n(eval):3: command not found: bindkey\n(eval):4: command not found: bindkey\n(eval):5: command not found: bindkey\n(eval):6: command not found: bindkey\n(eval):7: command not  |
| `X03zlebindkey-05-deleting-keymaps` | X03 | deleting keymaps | exit expected=0 actual=127; stdout expected='.safe\ncommand\nemacs\nisearch\nmain\ntestmap\nvicmd\nviins\nviopp\nvisual\nDeleted...\n.safe\ncommand\nemacs\nisearch\nmain\nvicmd\nviins\nviopp\nvisual\n' actual='Deleted...\n'; stderr expected='' actual='(eval):1: command not found: bindkey\n(eval):2: command not found: bindkey\n(eval):4: command not found: bindkey\n' |
| `X03zlebindkey-09-delete-all-keymaps-after-expanding-keymapn` | X03 | delete all keymaps after expanding keymapnamtab | exit expected=0 actual=127; stdout expected='.safe\ncommand\nemacs\nisearch\nmain\nvicmd\nviins\nviopp\nvisual\n' actual=''; stderr expected='' actual='(eval):1: command not found: bindkey\n(eval):2: command not found: bindkey\n(eval):2: command not found: bindkey\n(eval):2: command not found: bindkey\n(eval):2: command not found: bindkey\n(eval):2: command not found: bindkey\n(eval):3: command no |
| `X04zlehighlight-01-region-highlight-standout-overlapping-on-o` | X04 | region highlight - standout overlapping on other region_highlight entry | exit expected=0 actual=127; stdout expected='0m27m24mtr7mu27me word2 word3\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_input\n(eval):5: command not found: zpty_input\n(eval):6: command not found: zpty_enable_zle\n(eval):7: command not found: zpty |
| `X04zlehighlight-02-basic-region-highlight-with-8-colors` | X04 | basic region_highlight with 8 colors | exit expected=0 actual=127; stdout expected='0m27m24mCDE\|32\|trueCDE\|39\|\n' actual=''; stderr expected='' actual='(eval):1: command not found: zpty_start\n(eval):2: command not found: zpty_input\n(eval):3: command not found: zpty_input\n(eval):4: command not found: zpty_input\n(eval):5: command not found: zpty_enable_zle\n(eval):6: command not found: zpty_input\n(eval):7: command not found: zpt |
| ... |  | (10 more in JSON) |  |

### stdout mismatch (1)

| Case | Source | Description | Detail |
| --- | --- | --- | --- |
| `X03zlebindkey-06-in-multibyte-mode-all-bytes-with-bit-7-set` | X03 | in multibyte mode all bytes with bit 7 set start self-insert | exit expected=0 actual=1; stdout expected='"\\M-^@"-"\\M-^?" self-insert\n' actual='' |

