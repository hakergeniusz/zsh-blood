name=hello
[ "$name" = "hello" ] && echo match || echo nomatch
[ -n "$name" ]; echo "nonempty=$?"
[ -z "" ]; echo "empty=$?"
