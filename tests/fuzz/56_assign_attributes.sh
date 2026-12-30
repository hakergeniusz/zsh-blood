# 56 - ${name:=word} assignment must preserve the export attribute and must
# not bypass readonly. Isolated subshell keeps the parent script alive.
export EV=''
echo "colon-equals: [${EV:=exported-value}]"
echo "child-printenv: [$(printenv EV)]"
( readonly RO=''; echo "${RO:=should-fail}" ) 2>ro_eq
echo "readonly-colon-eq rc=$? err=[$(cat ro_eq)]"
readonly RO2=fixed
( RO2=new ) 2>ro_plain
echo "readonly-plain rc=$? err=[$(cat ro_plain)]"
