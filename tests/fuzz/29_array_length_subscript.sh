# 29 - ${#arr[sub]} is element length for one index, count for a range.
a=(zero one two three)
echo "len-array: ${#a}"
echo "len-at: ${#a[@]}"
echo "len-elem2 (one=3): ${#a[2]}"
echo "len-range2,3 (count=2): ${#a[2,3]}"
echo "len-star: ${#a[*]}"
