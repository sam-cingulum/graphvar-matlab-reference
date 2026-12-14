#!/usr/bin/env bash
# Record-only static look at MATLAB's BLAS/LAPACK wrapper libraries (30 Nov 2026), for CPM_BACKEND_RULE
# WRAPPER_TO_PROVIDER. Runs in a query job after setup-matlab and before MATLAB starts, in its own process:
# MATLAB is never executed, no library is loaded, the files are only read (readelf, objdump, sha256sum).
# It writes OUT_DIR/wrapper-static.txt: what libmwblas.so and libmwlapack.so import and export, their
# relocations, and the first instructions of the four measured entry points (dgemm_, ddot_ in
# libmwblas.so; dgeqrf_, dpotrf_ in libmwlapack.so). It is a record: no verdict reads it, the arm receipt
# does not bind it, and it can never fail the job (every tool is guarded; the script always exits 0).
# The proof that these wrappers reach the pinned mkl.so is a separate, reviewed step for gate B.
#
# usage: wrapper_static.sh MATLAB_ROOT OUT_DIR
root="${1:-}"
out="${2:-}"
if [ -z "$root" ] || [ ! -d "$out" ]; then echo "usage: wrapper_static.sh MATLAB_ROOT OUT_DIR" >&2; exit 0; fi
target="$out/wrapper-static.txt"
entries_blas="dgemm_ ddot_"
entries_lapack="dgeqrf_ dpotrf_"
capped() { # capped LINES COMMAND...: the first LINES lines of a tool's output; a failing or hanging tool is a line, not an error
  local lines="$1"; shift
  local output status
  output="$(timeout 60 "$@" 2>&1)"; status=$?
  printf '%s\n' "$output" | head -n "$lines"
  if [ "$status" -ne 0 ]; then printf 'tool_status: %s exited %s\n' "$1" "$status"; fi
}
look() { # look LIBRARY ENTRY...
  local lib="$1"; shift
  local path="$root/bin/glnxa64/$lib"
  printf '## library %s\n' "$lib"
  if [ ! -f "$path" ]; then printf 'unavailable: no file at %s\n' "$path"; return; fi
  printf 'size %s\n' "$(stat -c %s "$path" 2>&1)"
  capped 5 sha256sum "$path"
  printf '## dynamic section %s (readelf -d: NEEDED SONAME RPATH RUNPATH)\n' "$lib"
  capped 200 readelf -d "$path" | grep -E '\((NEEDED|SONAME|RPATH|RUNPATH)\)|tool_status|^readelf'
  printf '## dynamic symbols %s (objdump -T)\n' "$lib"
  capped 1500 objdump -T "$path"
  printf '## relocations %s (readelf -r)\n' "$lib"
  capped 3000 readelf -r --wide "$path"
  local entry
  for entry in "$@"; do
    printf '## disassembly %s %s\n' "$lib" "$entry"
    capped 200 objdump -d -w --disassemble="$entry" "$path"
  done
}
{
  printf 'wrapper_static v1 (record only; no verdict reads this file)\n'
  printf 'matlab_root %s\n' "$root"
  # shellcheck disable=SC2086
  look libmwblas.so $entries_blas
  # shellcheck disable=SC2086
  look libmwlapack.so $entries_lapack
  printf 'wrapper_static_end\n'
} 2>&1 | head -c 4000000 > "$target"
exit 0
