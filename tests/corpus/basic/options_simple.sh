while getopts :a opt; do
  case $opt in
    a) echo "got-a";;
    \?) echo "unknown=$OPTARG";;
  esac
done
