# 46 - exported scalars reach child processes; exported arrays stay shell-only
# (zsh does not place array variables in environ).
export EVAR=hello
echo "shell-expand: [$EVAR]"
echo "child-printenv: [$(printenv EVAR)]"
export EARR=(x y)
echo "array-shell: [${EARR[*]}]"
( printenv EARR ) 2>earr_err
echo "array-environ rc=$? err=[$(cat earr_err)]"
EVAR=changed
echo "changed-export: [$(printenv EVAR)]"
