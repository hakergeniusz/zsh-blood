# 52 - output/append/input redirection and stdout+stderr capture to files.
echo one > rd.txt
echo two >> rd.txt
while IFS= read -r line; do echo "read=<$line>"; done < rd.txt
( echo out-line; echo err-line >&2 ) > both.out 2> both.err
echo "out=[$(cat both.out)] err=[$(cat both.err)]"
echo input-data > in.txt
cat < in.txt
echo "append-check:" >> rd.txt
cat rd.txt
