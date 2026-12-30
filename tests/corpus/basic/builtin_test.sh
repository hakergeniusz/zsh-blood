echo data > regular.txt
[ -f regular.txt ]; echo "regular=$?"
[ -f missing.txt ]; echo "missing=$?"
[ "a" = "a" ]; echo "equal=$?"
[ "a" = "b" ]; echo "notequal=$?"
[ 3 -gt 2 ]; echo "gt=$?"
