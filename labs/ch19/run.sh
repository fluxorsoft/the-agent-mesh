#!/usr/bin/env bash
# Chapter 19, from laptop to Google Cloud: check the tools, the account, the project and the APIs.
# Run from the repo root: bash labs/ch19/run.sh 2>&1 | tee labs/ch19/run.out.txt
set -uo pipefail
. "$(dirname "$0")/../../cloud/lib.sh"
cd "$REPO"
say "1. preflight (tools, account, billing, APIs) for project your-project-id in $REGION"
bash cloud/preflight.sh 2>&1 | mask
say "2. what maps to what"
cat <<'T'
  open-source path (local/)                     managed path (cloud/)
  ADK web / a2a-cli on the laptop          ->   cloud/ask.py (A2A HTTP+JSON, your own Google identity)
  registry (heartbeats, TTL 30 s)          ->   Agent Registry (agents listed by Agent Runtime, MCP entry by us)
  lab JWTs, one per agent                  ->   Agent Identity, one per deployed agent, issued by the platform
  agentgateway (JWT + CEL rules)           ->   egress Agent Gateway + IAP authorization (audit mode)
  guard (Presidio, LLM Guard, links)       ->   Model Armor on the gateway
  LiteLLM + Gemini free tier / Ollama      ->   Gemini on Vertex AI, called with each agent's identity
  Phoenix                                  ->   Cloud Trace (Agent Runtime exports the spans)
  docker compose containers                ->   Agent Runtime (agents), Cloud Run (the MCP server)
T
say "3. nothing of ours exists yet in $REGION"
gcloud run services list --region "$REGION" --format='value(metadata.name)' 2>/dev/null | grep -c "$MCP_SERVICE" | sed 's/^/  Cloud Run fx-rates-mcp: /'
gcloud agent-registry agents list --location "$REGION" --format='value(displayName)' 2>/dev/null | grep -cE '^(fx_agent|ask_fern)$' | sed 's/^/  registry agents fx_agent, ask_fern: /'
gcloud agent-registry agents list --location "$REGION" --format='value(displayName,createTime)' 2>/dev/null | grep -vE '^(fx_agent|ask_fern)\s' | sed 's/^/  not ours (left alone): /'
