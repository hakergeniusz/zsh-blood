# 55 - zsh history-style modifiers on parameters: :l :u case, :h :t path,
# :r :e root/extension. These are distinct from the ${(L)} / ${(U)} flags.
s=Hello
p=/a/b/Camel.TXT
echo "lower: [${s:l}]"
echo "upper: [${s:u}]"
echo "head: [${p:h}]"
echo "tail: [${p:t}]"
echo "root: [${p:r}]"
echo "ext: [${p:e}]"
