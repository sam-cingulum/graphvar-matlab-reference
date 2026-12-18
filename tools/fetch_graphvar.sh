#!/usr/bin/env bash
# Fetch GraphVar 2.03a (GPL-3) at run time and verify it. The GraphVar source is never committed to this repository.
# Sources, in order: this repository's release asset (a byte-for-byte copy of NITRC's file, added because NITRC now
# answers scripts with a bot-check page), then NITRC itself. Whichever source answers, the file is used only if its
# SHA-256 is the pinned one; otherwise it is deleted and the next source is tried. If none matches, the script fails
# and nothing is unpacked.
# Each source is tried up to 3 times when the TRANSFER fails (curl exits non-zero: no connection, a timeout, an HTTP error), with 5 s
# and then 20 s between the tries, before the next source is tried. A download that arrives with the wrong SHA-256 is never tried
# again from the same source: it is deleted and the next source is tried at once.
set -euo pipefail
dest="${1:?destination folder}"
want="81d6a889aa8ec5a4c4604edfd98f2388d71cbba8cc93ce3ca982b3309894fb88"
sources=(
  "https://github.com/sam-cingulum/graphvar-matlab-reference/releases/download/graphvar-2.03a/GraphVar_2.03a.zip"
  "https://www.nitrc.org/frs/download.php/24261/GraphVar_2.03a.zip"
)
zip="$dest/GraphVar_2.03a.zip"
download() {   # download URL FILE: curl, at most 3 tries (5 s, then 20 s apart); the status of the last try if all fail
  local try=1 rc=0
  local -a pause=(5 20)
  while :; do
    rc=0
    rm -f "$2"
    curl -fsSL --proto '=https' --proto-redir '=https' -o "$2" "$1" || rc=$?
    if [ "$rc" -eq 0 ]; then return 0; fi
    echo "GraphVar_2.03a.zip from $1: try $try of 3: the transfer failed (curl exit $rc)" >&2
    if [ "$try" -ge 3 ]; then return "$rc"; fi
    sleep "${pause[$((try - 1))]}"
    try=$((try + 1))
  done
}
mkdir -p "$dest"
ok=""
for url in "${sources[@]}"; do
  rm -f "$zip"
  if ! download "$url" "$zip"; then
    echo "GraphVar_2.03a.zip from $url: refused (the transfer failed 3 times)" >&2
  elif echo "$want  $zip" | sha256sum -c --status -; then
    echo "GraphVar_2.03a.zip from $url: sha256 $want (pinned)"
    ok=1
    break
  else
    echo "GraphVar_2.03a.zip from $url: refused (sha256 is not the pinned $want; not tried again from this source)" >&2
  fi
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
