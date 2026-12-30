# 13 - ${#name} length: scalar chars/bytes, array element count.
s=hello
a=(one two three)
echo "scalar: ${#s}"
echo "array: ${#a}"
echo "array-at: ${#a[@]}"
echo "array-star: ${#a[*]}"
set -- x y zzzz
echo "hash-special: $#"
echo "hash-braced: ${#}"
echo "at-length: ${#@}"
echo "first-pos-length: ${#1}"
echo "second-pos-length: ${#3}"
