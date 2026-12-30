# 06 - inside double quotes backslash is special only before $ ` " \ newline.
str=X
echo "dollar: [\$str vs $str]"
echo 'backtick-literal: [\`echo no\`]'
echo "backslash-n stays: [a\nb]"
echo "backslash before t stays: [a\tb]"
echo "escaped backslash: [a\\b]"
echo "quote: [\"inner\"]"
