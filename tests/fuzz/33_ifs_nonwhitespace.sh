# 33 - non-whitespace IFS chars are hard delimiters: adjacent/leading/trailing
# delimiters preserve empty fields when splitting (SH_WORD_SPLIT or ${=}).
countargs() { echo "argc=$#"; for w in "$@"; do printf ' <%s>' "$w"; done; echo; }
v='::a:b::'
IFS=:
setopt shwordsplit
printf 'colon split: '; countargs $v
unsetopt shwordsplit
printf 'force-split flag: '; countargs ${=v}
IFS=': '
v2='a: b  c::'
setopt shwordsplit
printf 'mixed split: '; countargs $v2
unsetopt shwordsplit
unset IFS
