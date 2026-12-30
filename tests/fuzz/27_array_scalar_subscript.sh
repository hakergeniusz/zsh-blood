# 27 - subscripting a SCALAR indexes characters (1-based), not array elems.
s=hello
echo "char2=[${s[2]}] char4=[${s[4]}] last=[${s[-1]}]"
echo "range=[${s[2,4]}]"
countargs() { echo "argc=$#"; for w in "$@"; do printf ' <%s>' "$w"; done; echo; }
printf 'scalar range quoted: '; countargs "${s[2,4]}"
printf 'scalar index quoted: '; countargs "${s[2]}"
