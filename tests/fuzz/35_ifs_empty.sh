# 35 - IFS set empty: "$*" joins with no separator; "$@" still separate.
countargs() { echo "argc=$#"; for w in "$@"; do printf ' <%s>' "$w"; done; echo; }
IFS=
set -- a b c
echo "empty-ifs star: [$*]"
printf 'empty-ifs at: '; countargs "$@"
v='a b'
setopt shwordsplit
printf 'empty-ifs no split: '; countargs $v
unsetopt shwordsplit
unset IFS
