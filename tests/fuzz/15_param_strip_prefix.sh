# 15 - prefix removal # (shortest) and ## (longest), glob patterns.
f=/a/b/c/file.txt
echo "short-star-slash: [${f#*/}]"
echo "long-star-slash: [${f##*/}]"
echo "literal-prefix: [${f#/a/b}]"
echo "no-match: [${f#zzz}]"
v=a.b.c
echo "dot-short: [${v#*.}]"
echo "dot-long: [${v##*.}]"
