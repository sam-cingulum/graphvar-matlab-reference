#!/usr/bin/env bash
# watch_nm2.sh LOG FILE...: the G2 timing smoke's nm2 record clock (not part of any compared output).
# drivers/ref_nm2.m times nothing per record and its source is not read (clean room), so this logs, every 0.5 s,
# "<epoch ns>\t<file>\t<inode>\t<bytes>" to LOG whenever a FILE's inode or size changed ("-" while it is absent).
# firstblind/g2-timing/outcomes.py turns the log into each small-world propensity record's write time
# (timing/nm2_records.tsv). It only stats the files: it never opens, reads or writes them.
# The workflow starts it in the background before the clean run and stops it by its PID before the outcomes step.
set -u
log=$1
shift
declare -A last
printf 'epoch_ns\tfile\tinode\tbytes\n' > "$log"
while :; do
  for f in "$@"; do
    now=$(stat -c '%i %s' -- "$f" 2>/dev/null || echo '- -')
    if [ "${last[$f]:-}" != "$now" ]; then
      last[$f]=$now
      printf '%s\t%s\t%s\t%s\n' "$(date +%s%N)" "$f" "${now% *}" "${now#* }" >> "$log"
    fi
  done
  sleep 0.5
done
