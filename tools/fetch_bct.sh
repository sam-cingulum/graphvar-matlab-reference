#!/usr/bin/env bash
# Fetch the official Brain Connectivity Toolbox release 2019-03-03 (GPL) from
# the download linked on the BCT website, and verify it. Never committed.
# A failed transfer (curl exits non-zero: no connection, a timeout, an HTTP error) is tried up to 3 times, with 5 s and then 20 s
# between the tries. A download that arrives but has the wrong SHA-256 is never tried again: the script stops.
set -euo pipefail
dest="${1:?destination folder}"
url="https://drive.usercontent.google.com/download?id=1DmMvRnferBfGe057O-sZwB5jL4j8w1Hu&export=download&confirm=t"
want="c6468c8cdc1e477064ec94cd62db5af5cfe5b03ea6311be236834eebb936a6ce"
download() {   # download URL FILE: curl, at most 3 tries (5 s, then 20 s apart); the status of the last try if all fail
  local try=1 rc=0
  local -a pause=(5 20)
  while :; do
    rc=0
    rm -f "$2"
    curl -fsSL -o "$2" "$1" || rc=$?
    if [ "$rc" -eq 0 ]; then return 0; fi
    echo "BCT download: try $try of 3 failed (curl exit $rc)" >&2
    if [ "$try" -ge 3 ]; then return "$rc"; fi
    sleep "${pause[$((try - 1))]}"
    try=$((try + 1))
  done
}
mkdir -p "$dest"
download "$url" "$dest/2019_03_03_BCT.zip"
echo "$want  $dest/2019_03_03_BCT.zip" | sha256sum -c -
unzip -q "$dest/2019_03_03_BCT.zip" -d "$dest"
test -f "$dest/2019_03_03_BCT/charpath.m"
echo "BCT 2019-03-03 ready at $dest/2019_03_03_BCT"
