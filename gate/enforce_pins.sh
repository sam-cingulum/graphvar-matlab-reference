#!/usr/bin/env bash
# Enforce the pinned MATLAB build before MATLAB starts (run right after setup-matlab). Refuses (exit 87) unless:
#   * exactly one MATLAB install exists under the pinned toolcache, and `matlab` on PATH is inside it;
#   * libmwmathspec.so, libmwlapack.so, libmwblas.so and mkl.so are the pinned bytes (sha256sum -c) and
#     mkl.so is the pinned size;
#   * the setup-matlab and run-command bundles the runner downloaded are the pinned bytes (sha256sum -c);
#   * the job environment is the gated one (MKL_NUM_THREADS=1, OMP_NUM_THREADS=1, MKL_CBWR=COMPATIBLE,
#     no MKL_VERBOSE and similar).
# Every hash, path and environment value is appended to the record file, as the old "Record MathWorks binary
# provenance" step did for libmwmathspec.so, and written to OUT/binaries.txt.
#
# usage: enforce_pins.sh RECORD_FILE OUT_DIR [ACTIONS_DIR]
#   ACTIONS_DIR defaults to the runner's action cache, $(dirname "$RUNNER_WORKSPACE")/_actions
set -euo pipefail
record="${1:?usage: enforce_pins.sh RECORD_FILE OUT_DIR [ACTIONS_DIR]}"
out="${2:?usage: enforce_pins.sh RECORD_FILE OUT_DIR [ACTIONS_DIR]}"
actions="${3:-$(dirname "${RUNNER_WORKSPACE:?}")/_actions}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
pins() { python3 -I "$here/pins.py" "$@"; }
refuse() { echo "PINS_REFUSED: $1" | tee -a "$out/binaries.txt" >&2; exit 87; }
mkdir -p "$out"
: > "$out/binaries.txt"

toolcache="$(pins value toolcache)"
mapfile -t installs < <(find "$toolcache" -name libmwmathspec.so -type f -print | LC_ALL=C sort)
[ "${#installs[@]}" = 1 ] || refuse "expected one MATLAB install under $toolcache, found ${#installs[@]}"
root="$(cd "$(dirname "${installs[0]}")/../.." && pwd -P)"
case "$root/" in "$toolcache"/*) ;; *) refuse "MATLAB root $root is outside $toolcache" ;; esac
exe="$(command -v matlab || true)"
[ -n "$exe" ] || refuse "matlab is not on PATH"
real_exe="$(readlink -f "$exe")"
[ "$real_exe" = "$root/bin/matlab" ] && [ -x "$real_exe" ] || refuse "matlab on PATH is $real_exe, not $root/bin/matlab"

{
  echo "MATLAB root=$root"
  echo "MATLAB executable=$real_exe"
  [ -f "$root/VersionInfo.xml" ] && sed -n 's/^[[:space:]]*<\(version\|release\|description\|date\)>\(.*\)<\/\1>.*$/VersionInfo \1=\2/p' "$root/VersionInfo.xml" || true
} >> "$out/binaries.txt"

pins files-sha256 "$root" > "$out/files.sha256"
sha256sum -c --strict "$out/files.sha256" >> "$out/binaries.txt" 2>&1 || refuse "a MATLAB binary is not the pinned build (see binaries.txt)"
while read -r size path; do
  [ "$(stat -c %s "$path")" = "$size" ] || refuse "$path is $(stat -c %s "$path") bytes, pinned $size"
  echo "size ok $size $path" >> "$out/binaries.txt"
done < <(pins files-size "$root")

pins bundles-sha256 "$actions" > "$out/bundles.sha256"
sha256sum -c --strict "$out/bundles.sha256" >> "$out/binaries.txt" 2>&1 || refuse "an action bundle is not the pinned bytes (see binaries.txt)"

test "${MKL_NUM_THREADS-}" = 1 || refuse "MKL_NUM_THREADS=${MKL_NUM_THREADS-<unset>}"
test "${OMP_NUM_THREADS-}" = 1 || refuse "OMP_NUM_THREADS=${OMP_NUM_THREADS-<unset>}"
test "${MKL_CBWR-}" = COMPATIBLE || refuse "MKL_CBWR=${MKL_CBWR-<unset>}"
for v in MKL_VERBOSE MKL_DOMAIN_NUM_THREADS MKL_DYNAMIC MKL_ENABLE_INSTRUCTIONS LD_PRELOAD; do
  [ -z "${!v+x}" ] || refuse "$v is set"
done
{
  printf 'Workflow pre-MATLAB MKL_NUM_THREADS=%s\nWorkflow pre-MATLAB OMP_NUM_THREADS=%s\nWorkflow pre-MATLAB MKL_CBWR=%s\n' \
    "$MKL_NUM_THREADS" "$OMP_NUM_THREADS" "$MKL_CBWR"
  echo "PINS_OK $(pins value version)"
} >> "$out/binaries.txt"
# The provenance lines the ungated workflows recorded (libmwmathspec.so only), now for every pinned file.
sed 's/^[0-9a-f]\{64\}  //' "$out/files.sha256" | tr '\n' '\0' | xargs -0 sha256sum -- | tee -a "$record"
sha256sum -- "$real_exe" | tee -a "$record"
echo "MATLAB build pinned: $(pins value version)" | tee -a "$record"
printf '%s\n' "$root" > "$out/matlab_root.txt"
