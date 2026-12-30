# 24 - "${arr[@]}" preserves empty elements; unquoted ${arr[@]} drops them.
countargs() { echo "argc=$#"; for w in "$@"; do printf ' <%s>' "$w"; done; echo; }
mix=(one '' 'two words' four)
printf 'quoted at:   '; countargs "${mix[@]}"
printf 'unquoted at: '; countargs ${mix[@]}
printf 'quoted star: '; countargs "${mix[*]}"
empty=()
printf 'empty quoted at: '; countargs "${empty[@]}"
printf 'empty unquoted at: '; countargs ${empty[@]}
