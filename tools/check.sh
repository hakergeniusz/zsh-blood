#!/usr/bin/env bash
# One-command local gate for the zsh-blood test harness.
#
#   tools/check.sh                 # gate against out/zsh-blood
#   tools/check.sh /usr/bin/zsh    # harness self-check with system zsh
#
# Runs (1) the quick deterministic differential corpus subset and
# (2) the A03 quoting ztst smoke test through zsh's own Test harness.
# Full gates:
#   python3 tools/oracle.py --shell out/zsh-blood --json oracle.json
#   python3 tools/ztst.py --candidate "$PWD/out/zsh-blood" \
#       --files A03,A04,A06,A07 --json ztst.json
set -u

cd "$(dirname "$0")/.." || exit 2

CANDIDATE="${1:-${CANDIDATE:-out/zsh-blood}}"
if [[ "$CANDIDATE" != /* ]]; then
  CANDIDATE="$PWD/$CANDIDATE"
fi

rc=0

echo "== [1/2] differential corpus (--quick) against $CANDIDATE =="
python3 tools/oracle.py --shell "$CANDIDATE" --quick
rc_oracle=$?
[[ $rc_oracle -ne 0 ]] && rc=1

echo
echo "== [2/2] ztst A03 quoting smoke against $CANDIDATE =="
python3 tools/ztst.py --candidate "$CANDIDATE" --files A03 --timeout 60
rc_ztst=$?
[[ $rc_ztst -ne 0 ]] && rc=1

echo
if [[ $rc -eq 0 ]]; then
  echo "check.sh: OK (both smoke gates passed)"
else
  echo "check.sh: FAIL (oracle rc=$rc_oracle, ztst rc=$rc_ztst)"
fi
exit $rc
