# 28 - array slicing ${arr[@]:offset:length} returns separate elements.
countargs() { echo "argc=$#"; for w in "$@"; do printf ' <%s>' "$w"; done; echo; }
a=(zero one two three four)
printf 'slice 1,2: '; countargs "${a[@]:1:2}"
printf 'slice 0,3: '; countargs "${a[@]:0:3}"
printf 'slice neg2: '; countargs "${a[@]: -2}"
printf 'slice neg3,1: '; countargs "${a[@]: -3:1}"
