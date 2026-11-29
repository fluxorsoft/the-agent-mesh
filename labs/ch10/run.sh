#!/usr/bin/env bash
# Chapter 10, identity: a token per agent, what is inside it, short lifetimes, least privilege.
# Run from the repo root: bash labs/ch10/run.sh 2>&1 | tee labs/ch10/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"

say "1. open Ask Fern's and the FX agent's tokens (signed, not encrypted: anyone holding one can read it)"
tools python scripts/jwt_show.py ask_fern fx_agent

say "2. the public half the gateway checks signatures with"
tools python -c "import json; k=json.load(open('local/secrets/gateway/jwks.json'))['keys'][0]; print({x: (v if len(v) < 20 else v[:16] + '...') for x, v in k.items()})"

say "3. an expired token (made an hour ago, for this lab only)"
tools_w python scripts/make_tokens.py --out local/secrets --expired ask_fern | grep expired
chmod -R a+rX local/secrets/id
tools python scripts/jwt_show.py ask_fern-expired

say "4. each agent sees only its own token"
for s in ask_fern fx_agent; do echo "$s: $(dc exec -T "$s" ls /run/mesh/id)  (sub in it: $(dc exec -T "$s" python -c "
import base64, json; t = open('/run/mesh/id/token.jwt').read().split('.')[1]; print(json.loads(base64.urlsafe_b64decode(t + '==='))['sub'])"))"; done

say "5. least privilege, as the gateway's rules say it (gateway/agentgateway.yaml)"
grep -nE "^\s+- name: (a2a|mcp)|allow:" gateway/agentgateway.yaml

say "6. refresh every token (new 8-hour lifetime); the agents read the file on every call, no restart"
tools_w python scripts/make_tokens.py --out local/secrets | grep identity
chmod -R a+rX local/secrets/id
tools python scripts/ask.py "How much is 100 GBP in EUR?"
