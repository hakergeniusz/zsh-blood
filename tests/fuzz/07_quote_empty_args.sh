# 07 - empty quoted arguments are real arguments; unquoted empties vanish.
countargs() { echo "argc=$#"; for w in "$@"; do printf ' <%s>' "$w"; done; echo; }
countargs ""
countargs '' ''
countargs a "" b
empty=
countargs "$empty"
countargs $empty
countargs "x$empty y"
