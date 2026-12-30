# 09 - default operators: :- (null-or-unset) vs - (unset only).
unset p
echo "unset  colon-dash: [${p:-d}]"
echo "unset  plain-dash: [${p-d}]"
p=''
echo "empty  colon-dash: [${p:-d}]"
echo "empty  plain-dash: [${p-d}]"
p=set
echo "set    colon-dash: [${p:-d}]"
echo "set    plain-dash: [${p-d}]"
