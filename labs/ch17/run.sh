#!/usr/bin/env bash
# Chapter 17, the AI gateway for the agents' model calls (LiteLLM): a key per agent, cost per agent, the fallback
# chain, and a rate limit that fails fast. Run from the repo root: bash labs/ch17/run.sh 2>&1 | tee labs/ch17/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"

say "1. teams and keys: one virtual key per agent (keys never printed)"
tools python scripts/litellm_keys.py

say "2. cost per agent for one full FX question"
tools python scripts/ask.py "How much is 100 GBP in EUR?"
sleep 20   # LiteLLM writes its spend log in batches
tools python scripts/spend_report.py --since-seconds 90

say "3. the fallback chain: a model that does not exist (mesh-broken) falls back to the free tier"
tools_w python scripts/burst.py --alias mesh-broken --key ask_fern --n 2

say "4. the same for a whole agent: the FX agent on mesh-broken still answers, and never sees an error"
MODEL_ALIAS=mesh-broken dc up -d --wait fx_agent >/dev/null 2>&1; gw_refresh
wait_alive fx_agent a2a-agent; sleep 5
tools python scripts/ask.py "How much is 100 GBP in EUR?"
sleep 20
tools python scripts/spend_report.py --since-seconds 120 --calls | grep -E "fx-agent|key|total" || true
dc up -d --wait fx_agent >/dev/null 2>&1; gw_refresh; wait_alive fx_agent a2a-agent
echo "(fx_agent back on $(getenv MODEL_ALIAS))"

say "5. a real 429: 25 requests in a burst on mesh-free; past the free tier's per-minute quota LiteLLM falls back"
tools_w python scripts/burst.py --alias mesh-free --key ask_fern --n 25

say "6. a looping agent on a key limited to 3 requests a minute: stall, or fail fast?"
sleep 60   # let the free tier's minute pass
tools_w python scripts/rate_limit_demo.py --turns 5
