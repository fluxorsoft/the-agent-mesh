#!/usr/bin/env bash
# Chapter 21: fx_agent and ask_fern on Agent Runtime, each with its own Agent Identity, small limits, and only the
# grants it needs. Then wait for the grants to spread before the first call.
#   bash cloud/21_agents.sh
set -euo pipefail
. "$(dirname "$0")/lib.sh"
cd "$REPO"

say "1. fx_agent: build from source, 1 vCPU / 2 GiB, scale to zero, Agent Identity"
"$PY" cloud/deploy.py create fx_agent 2>&1 | grep -v -E "Warning|warn\(|^\s*$" | mask
FX=$(principal fx_agent)

say "2. fx_agent's grants: read Agent Registry, call the MCP server on Cloud Run (nothing else)"
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="$FX" --role=roles/agentregistry.viewer \
  --condition=None --quiet >/dev/null 2>&1 && echo "  roles/agentregistry.viewer (project)  -> fx_agent"
gcloud run services add-iam-policy-binding "$MCP_SERVICE" --region "$REGION" --member="$FX" \
  --role=roles/run.invoker --quiet >/dev/null 2>&1 && echo "  roles/run.invoker on $MCP_SERVICE    -> fx_agent"

say "3. ask_fern"
"$PY" cloud/deploy.py create ask_fern 2>&1 | grep -v -E "Warning|warn\(|^\s*$" | mask
FERN=$(principal ask_fern)

say "4. ask_fern's grants: read Agent Registry, call fx_agent (on that one engine only)"
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="$FERN" --role=roles/agentregistry.viewer \
  --condition=None --quiet >/dev/null 2>&1 && echo "  roles/agentregistry.viewer (project)  -> ask_fern"
"$PY" cloud/deploy.py grant-invoke ask_fern fx_agent | sed 's/^/  /'

say "5. the project-level grants to agent identities: our two, and the one the platform made for every agent"
gcloud projects get-iam-policy "$PROJECT_ID" --format=json | "$PY" -c "
import json,sys
for b in json.load(sys.stdin)['bindings']:
    for m in b['members']:
        if 'agents.global' in m: print('  ', b['role'], '->', m)" | mask

say "6. wait for the grants to spread (a brand-new identity's calls fail for one to two minutes)"
"$PY" cloud/ask.py --wait fx_agent "Convert 1 GBP to EUR" | mask
"$PY" cloud/ask.py --wait ask_fern "How much is 100 GBP in EUR?" | mask

say "7. the deployments"
"$PY" cloud/deploy.py show | mask
