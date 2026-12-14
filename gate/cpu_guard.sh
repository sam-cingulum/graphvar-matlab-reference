#!/usr/bin/env bash
# Exact-model CPU guard: record CPU provenance, then refuse (exit 86) anything but an AMD EPYC 7763 or 9V45.
# The rule is the CPM harness's (V1433 workflow): the model name must be exactly "AMD EPYC 7763" or
# "AMD EPYC 9V45", optionally followed by space-separated plain words ("64-Core Processor"). A prefix match
# such as tools/cpu_gate.sh's '^AMD EPYC .*(7763|9V45)' would also accept "AMD EPYC 77630" or
# "AMD EPYC 9V45X"; this does not. Every CPU line lscpu prints must name the same model.
#
# usage: cpu_guard.sh RECORD_FILE   (RECORD_FILE is created or appended to)
set -euo pipefail
out="${1:?usage: cpu_guard.sh RECORD_FILE}"
mkdir -p "$(dirname "$out")"
info="$(lscpu)"
{
  echo "GitHub run=${GITHUB_RUN_ID-} attempt=${GITHUB_RUN_ATTEMPT-} sha=${GITHUB_SHA-} job=${GITHUB_JOB-}"
  printf '%s\n' "$info"
  uname -a
} >> "$out"
models="$(printf '%s\n' "$info" | sed -n 's/^Model name:[[:space:]]*//p' | sort -u)"
count="$(printf '%s' "$models" | grep -c . || true)"
if [ "$count" != 1 ]; then
  echo "CPU rejected: expected exactly one model name, lscpu gave $count" >&2
  exit 86
fi
if ! printf '%s' "$models" | grep -Eqx 'AMD EPYC (7763|9V45)( [A-Za-z0-9-]+)*'; then
  echo "CPU rejected: $models" >&2
  exit 86
fi
echo "CPU approved: $models" | tee -a "$out"
