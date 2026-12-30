# 49 - pipeline $? is the last command; $pipestatus records every stage.
false | true
echo "last-true: $? pipestatus=[${pipestatus[*]}]"
true | false
echo "last-false: $? pipestatus=[${pipestatus[*]}]"
true | false | true
echo "three-stage: $? pipestatus=[${pipestatus[*]}]"
echo hello | tr a-z A-Z
printf 'a\nb\n' | tr '\n' ','
echo
