# 20 - multi-digit positional names: zsh reads $10 as position 10 (not $1+0).
set -- a b c d e f g h i j k
echo "1=[$1] 9=[$9] 10=[$10] 11=[$11]"
echo "braced: [${10}] [${11}]"
echo "hash=$#"
