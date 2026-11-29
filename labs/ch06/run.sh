#!/usr/bin/env bash
# Chapter 6, the FX rates MCP server: talk to it on its own, with no agent and no model.
# Run from the repo root: bash labs/ch06/run.sh 2>&1 | tee labs/ch06/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"

say "1. list the tools, convert 100 GBP to EUR, then ask for a currency that does not exist"
dc exec -T fx_rates_mcp python -m fx_rates_mcp.try_it

say "2. the tool did the arithmetic: rate x amount, rounded to 2 places (the model only words it)"
dc exec -T fx_rates_mcp python -c "
from fx_rates_mcp.server import get_exchange_rate
r = get_exchange_rate.fn('GBP', 'EUR', 100) if hasattr(get_exchange_rate, 'fn') else get_exchange_rate('GBP', 'EUR', 100)
print(r, '| check:', round(r['amount'] * r['rate'], 2) == r['converted'])" 2>/dev/null | grep -v "^\[INFO\]"

say "3. the same server from outside the mesh: only through the gateway, and only with a token"
curl -s -o /dev/null -w 'POST https://localhost:3002/mcp with no token -> HTTP %{http_code}\n' \
  --cacert local/secrets/trust/ca.crt -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"lab","version":"1"}}}' \
  https://localhost:3002/mcp
