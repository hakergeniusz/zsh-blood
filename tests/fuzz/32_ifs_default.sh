# 32 - native zsh default IFS is space/tab/newline/NUL (4 bytes).
echo "ifs-length: ${#IFS}"
printf 'ifs-hex:'; printf '%s' "$IFS" | od -An -tx1
set -- aa bb cc
echo "star-default: [$*]"
