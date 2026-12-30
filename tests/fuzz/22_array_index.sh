# 22 - indexed array subscripts are 1-based; negative counts from the end.
a=(zero one two three four)
echo "1=[${a[1]}] 2=[${a[2]}] 5=[${a[5]}]"
echo "neg1=[${a[-1]}] neg2=[${a[-2]}]"
echo "zero=[${a[0]}] out-of-range=[${a[9]}]"
