# 23 - comma ranges: quoted joins with IFS first char, unquoted splits words.
countargs() { echo "argc=$#"; for w in "$@"; do printf ' <%s>' "$w"; done; echo; }
a=(zero one two three four)
printf 'quoted [2,3]: '; countargs "${a[2,3]}"
printf 'unquoted [2,3]: '; countargs ${a[2,3]}
printf 'quoted [1,-1]: '; countargs "${a[1,-1]}"
printf 'unquoted [1,-1]: '; countargs ${a[1,-1]}
