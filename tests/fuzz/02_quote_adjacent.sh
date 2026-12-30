# 02 - adjacent quoted/unquoted fragments concatenate into one word.
countargs() { echo "argc=$#"; for w in "$@"; do printf ' <%s>' "$w"; done; echo; }
countargs 'a'"b"c
countargs "x"'y'z
countargs pre' mid '"post"
countargs '' a "" b
echo "doubled single quotes default: [$(echo 'a''b')]"
