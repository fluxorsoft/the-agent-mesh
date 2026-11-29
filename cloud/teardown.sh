#!/usr/bin/env bash
# Delete everything the managed path created, in an order that works, then list what is left.
# Independent deletes run in parallel (the gateway and the two policies take about 2 to 5 minutes each).
#   bash cloud/teardown.sh
set -uo pipefail
. "$(dirname "$0")/lib.sh"
cd "$REPO"
T0=$(now)
quiet() { "$@" >/dev/null 2>&1; }
q() { quiet gcloud "$@" --quiet; }

say "1. the agents (Agent Runtime engines; their Agent Registry entries go with them)"
for a in ask_fern fx_agent; do [ -f "$STATE/$a.json" ] && { "$PY" cloud/deploy.py delete "$a" 2>&1 | grep -E "deleted|Error" & }; done
wait

say "2. the gateway's policies, then its extensions, then the gateway"
for p in "$MA_POLICY" "$IAP_POLICY"; do   # retried: one delete can fail while the other is still running
  ( for _ in 1 2 3 4; do q beta network-security authz-policies delete "$p" --location "$REGION" && break; sleep 30; done ) &
done
wait; echo "  policies deleted ($(( $(now) - T0 )) s)"
q beta service-extensions authz-extensions delete "$MA_EXTENSION" --location "$REGION" &
q beta service-extensions authz-extensions delete "$IAP_EXTENSION" --location "$REGION" &
wait; echo "  extensions deleted"
q beta network-services agent-gateways delete "$GATEWAY_NAME" --location "$REGION"; echo "  gateway deleted ($(( $(now) - T0 )) s)"

say "3. Model Armor template, the registry entry, Cloud Run"
q model-armor templates delete "$MA_TEMPLATE" --location "$REGION" && echo "  template deleted"
curl -s -o /dev/null -w '%{http_code}' -X DELETE -H "Authorization: Bearer $(gcloud auth print-access-token)" \
  -H "x-goog-user-project: $PROJECT_ID" \
  "https://dlp.googleapis.com/v2/projects/$PROJECT_ID/locations/$REGION/inspectTemplates/fern-uk-bank-details" \
  | grep -q 200 && echo "  inspect template deleted (chapter 22's UK step)"
q agent-registry services delete "$MCP_SERVICE" --location "$REGION" && echo "  registry entry deleted"
q run services delete "$MCP_SERVICE" --region "$REGION" && echo "  Cloud Run service deleted"

say "4. the grants this run made"
PN=$(tr -d '' < "$PN_CACHE")
if [ -f "$STATE/granted-run-builder" ]; then
  q projects remove-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$PN-compute@developer.gserviceaccount.com" \
    --role=roles/run.builder --condition=None && rm -f "$STATE/granted-run-builder" && echo "  run.builder removed"
fi
if [ -f "$STATE/project-grants" ]; then
  tr -d '' < "$STATE/project-grants" | sort -u | while read -r m r; do
    q projects remove-iam-policy-binding "$PROJECT_ID" --member="$m" --role="$r" --condition=None; done
  rm -f "$STATE/project-grants"; echo "  Model Armor roles removed"
fi
# grants to the agents' own identities: remove every project binding to an Agent Identity this project still has
gcloud projects get-iam-policy "$PROJECT_ID" --format=json | "$PY" -c "
import json,sys
for b in json.load(sys.stdin)['bindings']:
    for m in b['members']:
        if 'agents.global' in m and '/reasoningEngines/' in m: print(m, b['role'])" | tr -d '' | while read -r m r; do  # CR: Windows Python
  q projects remove-iam-policy-binding "$PROJECT_ID" --member="$m" --role="$r" --condition=None && echo "  removed $r from a deleted agent's identity"
done

say "5. the build leftovers this run created"
if [ "$(cat "$STATE/ar-existed" 2>/dev/null)" = no ]; then
  q artifacts repositories delete cloud-run-source-deploy --location "$REGION" && echo "  Artifact Registry repo cloud-run-source-deploy deleted"
fi
if [ "$(cat "$STATE/bucket-existed" 2>/dev/null)" = no ]; then
  q storage rm -r "gs://run-sources-$PROJECT_ID-$REGION" && echo "  bucket run-sources-...-$REGION deleted"
fi

say "6. what is left in $REGION (every line should say 0)"
cnt() { printf '  %-34s %s\n' "$1" "$(eval "$2" 2>/dev/null | grep -c . )"; }
cnt "Agent Runtime engines" "\"$PY\" -c \"import agentplatform,os; c=agentplatform.Client(project=os.environ['PROJECT_ID'],location=os.environ['REGION']); [print(r.api_resource.name) for r in c.runtimes.list()]\""
cnt "agent gateways" "gcloud beta network-services agent-gateways list --location $REGION --format='value(name)'"
cnt "authz policies" "gcloud beta network-security authz-policies list --location $REGION --format='value(name)'"
cnt "authz extensions" "gcloud beta service-extensions authz-extensions list --location $REGION --format='value(name)'"
cnt "Model Armor templates" "gcloud model-armor templates list --location $REGION --format='value(name)'"
cnt "Agent Registry services" "gcloud agent-registry services list --location $REGION --format='value(name)'"
cnt "Agent Registry MCP servers" "gcloud agent-registry mcp-servers list --location $REGION --format='value(name)'"
cnt "Agent Registry agents (ours)" "gcloud agent-registry agents list --location $REGION --format='value(displayName)' | grep -E '^(fx_agent|ask_fern)$'"
cnt "Cloud Run services" "gcloud run services list --region $REGION --format='value(metadata.name)'"
cnt "Artifact Registry repos (ours)" "gcloud artifacts repositories list --location $REGION --format='value(name)' | grep -x cloud-run-source-deploy"
cnt "DLP inspect templates (ours)" "curl -s -H 'x-goog-user-project: $PROJECT_ID' -H \"Authorization: Bearer \$(gcloud auth print-access-token)\" https://dlp.googleapis.com/v2/projects/$PROJECT_ID/locations/$REGION/inspectTemplates | grep -o 'inspectTemplates/fern-uk-bank-details'"
cnt "IAM bindings to agent identities" "gcloud projects get-iam-policy $PROJECT_ID --format=json | grep -c 'reasoningEngines/'| grep -v '^0$'"
echo "  (the platform's own project-wide grant to every agent in the project, roles/aiplatform.agentDefaultAccess on"
echo "   a principalSet, is left as the platform made it: it gives nothing while no agent exists)"
echo "teardown done in $(( $(now) - T0 )) s"
