x="a b c"
setopt shwordsplit
set -- $x
echo "n=$#: $1 $2 $3"
unsetopt shwordsplit
