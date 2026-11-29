#!/usr/bin/env bash
# Chapter 9, the registry: find by name, the gateway's address only, heartbeats so a dead agent drops out.
# Run from the repo root: bash labs/ch09/run.sh 2>&1 | tee labs/ch09/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"

say "1. what is registered: every address is the gateway's"
tools python scripts/registry_show.py list

say "2. resolve by name, as Ask Fern and the FX agent do at start"
tools python scripts/registry_show.py resolve fx_agent a2a-agent
tools python scripts/registry_show.py resolve fx_rates_mcp mcp-server

say "3. try to register the FX agent's own address (around the gateway): refused"
tools python scripts/registry_show.py register-direct

say "4. stop the FX agent and watch it drop out (heartbeat every 10 s, time to live 30 s)"
dc stop fx_agent
tools python scripts/registry_show.py watch fx_agent a2a-agent 60

say "5. Ask Fern asks the registry before each call: a fixed reply, at once, with no call to a dead agent"
tools python scripts/ask.py "How much is 100 GBP in EUR?"
tools python scripts/registry_show.py list --all

say "6. start it again: it registers itself and is found by name"
dc up -d --wait fx_agent >/dev/null 2>&1; gw_refresh
wait_alive fx_agent a2a-agent
tools python scripts/registry_show.py list
tools python scripts/ask.py "How much is 100 GBP in EUR?"
