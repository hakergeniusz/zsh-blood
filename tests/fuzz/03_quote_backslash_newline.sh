# 03 - backslash escaping and line continuation.
echo "before"\
"after"
echo "one \
word"
echo "literal backslash: [a\\b]"
echo "trailing: [end]"
x=a\
b
echo "assignment continuation: [$x]"
