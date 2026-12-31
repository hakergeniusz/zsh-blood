# Numeric-range glob patterns in case arms and conditions.
case 42 in
  <->) echo numeric ;;
  *) echo other ;;
esac
case 7 in
  <1-10>) echo small ;;
  <->) echo large ;;
  *) echo none ;;
esac
case abc in
  <->) echo numeric ;;
  *) echo text ;;
esac
[[ 123 == <-> ]] && echo cond-ok
