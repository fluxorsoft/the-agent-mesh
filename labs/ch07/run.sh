#!/usr/bin/env bash
# Chapter 7, the FX agent over A2A: read its agent card and send it a message with a2a-cli, through the gateway.
# Run from the repo root: bash labs/ch07/run.sh 2>&1 | tee labs/ch07/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"
bash scripts/get_a2a_cli.sh
A2A=(.tools/a2a --ca-cert local/secrets/trust/ca.crt)   # trust the lab CA that signed the gateway's certificate
TOKEN=$(cat local/secrets/id/ask_fern/token.jwt)        # Ask Fern's identity (read into a variable, never printed)

say "1. the FX agent's card, through the gateway, as ask_fern"
"${A2A[@]}" card get https://localhost:3001 --auth "Bearer $TOKEN"

say "2. send it a message (A2A JSON-RPC): the task, the MCP tool call and the answer"
t=$(now)
"${A2A[@]}" send -a https://localhost:3001 --auth "Bearer $TOKEN" "How much is 100 GBP in EUR?"
echo "(took $(( $(now) - t )) s)"

say "3. the same without a token: the gateway refuses (401)"
"${A2A[@]}" card get https://localhost:3001 2>&1 | head -3 || true

say "4. ADK refuses plain http to a remote agent that is not on loopback; https with the token works"
tools python scripts/a2a_http_refused.py 2>&1 | grep -v "^Failed to resolve"
