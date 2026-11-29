#!/usr/bin/env bash
# Chapter 26, day two on the managed path: an upgrade that must be rolled back, a retired model, an agent that
# goes quiet, a guardrail that starts failing. Each one: what breaks, what the customer sees, the fix.
#   bash cloud/26_day_two.sh [upgrade|model|quiet|guard ...]    (no argument: all four, about 35 minutes)
set -euo pipefail
. "$(dirname "$0")/lib.sh"
cd "$REPO"
DP() { "$PY" cloud/deploy.py "$@" 2>&1 | grep -v -i -E "warn|^\s*$" | mask; }
ASK() { "$PY" cloud/ask.py "$@" | mask || true; }
STEPS=${*:-upgrade model quiet guard}

upgrade() {
  say "A1. a pin upgrade: google-genai 2.34.0 -> 3.6.1 (the newest release today)"
  CAND=cloud/runtime/requirements-candidate.txt
  sed 's/^google-genai==2.34.0/google-genai==3.6.1/' cloud/runtime/requirements.txt > "$CAND"
  diff cloud/runtime/requirements.txt "$CAND" | sed 's/^/  /' || true
  say "A2. the pull-request check that resolves the pins (pr-checks.yml) catches it before any deploy"
  python3 -m venv /tmp/resolve-venv >/dev/null && /tmp/resolve-venv/bin/pip install -q --upgrade pip >/dev/null
  if /tmp/resolve-venv/bin/pip install --dry-run --quiet --ignore-installed -r "$CAND" > /tmp/resolve.log 2>&1; then
    echo "  resolves"; else echo "  does NOT resolve:"; grep -E "conflict|requires|ResolutionImpossible|depends on" /tmp/resolve.log | head -6 | sed 's/^/    /'; fi
  say "A3. deployed anyway (as if the check were skipped): what does Agent Runtime do?"
  t=$(now)
  RUNTIME_REQUIREMENTS="$CAND" DP update fx_agent | tail -4 || true
  echo "  update returned after $(( $(now) - t )) s"
  say "A4. is the FX agent still answering, and on which build?"
  ASK fx_agent "Convert 10 GBP to EUR"
  say "A5. roll back: the pinned file again (what main holds), and the candidate deleted"
  rm -f "$CAND"
  t=$(now); DP update fx_agent | tail -2; echo "  ($(( $(now) - t )) s)"
  ASK --wait fx_agent "Convert 10 GBP to EUR"
}

model() {
  say "B1. a retired model: fx_agent on gemini-2.5-flash (Vertex AI now answers 404 for it)"
  t=$(now); DP set-env fx_agent MODEL=gemini-2.5-flash | tail -1; echo "  ($(( $(now) - t )) s)"
  say "B2. what the customer sees: the FX question gets the fixed reply; Ask Fern's own questions still work"
  ASK ask_fern "How much is 100 GBP in EUR?"
  ASK ask_fern "What time does the Leeds branch open?"
  sleep 15
  id=$("$PY" -c "import json; print(json.load(open('$STATE/fx_agent.json'))['name'].rsplit('/',1)[1])")
  echo "  fx_agent's log:"
  gcloud logging read "resource.type=\"aiplatform.googleapis.com/ReasoningEngine\" AND resource.labels.reasoning_engine_id=\"$id\" AND textPayload:\"404\"" \
    --limit 1 --freshness 10m --format='value(textPayload)' | cut -c1-200 | sed 's/^/    /' | mask
  say "B3. the fix: back to a current model"
  t=$(now); DP set-env fx_agent MODEL="$MODEL" | tail -1; echo "  ($(( $(now) - t )) s)"
  ASK --wait ask_fern "How much is 100 GBP in EUR?"
}

quiet() {
  say "C1. fx_agent goes quiet: its engine is deleted (an outage, a bad teardown, a team that moved on)"
  DP delete fx_agent
  t=$(now)
  for _ in $(seq 1 30); do
    gcloud agent-registry agents list --location "$REGION" --format='value(displayName)' | grep -qx fx_agent || break; sleep 5; done
  echo "  Agent Registry no longer lists fx_agent after $(( $(now) - t )) s"
  say "C2. what the customer sees: the fixed reply at once, with no call (Ask Fern checks the registry first)"
  ASK ask_fern "How much is 100 GBP in EUR?"
  ASK ask_fern "What time does the Leeds branch open?"
  say "C3. bring it back: a NEW engine is a NEW identity, so every grant is made again"
  t=$(now); DP create fx_agent
  FX=$(principal fx_agent)
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="$FX" --role=roles/agentregistry.viewer --condition=None --quiet >/dev/null 2>&1
  gcloud run services add-iam-policy-binding "$MCP_SERVICE" --region "$REGION" --member="$FX" --role=roles/run.invoker --quiet >/dev/null 2>&1
  DP grant-invoke ask_fern fx_agent
  if [ -n "$(gcloud beta network-services agent-gateways list --location "$REGION" --format='value(name)' 2>/dev/null)" ]; then
    DP bind-gateway fx_agent | grep -v agent_gateway_config
  fi
  echo "  fx_agent recreated, granted and bound in $(( $(now) - t )) s"
  ASK --wait fx_agent "Convert 1 GBP to EUR"
  say "C4. Ask Fern still holds the old engine's address (resolved when it started): it must start again"
  ASK ask_fern "How much is 100 GBP in EUR?"
  t=$(now); DP update ask_fern | tail -1; echo "  ($(( $(now) - t )) s)"
  ASK --wait ask_fern "How much is 100 GBP in EUR?"
}

guard() {
  say "D1. the guardrail fails: the Model Armor template the gateway uses is deleted"
  gcloud model-armor templates delete "$MA_TEMPLATE" --location "$REGION" --quiet >/dev/null 2>&1 && echo "  template deleted"
  sleep 30
  say "D2. a harmless question: the gateway cannot check it, so it refuses it (failOpen: false)"
  ASK ask_fern "What time does the Leeds branch open?"
  ASK ask_fern "How much is 100 GBP in EUR?"
  say "D3. the fix: the template again (the extension finds it by name)"
  gcloud model-armor templates create "$MA_TEMPLATE" --location "$REGION" \
    --pi-and-jailbreak-filter-settings-enforcement=enabled --pi-and-jailbreak-filter-settings-confidence-level=MEDIUM_AND_ABOVE \
    --malicious-uri-filter-settings-enforcement=enabled --basic-config-filter-enforcement=enabled >/dev/null 2>&1 && echo "  template created"
  for i in $(seq 1 12); do
    out=$("$PY" cloud/ask.py ask_fern "What time does the Leeds branch open?" 2>/dev/null || true)
    echo "$out" | grep -q "09:00" && { echo "  answered again after about $(( i * 20 )) s"; break; }; sleep 20; done
  ASK ask_fern "What time does the Leeds branch open?"
  "$PY" cloud/redteam_cloud.py --ids card,malicious_url | mask
}

for s in $STEPS; do "$s"; done
