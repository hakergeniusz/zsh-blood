# 05 - ANSI-C escapes that a minimal port often misses: \e, \u, \U, unknown.
printf 'escape: [%s]\n' $'\e[31mred'
printf 'unicode4: [%s]\n' $'\u0041\u0042'
printf 'unicode8: [%s]\n' $'\U00000043'
printf 'unknown-d: [%s]\n' $'a\db'
printf 'question: [%s]\n' $'a\?b'
