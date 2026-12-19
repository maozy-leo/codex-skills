#!/usr/bin/env bash
# Run with a pinned checkout as the optional argument for a fully offline test.
set -euo pipefail

scripts=$(cd "$(dirname "$0")/../skills/pku-beamer-slides/scripts" && pwd)
scratch=$(mktemp -d "${TMPDIR:-/tmp}/pku-beamer.XXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
project="$scratch/中文 slides"
bash "$scripts/new_slides.sh" "$project" "$@"
bash "$scripts/compile_slides.sh" "$project/slide.tex"
test -s "$project/build/slide.pdf"

# Reinitializing must leave an edited source untouched.
echo '% user edit' >> "$project/slide.tex"
if bash "$scripts/new_slides.sh" "$project" "$@" 2>/dev/null; then
  echo 'Unexpectedly accepted an existing project.' >&2
  exit 1
fi
grep -Fxq '% user edit' "$project/slide.tex"

# Never copy an unexpected version of the theme into a new project.
mkdir "$scratch/bad-theme"
echo 'invalid style file' > "$scratch/bad-theme/PekingU.sty"
if bash "$scripts/new_slides.sh" "$scratch/invalid" "$scratch/bad-theme" 2>"$scratch/error"; then
  echo 'Unexpectedly accepted a modified theme.' >&2
  exit 1
fi
grep -Fq 'Unexpected file contents' "$scratch/error"
test ! -e "$scratch/invalid"

cat > "$project/ref.bib" <<'BIB'
@misc{pku, author = {{inFaaa}}, title = {{PKU-Beamer-Theme}},
      howpublished = {\url{https://github.com/inFaaa/PKU-Beamer-Theme}}}
BIB
cat > "$project/talk.tex" <<'TEX'
\documentclass[aspectratio=169]{beamer}
\usepackage[fontset=fandol]{ctex}
\usepackage{PekingU}
\AtBeginSection[]{}
\begin{document}
\section{测试}
\begin{frame}{主题来源}
  \cite{pku}
  \input{body}
\end{frame}
\begin{frame}{参考文献}
  \bibliographystyle{alpha}
  \bibliography{ref}
\end{frame}
\end{document}
TEX
touch "$project/body.tex"
bash "$scripts/compile_slides.sh" "$project/talk.tex"
test -s "$project/build/talk.bbl"
grep -Fq 'PKU-Beamer-Theme' "$project/build/talk.bbl"

# A successful TeX run can still produce an unusable PDF.
expect_warning() {
  printf '%s\n' "$1" > "$project/body.tex"
  if bash "$scripts/compile_slides.sh" "$project/talk.tex" > "$scratch/check.log" 2>&1; then
    echo "Unexpectedly accepted $1" >&2
    exit 1
  fi
  grep -F "$2" "$scratch/check.log" || { cat "$scratch/check.log" >&2; exit 1; }
}
expect_warning '\ref{missing}' 'undefined'
expect_warning '\mbox{\rule{2\textwidth}{1pt}}' 'Overfull \hbox'

echo 'PKU Beamer smoke test passed.'
