# 42 - option name normalisation: case/underscore insensitive, NO_ negation,
# hyphens rejected by zsh, unknown options error with status 1.
tryopt() {
  ( setopt "$1" ) 2>opt_err
  echo "[$1] rc=$? err=[$(cat opt_err)]"
}
tryopt SH_WORD_SPLIT
tryopt shwordsplit
tryopt ShWordSplit
tryopt no_nomatch
tryopt NO_NOMATCH
tryopt sh-word-split
tryopt definitely_bogus_option
