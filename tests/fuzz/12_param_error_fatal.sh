# 12 - :? / ? expansion errors are fatal to the executing (sub)shell.
# Each is isolated in a subshell so the parent script runs to completion.
unset q
( echo before; echo "${q:?custom missing}"; echo after ) 2>err_colon
echo "colon-question rc=$? err=[$(cat err_colon)]"
( echo "${q?plain missing}" ) 2>err_plain
echo "plain-question rc=$? err=[$(cat err_plain)]"
q=''
( echo "${q:?null missing}" ) 2>err_null
echo "null colon-question rc=$? err=[$(cat err_null)]"
echo "parent still alive"
