FOO=bar sh -c 'echo "child=$FOO"'
echo "parent=${FOO-unset}"
