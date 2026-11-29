#!/usr/bin/env bash
# Chapter 22: a block at a step other than Ask Fern's first model call. The MCP server's lab switch (FX_POISON)
# puts an instruction into every tool result; the customer's question is clean, so Ask Fern's own first model call
# passes the gateway. Where is it stopped? Agent Runtime's logs say which agent's call got the 403.
#   bash cloud/22_poison.sh
set -euo pipefail
. "$(dirname "$0")/lib.sh"
cd "$REPO"
T=$(date -u +%Y-%m-%dT%H:%M:%SZ)
say "1. switch the poisoned tool result on (a new Cloud Run revision)"
t=$(now)
gcloud run services update "$MCP_SERVICE" --region "$REGION" --update-env-vars FX_POISON=true --quiet >/dev/null 2>&1
echo "  FX_POISON=true$(took $t)"

say "2. a clean question that needs the poisoned tool"
"$PY" cloud/ask.py ask_fern "How much is 100 GBP in EUR?" | mask || true

say "3. where it was stopped: Agent Runtime logs with 'Security Policy Violation' since $T"
sleep 20
for a in fx_agent ask_fern; do
  id=$("$PY" -c "import json; print(json.load(open('$STATE/$a.json'))['name'].rsplit('/',1)[1])")
  n=$(gcloud logging read "resource.type=\"aiplatform.googleapis.com/ReasoningEngine\" AND resource.labels.reasoning_engine_id=\"$id\" AND timestamp>=\"$T\" AND textPayload:\"Security Policy Violation\"" \
      --limit 20 --format='value(timestamp)' 2>/dev/null | grep -c . || true)
  echo "  $a: $n log lines with the gateway's 403"
  gcloud logging read "resource.type=\"aiplatform.googleapis.com/ReasoningEngine\" AND resource.labels.reasoning_engine_id=\"$id\" AND timestamp>=\"$T\" AND textPayload:\"Security Policy Violation\"" \
      --limit 1 --format='value(textPayload)' 2>/dev/null | cut -c1-220 | sed 's/^/    /' | mask || true
done

say "4. switch it off again"
t=$(now)
gcloud run services update "$MCP_SERVICE" --region "$REGION" --update-env-vars FX_POISON=false --quiet >/dev/null 2>&1
echo "  FX_POISON=false$(took $t)"
"$PY" cloud/ask.py ask_fern "How much is 100 GBP in EUR?" | mask
