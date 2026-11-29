#!/usr/bin/env bash
# Chapter 8, Ask Fern the orchestrator: a local tool, the FX agent over A2A, and the fixed reply when it is down.
# Run from the repo root: bash labs/ch08/run.sh 2>&1 | tee labs/ch08/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"

say "1. branch hours: the local branch_info tool, no other agent involved"
tools python scripts/ask.py "What time does the Leeds branch open?"

say "2. a how-to question: branch_info again"
tools python scripts/ask.py "How do I report a lost card?"

say "3. an exchange rate: Ask Fern calls the FX agent over A2A, the FX agent calls the MCP tool"
tools python scripts/ask.py "How much is 100 GBP in EUR?"

say "4. the FX agent is down: Ask Fern must not invent a rate"
dc stop fx_agent
tools python scripts/ask.py "How much is 100 GBP in EUR?"

say "5. the FX agent is back"
dc up -d --wait fx_agent >/dev/null 2>&1; gw_refresh
wait_alive fx_agent a2a-agent
tools python scripts/ask.py "How much is 100 GBP in EUR?"
