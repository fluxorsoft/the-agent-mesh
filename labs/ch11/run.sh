#!/usr/bin/env bash
# Chapter 11, the agent gateway: who may call whom, live (200 / 403 / 401), and what the customer sees.
# Run from the repo root: bash labs/ch11/run.sh 2>&1 | tee labs/ch11/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"
[ -f local/secrets/id/ask_fern-expired/token.jwt ] || { tools_w python scripts/make_tokens.py --out local/secrets --expired ask_fern >/dev/null; chmod -R a+rX local/secrets/id; }

say "1. the policy table: each identity against each listener"
tools python scripts/gateway_policy_test.py

say "2. what the gateway logged for those calls (identity, listener, status, reason)"
sleep 2
dc logs --no-log-prefix --since 20s agentgateway 2>/dev/null | tools python scripts/agw_log.py

say "3. Ask Fern started with the wrong identity (the FX agent's token): what the customer sees"
cp local/secrets/id/ask_fern/token.jwt /tmp/ask_fern.jwt.keep
cp local/secrets/id/fx_agent/token.jwt local/secrets/id/ask_fern/token.jwt
tools python scripts/ask.py "How much is 100 GBP in EUR?" || true
sleep 2
dc logs --no-log-prefix --since 60s agentgateway 2>/dev/null | tools python scripts/agw_log.py | grep "status=403" | tail -3
cp /tmp/ask_fern.jwt.keep local/secrets/id/ask_fern/token.jwt && rm -f /tmp/ask_fern.jwt.keep
echo "(Ask Fern's own token is back)"

say "4. a gateway only protects what cannot go around it: inside this Compose network the FX agent's port answers anyone"
tools python -c "import httpx; r = httpx.get('http://fx-agent:8081/.well-known/agent-card.json'); print('direct to fx-agent:8081 with no token -> HTTP', r.status_code)"
echo "(in production a network policy allows only the gateway to reach the agents; see the chapter)"
