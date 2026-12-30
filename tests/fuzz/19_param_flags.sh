# 19 - zsh parameter expansion flags (case conversion, indirect via (P)).
u=HelloWorld
echo "upper: [${(U)u}]"
echo "lower: [${(L)u}]"
name=u
echo "indirect-P: [${(P)name}]"
arr=(one two three)
echo "flag-join: [${(j:.:)arr}]"
