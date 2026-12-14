#!/usr/bin/env bash
# No-MATLAB ABI preflight (lead's ruling of 29 Nov 2026). Runs in a query job after setup-matlab
# and before MATLAB starts: MATLAB is never executed. A standalone process (mkl_probe.c compiled
# with -DCPM_PREFLIGHT, the same run_probe code as the MEX) dlopens MATLAB's own
# bin/glnxa64/mkl.so and calls exactly the same getters, twice per run, with two environments
# whose answers the getters must reproduce (see preflight_check.py). A crash, a dlopen failure or
# a wrong value refuses the job. Everything lands flat in OUT_DIR as preflight-* files and
# preflight_result.txt (the arm receipt binds them).
#
# usage: preflight.sh MATLAB_ROOT OUT_DIR
set -euo pipefail
root="$(cd "$1" && pwd -P)"
out="$(cd "$2" && pwd -P)"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
provider="$root/bin/glnxa64/mkl.so"
refuse() { printf 'PREFLIGHT_ABI_REFUSED: %s\n' "$1" > "$out/preflight_result.txt"; echo "preflight refused: $1" >&2; exit 1; }
test -f "$provider" || refuse "no mkl.so at $provider"
scratch="$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/cpm-preflight.XXXXXX")"
trap 'rm -rf -- "${scratch:?}"' EXIT
cc -O1 -std=gnu11 -Wall -Wextra -DCPM_PREFLIGHT -o "$scratch/mkl_preflight" "$here/mkl_probe.c" -ldl || refuse "standalone probe did not compile"
# The only things set for the process: the loader path MATLAB's own launcher gives it for these
# libraries (mkl.so needs its sibling libraries, libiomp5 among them) and the two MKL variables
# of the run. No LD_PRELOAD, MKL_VERBOSE, MKL_DOMAIN_NUM_THREADS or any other variable.
libpath="$root/bin/glnxa64:$root/sys/os/glnxa64"
{
  printf 'provider=%s\nLD_LIBRARY_PATH=%s\n' "$provider" "$libpath"
  printf 'run a: PATH=/usr/bin:/bin LC_ALL=C MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_CBWR=AUTO\n'
  printf 'run b: PATH=/usr/bin:/bin LC_ALL=C MKL_NUM_THREADS=2 OMP_NUM_THREADS=2 MKL_CBWR=COMPATIBLE\n'
  printf 'command: env -i <the variables above> mkl_preflight MATLAB_ROOT PROVIDER BEFORE.tsv AFTER.tsv\n'
  printf 'unset: LD_PRELOAD MKL_VERBOSE MKL_DOMAIN_NUM_THREADS KMP_* every other variable\n'
} > "$out/preflight-env.txt"
env -i PATH=/usr/bin:/bin LC_ALL=C LD_LIBRARY_PATH="$libpath" ldd "$provider" > "$out/preflight-ldd.txt" 2>&1 || refuse "ldd failed on mkl.so"
if grep -q 'not found' "$out/preflight-ldd.txt"; then refuse "mkl.so has an unresolved dependency (see preflight-ldd.txt)"; fi
# The exported getters of this very file, and their code, as records.
names='mkl_serv_get_max_threads|mkl_serv_domain_get_max_threads|mkl_serv_get_dynamic|MKL_Get_Version_String|MKL_CBWR_Get'
{
  objdump -T "$provider" | grep -E " ($names)\$" || true
  for symbol in mkl_serv_get_max_threads mkl_serv_domain_get_max_threads mkl_serv_get_dynamic MKL_CBWR_Get MKL_Get_Version_String; do
    printf '## disassembly %s\n' "$symbol"
    objdump -d --no-show-raw-insn --disassemble="$symbol" "$provider" | head -n 400 || true
  done
} > "$out/preflight-objdump.txt" 2>&1
test "$(grep -cE "^[0-9a-f]+ +[gw] +DF .* ($names)\$" "$out/preflight-objdump.txt")" = 5 || refuse "the five getters are not all exported by mkl.so (see preflight-objdump.txt)"
: > "$out/preflight-dlopen.txt"
run_one() { # run threads cbwr
  printf '## run %s\n' "$1" >> "$out/preflight-dlopen.txt"
  if ! timeout 120 env -i PATH=/usr/bin:/bin LC_ALL=C LD_LIBRARY_PATH="$libpath" MKL_NUM_THREADS="$2" OMP_NUM_THREADS="$2" MKL_CBWR="$3" \
      "$scratch/mkl_preflight" "$root" "$provider" "$out/preflight-$1-before.tsv" "$out/preflight-$1-after.tsv" >> "$out/preflight-dlopen.txt" 2>&1; then
    refuse "run $1 did not complete: crash, timeout or dlopen failure (see preflight-dlopen.txt)"
  fi
}
run_one a 1 AUTO
run_one b 2 COMPATIBLE
python3 -B "$here/preflight_check.py" "$root" "$out"
