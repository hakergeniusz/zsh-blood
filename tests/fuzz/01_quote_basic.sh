# 01 - basic quoting: unquoted, single, double and expansion rules.
str=VALUE
echo "plain words:" a b c
echo "single: [single  preserve  spaces]"
echo 'single-no-expand: [$str]'
echo "double-expand: [$str]"
echo "double-escaped-dollar: [\$str]"
echo "double-escaped-quote: [\"quoted\"]"
echo "backslash-outside: [a\ b]"
