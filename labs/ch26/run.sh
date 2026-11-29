#!/usr/bin/env bash
# Chapter 26, running it day two, on both paths: a model that fails, an agent that goes quiet, a guardrail that
# fails, and (managed path) an upgrade that must be rolled back. See docs/runbook.md.
# Run from the repo root with the local mesh up (and, for part 2, the managed path deployed):
#   bash labs/ch26/run.sh [local|cloud] 2>&1 | tee labs/ch26/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"
PART=${1:-both}

if [ "$PART" != cloud ]; then
  say "LOCAL 1. a model that stops working: the FX agent on an alias whose model does not exist (mesh-broken)"
  MODEL_ALIAS=mesh-broken dc up -d --wait fx_agent >/dev/null 2>&1; gw_refresh; wait_alive fx_agent a2a-agent; sleep 5
  tools python scripts/ask.py "How much is 100 GBP in EUR?"
  sleep 20
  tools python scripts/spend_report.py --since-seconds 120 --calls | grep -E "fx-agent|key|total" || true
  echo "(LiteLLM fell back along the chain; the agent never saw the error. Back to $(getenv MODEL_ALIAS):)"
  dc up -d --wait fx_agent >/dev/null 2>&1; gw_refresh; wait_alive fx_agent a2a-agent

  say "LOCAL 2. an agent that goes quiet: fx_agent stopped; the registry drops it after its time to live"
  RP=$(getenv REGISTRY_PORT); RP=${RP:-8070}
  dc stop fx_agent >/dev/null 2>&1; t=$(now)
  while curl -sf -o /dev/null "http://127.0.0.1:$RP/entries/a2a-agent/fx_agent"; do sleep 2; done
  echo "  dropped from the registry after $(( $(now) - t )) s"
  tools python scripts/ask.py "How much is 100 GBP in EUR?"
  tools python scripts/ask.py "What time does the Leeds branch open?"
  dc start fx_agent >/dev/null 2>&1; dc up -d --wait fx_agent >/dev/null 2>&1; gw_refresh; wait_alive fx_agent a2a-agent
  tools python scripts/ask.py "How much is 100 GBP in EUR?"

  say "LOCAL 3. a guardrail that fails: the guard service stopped; Ask Fern fails closed"
  dc stop guard >/dev/null 2>&1
  tools python scripts/ask.py "What time does the Leeds branch open?"
  dc up -d --wait guard >/dev/null 2>&1
  tools python scripts/ask.py "What time does the Leeds branch open?"
fi

if [ "$PART" != local ]; then
  say "CLOUD: bash cloud/26_day_two.sh (an upgrade, a retired model, a quiet agent, a failing guardrail)"
  bash cloud/26_day_two.sh
fi
