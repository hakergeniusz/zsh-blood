# Subshell stderr redirection captures assignment and glob errors with line numbers.
( readonly ro1=1; ro1=2 ) 2>ro_e.err
echo rc=$?
cat ro_e.err
( readonly ro2; unset ro2 ) 2>rou.err
echo rc=$?
cat rou.err
( echo *.no_such_glob_xyz ) 2>nomatch.err
echo rc=$?
cat nomatch.err
