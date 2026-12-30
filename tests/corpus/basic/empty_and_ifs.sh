x="a:b:c"
IFS=:
set -- ${=x}
unset IFS
echo "$1 $2 $3"
