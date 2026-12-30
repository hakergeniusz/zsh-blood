# 37 - arithmetic assignment operators persist into shell variables.
x=10
echo "add-result: $((x+=5))"; echo "x=$x"
echo "sub-result: $((x-=3))"; echo "x=$x"
echo "mul-result: $((x*=2))"; echo "x=$x"
echo "div-result: $((x/=4))"; echo "x=$x"
echo "mod-result: $((x%=3))"; echo "x=$x"
y=8
echo "shl-result: $((y<<=2))"; echo "y=$y"
echo "and-result: $((y&=15))"; echo "y=$y"
z=5
echo "postinc-old: $((z++))"; echo "z=$z"
echo "preinc-new: $((++z))"; echo "z=$z"
echo "postdec-old: $((z--))"; echo "z=$z"
