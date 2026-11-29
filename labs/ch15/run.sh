#!/usr/bin/env bash
# Chapter 15, one trace across every agent: Ask Fern -> A2A -> FX agent -> MCP -> the rates API, one trace id.
# Needs the full profile (Phoenix). Run from the repo root: bash labs/ch15/run.sh 2>&1 | tee labs/ch15/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"
[ "$(getenv MESH_PROFILE)" = full ] || { echo "Phoenix runs in the full profile: bash scripts/up.sh --full"; exit 1; }

say "1. one question that crosses every hop"
tools python scripts/ask.py "How much is 100 GBP in EUR?"
sleep 8   # the exporters send spans in batches

say "2. the trace in Phoenix, as a tree (bookkeeping spans folded; counts are for the whole trace)"
tools python scripts/trace_tree.py --contains "execute_tool fx_agent"

say "3. prompts in traces: with ADK's defaults, do any spans hold the customer's words?"
tools python scripts/trace_tree.py --contains "execute_tool fx_agent" --grep "100 GBP" | sed -n '/spans hold/,$p'

say "4. the same with content capture switched on (CAPTURE_CONTENT=SPAN_ONLY): a bank must decide what it keeps"
CAPTURE_CONTENT=SPAN_ONLY dc up -d --wait ask_fern >/dev/null 2>&1; wait_fern
tools python scripts/ask.py "How much is 100 GBP in EUR?" | tail -1
sleep 8
tools python scripts/trace_tree.py --contains "execute_tool fx_agent" --grep "100 GBP" | sed -n '/spans hold/,$p'
dc up -d --wait ask_fern >/dev/null 2>&1; wait_fern
echo "(Ask Fern back to the default: no content in spans)"
