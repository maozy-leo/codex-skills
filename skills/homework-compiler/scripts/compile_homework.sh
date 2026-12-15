#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "Usage: $0 INPUT.tex [OUTPUT.pdf]" >&2
  exit 2
fi

if ! command -v xelatex >/dev/null 2>&1; then
  echo "Error: xelatex is required but was not found on PATH." >&2
  exit 127
fi

input=$1
if [[ ! -f "$input" ]]; then
  echo "Error: input file does not exist: $input" >&2
  exit 2
fi

input_dir=$(cd "$(dirname "$input")" && pwd)
input_name=$(basename "$input")
input_stem=${input_name%.tex}
output=${2:-"$input_dir/$input_stem.pdf"}
output_dir=$(cd "$(dirname "$output")" && pwd)
output_name=$(basename "$output")

build_dir=$(mktemp -d "${TMPDIR:-/tmp}/homework-compiler.XXXXXX")
cleanup() {
  rm -rf -- "$build_dir"
}
trap cleanup EXIT

if command -v latexmk >/dev/null 2>&1; then
  (
    cd "$input_dir"
    latexmk -xelatex -interaction=nonstopmode -halt-on-error -file-line-error \
      -outdir="$build_dir" "$input_name"
  )
else
  (
    cd "$input_dir"
    xelatex -interaction=nonstopmode -halt-on-error -file-line-error \
      -output-directory="$build_dir" "$input_name"
    xelatex -interaction=nonstopmode -halt-on-error -file-line-error \
      -output-directory="$build_dir" "$input_name"
  )
fi

cp "$build_dir/$input_stem.pdf" "$output_dir/$output_name"
cp "$build_dir/$input_stem.log" "$output_dir/$input_stem.log"
echo "$output_dir/$output_name"
