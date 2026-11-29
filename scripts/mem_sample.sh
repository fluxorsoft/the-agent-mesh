#!/usr/bin/env bash
# Measure the mesh's memory while it answers a question: samples `docker stats` every 2 s, prints each
# container's peak and the total of the peaks.
#   bash scripts/mem_sample.sh "How much is 100 GBP in EUR?"
set -euo pipefail
. "$(dirname "$0")/lib.sh"
Q=${1:-How much is 100 GBP in EUR?}
OUT=$(mktemp)
( for _ in $(seq 1 60); do docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' >> "$OUT" 2>/dev/null; sleep 2; done ) &
SP=$!
tools python scripts/ask.py "$Q" 2>/dev/null | grep -E "^A:|\[" | cut -c1-120 || true
sleep 10; kill "$SP" 2>/dev/null || true; wait "$SP" 2>/dev/null || true
awk '{
  v=$2; u=v; gsub(/[0-9.]/,"",u); gsub(/[A-Za-z]/,"",v);
  m = (u=="GiB") ? v*1024 : (u=="MiB") ? v : (u=="KiB") ? v/1024 : v/1048576;
  n=$1; if (n ~ /^mesh-tools-run/ || n ~ /^tools-run/) next; sub(/^mesh-/,"",n); sub(/-1$/,"",n);
  if (m>p[n]) p[n]=m
} END { for (n in p) { printf "%-14s %7.0f MiB\n", n, p[n]; t+=p[n] }; printf "%-14s %7.0f MiB (%.1f GiB)\n", "total", t, t/1024 }' "$OUT" | sort -k2 -n -r
rm -f "$OUT"
