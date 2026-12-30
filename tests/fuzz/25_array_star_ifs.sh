# 25 - quoted "${arr[*]}" joins with the FIRST character of IFS.
a=(one '' two)
echo "default-star: [${a[*]}]"
IFS=:
echo "colon-star: [${a[*]}]"
IFS=':,'
echo "colon-comma-first: [${a[*]}]"
unset IFS
echo "restored-star: [${a[*]}]"
