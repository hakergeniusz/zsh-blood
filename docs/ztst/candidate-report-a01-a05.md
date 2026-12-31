# ztst candidate report - extracted standalone ztst cases

This report is generated from the 163 standalone scripts and
their zsh 5.9.3 `.expected.json` sidecars in the selected cases directory.
It is a differential snapshot for the candidate binary, not a run of
upstream `ztst.zsh` (the candidate cannot run that harness directly;
these are the extracted standalone cases).

- Candidate: `/var/tmp/zshblood-next-a01-a05/out/zsh-blood` -> zsh-blood 0.1.0
- Per-case timeout: 10.0s
- Total: **163**; passed: **163**; failed: **0**
- Normalization: only sandbox temp paths (`<SANDBOX>`, collapsing
  duplicate/mis-prefixed entries in the runner+mktemp path chain to one
  marker) and the candidate child-shell argv0 diagnostic prefix
  (`zsh-blood:` -> `zsh:`); stdout/stderr/exit are otherwise compared
  byte-for-byte.

## Summary by source file

| Source | Area | Total | Passed | Failed | Failure categories (primary) |
| --- | --- | ---: | ---: | ---: | --- |
| A01 | grammar | 108 | 108 | 0 | - |
| A02 | alias | 16 | 16 | 0 | - |
| A05 | execution | 39 | 39 | 0 | - |
| **Total** |  | **163** | **163** | **0** | - |

## Failures by category

No failures.

### Field mismatch counts (a case may fail several fields)

None.

## Top failures (first 0 of 0)

No failures.

