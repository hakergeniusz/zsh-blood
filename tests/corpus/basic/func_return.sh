add() { local a=$1 b=$2; echo $((a+b)); }
result=$(add 3 4)
echo "result=$result"
check() { if [ "$1" -gt 0 ]; then return 0; else return 1; fi; }
check 5; echo "pos=$?"
check -1; echo "neg=$?"
