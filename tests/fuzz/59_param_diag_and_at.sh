# Error diagnostic location, empty "$@" and arithmetic shift count.
show() {
  printf '%s' "$1"
  shift
  for __w in "$@"; do printf ' <%s>' "$__w"; done
  printf '\n'
}
empty=
show t01 ${empty}
show t02 "$empty"
( show t03 ${missing:?boom} )
echo rc=$?
( echo *.no_such_file_xyz )
echo rc=$?
set -- a b c d
shift 1+1
show t04 "$#" "$@"
