# 34 - whitespace IFS runs collapse and leading/trailing whitespace is ignored.
countargs() { echo "argc=$#"; for w in "$@"; do printf ' <%s>' "$w"; done; echo; }
v='a   b	c'
setopt shwordsplit
printf 'default ws split: '; countargs $v
IFS=' '
v2='  a  b  '
printf 'spaces only: '; countargs $v2
unset IFS
unsetopt shwordsplit
echo "no-split keeps: [$v]"
