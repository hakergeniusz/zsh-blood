# 38 - ternary right associativity and the comma sequence operator.
echo "ternary: $((1?2:3)) $((0?2:3))"
echo "nested: $((1?(0?1:2):3))"
echo "comma-value: $((1,2,3))"
x=0
echo "comma-assign: $((x=5,x+1))"
echo "x-after: $x"
