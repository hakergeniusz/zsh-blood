# 31 - quoted "$@" keeps empty fields; unquoted $@/$* drop empty fields.
countargs() { echo "argc=$#"; for w in "$@"; do printf ' <%s>' "$w"; done; echo; }
set -- '' ''
printf 'two-empty quoted:   '; countargs "$@"
printf 'two-empty unquoted: '; countargs $@
set -- a '' b
printf 'mid-empty quoted:   '; countargs "$@"
printf 'mid-empty unquoted: '; countargs $@
printf 'star quoted:        '; countargs "$*"
printf 'star unquoted:      '; countargs $*
