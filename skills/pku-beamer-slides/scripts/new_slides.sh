#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 || -z "$1" || "$1" == --help ]]; then
  echo "Usage: bash $0 NEW_PROJECT_DIR [LOCAL_THEME_DIR]" >&2
  exit 2
fi

project=$1
if [[ -e "$project" || -L "$project" ]]; then
  echo "Project path already exists. Choose a new directory: $project" >&2
  exit 2
fi

skill=$(cd "$(dirname "$0")/.." && pwd)
revision=bdec7b9a8102a019ffdff670b3f96469ffb094ae
cache="${XDG_CACHE_HOME:-$HOME/.cache}/pku-beamer-slides/$revision"
local_theme=${2:-}
theme=${local_theme:-$cache}
base_url="https://raw.githubusercontent.com/inFaaa/PKU-Beamer-Theme/$revision"

verify_asset() {
  local path=$1 expected=$2 digest
  if command -v shasum >/dev/null 2>&1; then
    digest=$(shasum -a 256 < "$path") || return 1
  else
    digest=$(sha256sum < "$path") || return 1
  fi
  if [[ ${digest%% *} != "$expected" ]]; then
    echo "Unexpected file contents: $path. Use PKU-Beamer-Theme at $revision." >&2
    return 1
  fi
}

# A supplied checkout is read-only and never triggers a download.
prepare_asset() {
  local name=$1 expected=$2 file="$theme/$1" download
  if [[ -f "$file" ]]; then
    verify_asset "$file" "$expected"
    return
  fi
  if [[ -n "$local_theme" ]]; then
    echo "Missing local theme file: $file" >&2
    exit 1
  fi

  mkdir -p "$(dirname "$file")"
  download=$(mktemp "$file.XXXXXX")
  if curl -fsSL --proto '=https' --connect-timeout 10 --max-time 45 \
      --retry 2 "$base_url/$name" -o "$download" &&
      verify_asset "$download" "$expected"; then
    mv "$download" "$file"
  else
    rm -f "$download"
    echo "Could not cache $name. Supply a local PKU-Beamer-Theme directory." >&2
    exit 1
  fi
}

prepare_asset PekingU.sty d0c3ca53b476403c8c03da65ec99eff2417bc83b16ee41543792ec3382e704d0
prepare_asset pic/PKU_logo.png 36102202172f093af4343fcdfcec75f23f9818ab10733134bf419af10a875812

mkdir -p -- "$(dirname -- "$project")"
mkdir -- "$project"
mkdir -- "$project/pic"
cp -- "$skill/assets/slide.tex" "$theme/PekingU.sty" "$project/"
cp -- "$theme/pic/PKU_logo.png" "$project/pic/"
printf '%s\n' "$project/slide.tex"
