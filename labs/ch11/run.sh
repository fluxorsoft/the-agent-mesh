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
dc logs --no-log-prefix --since 45s agentgateway 2>/dev/null | tools python scripts/agw_log.py

say "3. Ask Fern started with the wrong identity (the FX agent's token): what the customer sees"
cp local/secrets/id/ask_fern/token.jwt /tmp/ask_fern.jwt.keep
cp local/secrets/id/fx_agent/token.jwt local/secrets/id/ask_fern/token.jwt
tools python scripts/ask.py "How much is 100 GBP in EUR?" || true
sleep 2
dc logs --no-log-prefix --since 60s agentgateway 2>/dev/null | tools python scripts/agw_log.py | grep "status=403" | tail -3
cp /tmp/ask_fern.jwt.keep local/secrets/id/ask_fern/token.jwt && rm -f /tmp/ask_fern.jwt.keep
echo "(Ask Fern's own token is back)"

say "4. a gateway only protects what cannot go around it: try the agents' own ports from the front network"
ip_on() { docker inspect -f "{{(index .NetworkSettings.Networks \"mesh_$2\").IPAddress}}" "$(dc ps -q "$1")"; }
FX_IP=$(ip_on fx_agent fx_net); MCP_IP=$(ip_on fx_rates_mcp mcp_net)
echo "from the lab tools container (front network, where every service except the agents sits):"
tools python scripts/direct_call.py "$FX_IP" "$MCP_IP"
echo "from inside Ask Fern's own container:"
docker exec -i "$(dc ps -q ask_fern)" python - "$FX_IP" "$MCP_IP" < scripts/direct_call.py
echo "the one way in, the gateway, with Ask Fern's token:"
tools python scripts/direct_call.py --gateway
echo "the networks each service is on:"
for s in ask_fern guard litellm registry agentgateway fx_agent fx_rates_mcp; do
  printf '  %-13s %s\n' "$s" "$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$(dc ps -q "$s")" | sed 's/mesh_//g')"
done
echo "(fx_net and mcp_net are internal: no internet. registry, litellm and phoenix share them because fx_agent and"
echo " fx_rates_mcp call them; they could technically reach the agents' ports too. The gateway is the only caller.)"
