a=1
b=2
if [ $a -gt 0 ]; then if [ $b -gt 0 ]; then echo both_pos; else echo a_pos_b_neg; fi; else echo a_neg; fi
