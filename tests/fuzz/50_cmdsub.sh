# 50 - command substitution captures stdout with trailing newlines stripped,
# nests, supports backticks, and propagates the child status on assignment.
out=$(echo hello; echo world)
echo "multi-line: [$out]"
echo "nested: [$(echo $(echo deep))]"
echo "backtick: [$(echo `echo bt`)]"
x=$(false)
echo "false-sub status: $? x=[$x]"
printf 'stripped: [%s]\n' "$(printf 'x\n\n\n')"
echo "arith-cmd: $(( $(echo 2) + 3 ))"
