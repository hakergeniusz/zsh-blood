# 04 - ANSI-C quoting $'...': standard escapes, hex and octal.
printf 'newline: [%s]\n' $'a\nb'
printf 'tab: [%s]\n' $'a\tb'
printf 'cr: [%s]\n' $'a\rb'
printf 'bell/bs/ff/vt: [%s]\n' $'a\ab\bc\fd\ve'
printf 'escaped quotes: [%s]\n' $'it\'s "q" \\'
printf 'hex: [%s]\n' $'\x41\x42'
printf 'octal: [%s]\n' $'\101\102'
printf 'mixed: [%s]\n' $'X\x59Z'
