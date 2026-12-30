# 48 - if/elif/else, for-in, C-style for, while and case patterns.
x=3
if (( x > 5 )); then
  echo if-big
elif (( x > 2 )); then
  echo if-mid
else
  echo if-small
fi
for i in a b c; do echo "for-$i"; done
for (( k=0; k<3; k++ )); do echo "cfor-$k"; done
n=0
while (( n < 3 )); do echo "while-$n"; (( n++ )); done
for w in apple banana cherry; do
  case $w in
    a*) echo "$w=A";;
    b*|c*) echo "$w=BC";;
    *) echo "$w=?";;
  esac
done
