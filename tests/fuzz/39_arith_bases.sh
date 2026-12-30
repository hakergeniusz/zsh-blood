# 39 - integer literals: hex, base#radix, and leading-zero octal option.
echo "hex: $((0xff))"
echo "base36-zz: $((36#zz))"
echo "binary: $((2#1010))"
echo "leading-zero-default-decimal: $((010))"
setopt octalzeroes
echo "leading-zero-with-option: $((010))"
unsetopt octalzeroes
echo "leading-zero-after-unset: $((010))"
