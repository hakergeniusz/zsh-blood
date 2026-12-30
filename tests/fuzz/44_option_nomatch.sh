# 44 - glob no-match behaviour: NOMATCH error (default), NULL_GLOB removal,
# NO_NOMATCH leaves the pattern literal.
mkdir -p gd
: > gd/apple.txt
: > gd/banana.log
echo "matches: [$(echo gd/*.txt)]"
( echo gd/*.zzz ) 2>nm_err
echo "nomatch rc=$? err=[$(cat nm_err)]"
setopt null_glob
echo "nullglob: [$(echo gd/*.zzz)]"
unsetopt null_glob
setopt no_nomatch
echo "no-nomatch: [$(echo gd/*.zzz)]"
