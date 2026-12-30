# 40 - arithmetic runtime errors are reported and the parent script continues
# when the failing expansion is isolated in a subshell.
( echo $((1/0)) ) 2>ae_div
echo "div-zero rc=$? err=[$(cat ae_div)]"
( echo $((5%0)) ) 2>ae_mod
echo "mod-zero rc=$? err=[$(cat ae_mod)]"
( echo $((1+)) ) 2>ae_syn
echo "bad-expr rc=$? err=[$(cat ae_syn)]"
echo "parent-alive"
