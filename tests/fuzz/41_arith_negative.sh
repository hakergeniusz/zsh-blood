# 41 - negative division/modulo truncate toward zero; negative exponent
# promotes to floating point in zsh 5.9; exponentiation is right associative.
echo "neg-div: $((-7/3))"
echo "neg-mod: $((-7%3))"
echo "neg-exponent: $((2**-1))"
echo "pow-right-assoc: $((2**3**2))"
echo "neg-base-pow: $(((-2)**3))"
