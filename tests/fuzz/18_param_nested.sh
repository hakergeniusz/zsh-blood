# 18 - nested parameter expansions inside default/alternate words expand.
unset p q
echo "both-unset: [${p:-${q:-deep}}]"
q=qval
echo "q-set: [${p:-${q:-deep}}]"
p=pval
echo "p-set: [${p:-${q:-deep}}]"
unset r
echo "nested-alt: [${r:+${q:-fallback}}]"
