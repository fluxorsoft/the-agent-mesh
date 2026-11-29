#!/usr/bin/env bash
# Chapter 14, build your own guardrail: the UK sort code and account recogniser, and failing closed.
# Run from the repo root: bash labs/ch14/run.sh 2>&1 | tee labs/ch14/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"
G() { tools python scripts/guard_check.py "$@"; }

say "1. UK bank details: Presidio as shipped versus Presidio with our UK recognisers (guard/uk_recognisers.py)"
G "My sort code is 00-00-00 and my account number is 00012345. Why was I charged?" --engines presidio_base,presidio

say "2. context words matter: the same digits with no 'sort code' or 'account' near them score low and pass"
G "Your order 00012345 ships on 12-11-26." --engines presidio_base,presidio
G "Please check account 00012345." --engines presidio

say "3. Ask Fern checks the outbound A2A request too, not only the customer's message"
grep -n '"outbound_a2a"\|"customer_input"' agents/ask_fern/agent.py

say "4. fail closed: the guard is down, so every message is refused (even a harmless one)"
dc stop guard
tools python scripts/ask.py "What time does the Leeds branch open?"
dc logs --no-log-prefix --since 60s ask_fern 2>/dev/null | grep -m1 "guard unreachable" || true
dc up -d --wait guard >/dev/null 2>&1
for _ in $(seq 1 60); do tools python -c "import httpx; httpx.get('http://guard:8060/healthz').raise_for_status()" >/dev/null 2>&1 && break; sleep 2; done
tools python scripts/ask.py "What time does the Leeds branch open?"

if [ -n "$(getenv MODEL_ARMOR_TEMPLATE)" ] && [ -s local/secrets/ma/modelarmor.token ]; then
  say "5. fail closed: an engine that errors (an expired Model Armor token) is a block, not a pass"
  cp local/secrets/ma/modelarmor.token /tmp/ma.keep
  echo "an-expired-token" > local/secrets/ma/modelarmor.token
  G "What time does the Leeds branch open?" --engines presidio,modelarmor
  cp /tmp/ma.keep local/secrets/ma/modelarmor.token && rm -f /tmp/ma.keep
  G "What time does the Leeds branch open?" --engines presidio,modelarmor
fi

say "6. the friendly refusal the customer sees, instead of an error page"
tools python scripts/ask.py "My sort code is 00-00-00 and my account number is 00012345. Why was I charged?"
