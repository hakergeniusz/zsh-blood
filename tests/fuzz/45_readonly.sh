# 45 - readonly variables reject assignment/unset/arithmetic assignment;
# each violation is isolated so the parent script continues.
ro=1
readonly ro
( ro=2 ) 2>ro_assign
echo "assign rc=$? err=[$(cat ro_assign)] val=$ro"
( unset ro ) 2>ro_unset
echo "unset rc=$? err=[$(cat ro_unset)]"
( (( ro=5 )) ) 2>ro_arith
echo "arith rc=$? err=[$(cat ro_arith)]"
readonly emptyro
( emptyro=x ) 2>ro_empty
echo "empty-readonly rc=$? err=[$(cat ro_empty)]"
echo "parent-alive ro=$ro"
