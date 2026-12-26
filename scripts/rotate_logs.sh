#!/usr/bin/env bash
# Rotate logs/*.log once they exceed LOG_MAX_BYTES, keeping LOG_KEEP old copies.
# Copy-then-truncate: launchd keeps the files open in append mode.
set -euo pipefail
dir="${1:-$(cd "$(dirname "$0")/.." && pwd)/logs}"
max=${LOG_MAX_BYTES:-10485760}
keep=${LOG_KEEP:-3}
for log in "$dir"/*.log; do
  [ -f "$log" ] || continue
  [ "$(wc -c < "$log")" -gt "$max" ] || continue
  for ((i = keep - 1; i >= 1; i--)); do
    [ -f "$log.$i" ] && mv "$log.$i" "$log.$((i + 1))"
  done
  cp "$log" "$log.1"
  : > "$log"
done
