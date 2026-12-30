# 11 - alternate operators :+ (non-null) vs + (set).
unset p
echo "unset colon-plus: [${p:+alt}] plain-plus: [${p+alt}]"
p=''
echo "empty colon-plus: [${p:+alt}] plain-plus: [${p+alt}]"
p=value
echo "set   colon-plus: [${p:+alt}] plain-plus: [${p+alt}]"
