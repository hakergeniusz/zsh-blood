for v in a b c d; do
  case $v in
    a|b) echo "$v=ab";;
    c) echo "$v=c";;
    *) echo "$v=other";;
  esac
done
