#!/usr/bin/env bash
# Run with a pinned checkout as the optional argument for a fully offline test.
set -euo pipefail

scripts=$(cd "$(dirname "$0")/../skills/pku-beamer-slides/scripts" && pwd)
scratch=$(mktemp -d "${TMPDIR:-/tmp}/pku-beamer.XXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
project="$scratch/中文 slides"
bash "$scripts/new_slides.sh" "$project" "$@"
PYTHON=/nonexistent bash "$scripts/compile_slides.sh" "$project/slide.tex"
test -s "$project/build/slide.pdf"
test ! -e "$project/build/slide-texstage.pdf"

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
  \pause
  第二步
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

# Two frames produce three physical pages. Keep the raw PDF and links intact.
cp "$project/build/talk.pdf" "$scratch/original.pdf"
notes="$project/talk.notes.json"
annotated="$project/build/talk-texstage.pdf"
cat > "$notes" <<'JSON'
{"comment":"","notes":{"2":"参考文献","0":"先看来源。\n再看第二步。","1":"现在揭晓第二步。"}}
JSON
bash "$scripts/compile_slides.sh" "$project/talk.tex"
cmp "$scratch/original.pdf" "$project/build/talk.pdf"
test -s "$annotated"

bundled="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"
if [[ -z ${PYTHON:-} && -x "$bundled" ]]; then
  PYTHON=$bundled
fi
"${PYTHON:-python3}" - "$scratch/original.pdf" "$annotated" <<'PY'
import sys

from pypdf import PdfReader

original, annotated = (PdfReader(path) for path in sys.argv[1:])
expected = ["先看来源。\n再看第二步。", "现在揭晓第二步。", "参考文献"]
assert len(original.pages) == len(annotated.pages) == len(expected)
assert original.named_destinations.keys() == annotated.named_destinations.keys()
assert original.page_labels == annotated.page_labels
assert any(page.annotations for page in original.pages)
for before, after, text in zip(original.pages, annotated.pages, expected):
    assert before.get_contents().get_data() == after.get_contents().get_data()
    old = [ref.get_object() for ref in before.annotations or []]
    new = [ref.get_object() for ref in after.annotations or []]
    assert all(item["/Subtype"] != "/Text" for item in old)
    assert [item.get("/A") for item in old] == [item.get("/A") for item in new[:-1]]
    assert new[-1]["/Subtype"] == "/Text"
    assert new[-1]["/F"] == 32
    assert new[-1]["/Contents"] == text
PY

# Notes-only edits must rebuild the copy even if latexmk does nothing.
cp "$annotated" "$scratch/first.pdf"
echo '{"notes":{"0":"新版开场","1":"第二步","2":"参考文献"}}' > "$notes"
bash "$scripts/compile_slides.sh" "$project/talk.tex"
if cmp -s "$scratch/first.pdf" "$annotated"; then
  echo 'The speaker script was not refreshed.' >&2
  exit 1
fi
cp "$annotated" "$scratch/latest.pdf"

# Reject shifted, missing, duplicate or blank notes without publishing partial output.
for invalid in '{"1":"a","2":"b","3":"c"}' '{"0":"a","1":"b"}' \
               '{"0":"a","1":"b","2":"c","1":"d"}' '{"0":"a","1":"  ","2":"c"}'; do
  printf '{"notes":%s}\n' "$invalid" > "$notes"
  if bash "$scripts/compile_slides.sh" "$project/talk.tex" > "$scratch/check.log" 2>&1; then
    echo "Unexpectedly accepted notes $invalid" >&2
    exit 1
  fi
  cmp "$scratch/latest.pdf" "$annotated"
  cmp "$scratch/original.pdf" "$project/build/talk.pdf"
done
mv "$notes" "$scratch/removed.json"
PYTHON=/nonexistent bash "$scripts/compile_slides.sh" "$project/talk.tex"
test ! -e "$annotated"
cmp "$scratch/original.pdf" "$project/build/talk.pdf"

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
