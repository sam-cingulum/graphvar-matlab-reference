#!/usr/bin/env bash
# Fetch GraphVar 2.03a (GPL-3) at run time and verify it. The GraphVar source is never committed to this repository.
# Sources, in order: this repository's release asset (a byte-for-byte copy of NITRC's file, added because NITRC now
# answers scripts with a bot-check page), then NITRC itself. Whichever source answers, the file is used only if its
# SHA-256 is the pinned one; otherwise it is deleted and the next source is tried. If none matches, the script fails
# and nothing is unpacked.
set -euo pipefail
dest="${1:?destination folder}"
want="81d6a889aa8ec5a4c4604edfd98f2388d71cbba8cc93ce3ca982b3309894fb88"
sources=(
  "https://github.com/sam-cingulum/graphvar-matlab-reference/releases/download/graphvar-2.03a/GraphVar_2.03a.zip"
  "https://www.nitrc.org/frs/download.php/24261/GraphVar_2.03a.zip"
)
zip="$dest/GraphVar_2.03a.zip"
mkdir -p "$dest"
ok=""
for url in "${sources[@]}"; do
  rm -f "$zip"
  if curl -fsSL --proto '=https' --proto-redir '=https' --retry 5 --retry-delay 10 -o "$zip" "$url" \
      && echo "$want  $zip" | sha256sum -c --status -; then
    echo "GraphVar_2.03a.zip from $url: sha256 $want (pinned)"
    ok=1
    break
  fi
  echo "GraphVar_2.03a.zip from $url: refused (download failed or sha256 is not the pinned $want)" >&2
done
if [ -z "$ok" ]; then
  rm -f "$zip"
  echo "no source gave GraphVar_2.03a.zip with sha256 $want" >&2
  exit 1
fi
unzip -q "$zip" -d "$dest"
rm -rf "$dest/__MACOSX"
test -d "$dest/GraphVar_2.03a/src"
echo "GraphVar 2.03a ready at $dest/GraphVar_2.03a"
