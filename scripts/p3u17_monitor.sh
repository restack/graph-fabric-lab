#!/usr/bin/env bash
# Run one command inside the memory-capped scope it was started in and record what it used (P3-U17).
#
#   rtk proxy systemd-run --user --scope --quiet --unit=p3u17-<label> -p MemoryMax=15G -p MemorySwapMax=0 \
#       scripts/p3u17_monitor.sh <log.tsv> <tmpdir> -- uv run --frozen rnglab run experiments/<x>.yaml
#
# The command runs with TMPDIR=<tmpdir>, so htsim traces land there and not in /tmp. Every 30 s the log
# gets the scope's memory.current and memory.peak (bytes), the host MemAvailable (kB) and the size of
# <tmpdir> (bytes). At exit it gets the exit status, wall seconds and the scope's memory.peak.
# /usr/bin/time -v writes the largest single process's maximum RSS to <log.tsv>.time.
set -uo pipefail
if [ "$#" -lt 4 ] || [ "$3" != "--" ]; then
    echo "usage: $0 <log.tsv> <tmpdir> -- <command...>" >&2
    exit 2
fi
log=$1 tmp=$2
shift 3
mkdir -p "$tmp" "$(dirname "$log")"
cg=/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)
[ -r "$cg/memory.peak" ] || { echo "$0: no memory.peak in $cg; start me inside systemd-run --scope" >&2; exit 2; }

sample() {
    printf '%s\t%s\t%s\t%s\t%s\n' "$(date -u +%FT%TZ)" "$(cat "$cg/memory.current")" "$(cat "$cg/memory.peak")" \
        "$(awk '/^MemAvailable/ {print $2}' /proc/meminfo)" "$(du -sb "$tmp" 2>/dev/null | cut -f1)"
}

printf '# %s scope %s memory.max %s swap.max %s\n' "$*" "$cg" "$(cat "$cg/memory.max")" "$(cat "$cg/memory.swap.max")" >> "$log"
printf 'utc\tcurrent_bytes\tpeak_bytes\tmem_available_kb\ttmp_bytes\n' >> "$log"
sample >> "$log"
( while sleep 30; do sample >> "$log"; done ) &
sampler=$!
start=$(date +%s)
TMPDIR="$tmp" /usr/bin/time -v -o "$log.time" "$@"
status=$?
kill "$sampler" 2>/dev/null
sample >> "$log"
printf '# exit %s wall_s %s peak_bytes %s\n' "$status" "$(( $(date +%s) - start ))" "$(cat "$cg/memory.peak")" >> "$log"
exit "$status"
