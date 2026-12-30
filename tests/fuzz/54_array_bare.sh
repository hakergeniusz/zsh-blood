# 54 - bare array expansion: $arr and ${arr} expand to all elements; quoted
# "${arr}" joins with the first IFS character into one word.
countargs() { echo "argc=$#"; for w in "$@"; do printf ' <%s>' "$w"; done; echo; }
arr=(alpha beta gamma)
printf 'dollar-unquoted: '; countargs $arr
printf 'brace-unquoted:  '; countargs ${arr}
printf 'brace-quoted:    '; countargs "${arr}"
IFS=:
printf 'colon-quoted:    '; countargs "${arr}"
unset IFS
