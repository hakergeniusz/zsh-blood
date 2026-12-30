# 26 - array append += and element assignment.
a=(x y)
a+=(z w)
echo "appended: [${a[*]}] len=${#a}"
a[2]=CHANGED
echo "element-set: [${a[*]}]"
a[5]=five
echo "sparse-set: [${a[*]}] len=${#a}"
