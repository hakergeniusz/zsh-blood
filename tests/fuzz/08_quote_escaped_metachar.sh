# 08 - escaped glob/metacharacters are literal, not patterns/operators.
echo \* \? \[a-z\]
echo "star-quoted: [*?[]"
echo 'star-sq: [*?[]'
echo a\;b
echo a\|b
echo a\&b
echo a\>b
