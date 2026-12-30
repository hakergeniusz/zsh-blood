# 16 - suffix removal % (shortest) and %% (longest), glob patterns.
f=/a/b/c/file.txt
echo "short-dir: [${f%/*}]"
echo "long-dir: [${f%%/*}]"
echo "extension: [${f%.txt}]"
echo "no-match: [${f%zzz}]"
v=a.b.c
echo "dot-short: [${v%.*}]"
echo "dot-long: [${v%%.*}]"
