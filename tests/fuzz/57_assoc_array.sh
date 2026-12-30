# 57 - associative array element lookup by key (order-independent access).
typeset -A m
m=(one 1 two 2 three 3)
echo "one=${m[one]}"
echo "two=${m[two]}"
echo "three=${m[three]}"
echo "missing=[${m[nope]}]"
echo "count=${#m}"
