sum() { local s=0; for i in "$@"; do s=$((s+i)); done; echo $s; }
result=$(sum 10 20 30)
echo "sum=$result"
