# 47 - functions receive args, local stays local, global assignment persists,
# and return sets $?.
g=global
f() {
  local l=localval
  g=changed
  echo "inside: l=$l g=$g argc=$# args=[$1|$2]"
}
f one 'two words'
echo "outside: g=$g local-l=[$l]"
ret4() { return 4; }
ret4
echo "return-status: $?"
