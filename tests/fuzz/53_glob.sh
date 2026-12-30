# 53 - filename globbing *, ? and [] in a controlled directory.
mkdir -p globdir
: > globdir/apple.txt
: > globdir/apricot.log
: > globdir/banana.txt
: > globdir/cherry.md
echo "star-txt: [$(echo globdir/*.txt)]"
echo "question: [$(echo globdir/a*.???)]"
echo "bracket: [$(echo globdir/[bc]*)]"
echo "all: [$(echo globdir/*)]"
