# 30 - shift removes leading positionals; count is arithmetic; overflow errors.
set -- a b c d
echo "before n=$#: [$1 $2 $3 $4]"
shift
echo "shift1 n=$#: [$1 $2 $3]"
shift 2
echo "shift2 n=$#: [$1]"
set -- a b c
shift 1+1
echo "arith 1+1 n=$#: [$1]"
( set -- a b; shift 5 ) 2>se_over
echo "over rc=$? err=[$(cat se_over)]"
( set --; shift ) 2>se_none
echo "none rc=$? err=[$(cat se_none)]"
( set -- a b; shift abc ) 2>se_abc
echo "abc(arith->0) rc=$? n=$# err=[$(cat se_abc)]"
