echo data > regular.txt
[[ -f regular.txt ]]; echo "regular=$?"
[[ -f missing.txt ]]; echo "missing=$?"
[[ "a" == "a" ]]; echo "eq=$?"
[[ "abc" == a* ]]; echo "pattern=$?"
[[ "abc" =~ ^a ]]; echo "regex=$?"
