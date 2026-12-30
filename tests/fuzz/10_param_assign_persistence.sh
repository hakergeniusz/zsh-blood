# 10 - assign-default operators := and = persist into the shell variable.
unset a b c
echo "colon-equals unset: [${a:=av}] after a=[$a]"
echo "plain-equals unset: [${b=bv}] after b=[$b]"
c=''
echo "plain-equals empty (set, keeps): [${c=keep}] c=[$c]"
echo "colon-equals empty (assigns): [${c:=cv}] c=[$c]"
