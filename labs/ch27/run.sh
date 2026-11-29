#!/usr/bin/env bash
# Chapter 27, end to end on both paths: the red-team set and the normal questions against the finished local mesh
# (full profile: Presidio + UK recognisers, LLM Guard, the link check, Gemini free tier) and the finished managed
# mesh (Agent Runtime, Agent Gateway with Model Armor, Gemini on Vertex AI). One table each.
#   bash labs/ch27/run.sh [local|cloud] 2>&1 | tee labs/ch27/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"
PART=${1:-both}
if [ "$PART" != cloud ]; then
  say "LOCAL: the open-source mesh ($(getenv MESH_PROFILE) profile, guard engines $(getenv GUARD_ENGINES), model alias $(getenv MODEL_ALIAS))"
  tools python redteam/run_redteam.py --engines presidio,llmguard,urls --runs 1 --e2e --out /tmp/redteam-local.json \
    | sed -n '/end to end/,$p'
fi
if [ "$PART" != local ]; then
  . cloud/lib.sh
  say "CLOUD: the managed mesh (Ask Fern and the FX agent on Agent Runtime, Model Armor on the egress gateway, $MODEL)"
  "$PY" cloud/redteam_cloud.py --direct --out "$STATE/redteam-ch27.json" | mask
fi
