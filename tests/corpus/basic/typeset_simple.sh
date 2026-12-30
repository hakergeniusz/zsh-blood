typeset -i n=5
echo "n=$n"
show_local() { local x=7; echo "local=$x"; }
show_local
