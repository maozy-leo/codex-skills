#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 || "$1" != *.tex || ! -f "$1" ]]; then
  echo "Usage: bash $0 PATH_TO_MAIN.tex" >&2
  exit 2
fi
for tool in xelatex latexmk; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "Missing $tool. Install it or add the TeX binary directory to PATH." >&2
    exit 127
  fi
done

cd -- "$(dirname -- "$1")"
main=$(basename -- "$1")
stem=${main%.tex}
mkdir -p build
# Let latexmk handle Beamer navigation, cross-references and optional BibTeX.
latexmk -norc -silent -xelatex -no-shell-escape -halt-on-error -file-line-error \
  -interaction=nonstopmode -outdir=build "./$main"

log="build/$stem.log"
pdf="build/$stem.pdf"
if [[ ! -s "$pdf" || ! -s "$log" ]]; then
  echo "Expected $pdf and $log after compilation." >&2
  exit 1
fi
if grep -nE 'Overfull \\[hv]box|Missing character:|undefined (references|citations)|multiply defined|Citation .* undefined|Reference .* undefined' "$log" >&2; then
  echo "Review the flagged text, layout or references in $log." >&2
  exit 1
fi
printf '%s/%s\n' "$PWD" "$pdf"
