# 14 - scalar substring expansion ${s:offset:length}, incl negatives/clamps.
s=abcdef
echo "offsets: [${s:0}] [${s:2}] [${s:2:3}]"
echo "negative offset: [${s: -2}] [${s: -3:2}]"
neg=-1
echo "negative length (end-relative): [${s:2:${neg}}]"
echo "clamped: [${s:100:5}] [${s:0:100}] [${s: -100:3}]"
