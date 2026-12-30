# 21 - special parameters $? $# $! and a nondeterminism-safe $$ check.
true; echo "true-status: $?"
false; echo "false-status: $?"
( exit 7 ); echo "subshell-exit: $?"
echo "initial-hash: $#"
set -- x y
echo "after-set-hash: $#"
echo "bang-no-background: [$!]"
case $$ in
  <->) echo "dollar-dollar: numeric-pid";;
  *)   echo "dollar-dollar: unexpected";;
esac
