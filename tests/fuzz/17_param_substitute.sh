# 17 - pattern substitution ${name/pat/repl}, /all, /#prefix, /%suffix.
s=banana
echo "first-a: [${s/a/X}]"
echo "all-a: [${s//a/X}]"
echo "prefix-b: [${s/#b/X}]"
echo "suffix-a: [${s/%a/X}]"
echo "no-match: [${s/z/Z}]"
echo "empty-repl: [${s//a/}]"
p=/usr/local/bin/zsh
echo "slashes: [${p//\//_}]"
