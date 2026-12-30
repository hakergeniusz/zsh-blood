# 43 - unquoted parameters do NOT split by default in zsh; SH_WORD_SPLIT and
# the ${=name} force-split flag enable IFS splitting.
countargs() { echo "argc=$#"; for w in "$@"; do printf ' <%s>' "$w"; done; echo; }
v='a b  c'
printf 'default: '; countargs $v
setopt shwordsplit
printf 'shwordsplit: '; countargs $v
unsetopt shwordsplit
printf 'after-unset: '; countargs $v
printf 'force-flag: '; countargs ${=v}
