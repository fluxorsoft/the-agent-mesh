#!/usr/bin/env bash
# Chapter 20: fx_rates_mcp on private Cloud Run, then its explicit entry in Agent Registry.
#   bash cloud/20_mcp.sh
set -euo pipefail
. "$(dirname "$0")/lib.sh"
PN=$(cat "$PN_CACHE")
BUILD_SA="$PN-compute@developer.gserviceaccount.com"

say "1. the build permission: Cloud Run source deploys build as the Compute Engine default service account"
# projects created since 2024 no longer give it Editor, so the first deploy fails on the source bucket without this
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$BUILD_SA" --role=roles/run.builder \
  --condition=None --quiet >/dev/null 2>&1 && echo "  roles/run.builder -> the default compute service account"
echo "run.builder" > "$STATE/granted-run-builder"
# remember what existed before, so the teardown removes only what this run created
# (only on the first run: a re-run must not record what the first run created as "already there")
[ -f "$STATE/ar-existed" ] || { gcloud artifacts repositories describe cloud-run-source-deploy --location "$REGION" >/dev/null 2>&1 \
  && echo yes > "$STATE/ar-existed" || echo no > "$STATE/ar-existed"; }
[ -f "$STATE/bucket-existed" ] || { gcloud storage buckets describe "gs://run-sources-$PROJECT_ID-$REGION" >/dev/null 2>&1 \
  && echo yes > "$STATE/bucket-existed" || echo no > "$STATE/bucket-existed"; }

say "2. deploy: no public access, functional type mcp-server, at most one instance"
SRC=$(mktemp -d)
cp -r "$REPO/fx_rates_mcp" "$REPO/mesh_common" "$SRC/"; cp "$CLOUD/mcp/Dockerfile" "$CLOUD/mcp/requirements.txt" "$SRC/"
find "$SRC" -name __pycache__ -prune -exec rm -rf {} +
t=$(now)
gcloud beta run deploy "$MCP_SERVICE" --source "$SRC" --region "$REGION" --no-allow-unauthenticated \
  --functional-type=mcp-server --max-instances 1 --cpu 1 --memory 512Mi --quiet 2>&1 \
  | grep -E "^(Service|Done|Building|Deploying|ERROR)" | mask | sed 's/ in project \[your-project-id\]//' || true
rm -rf "$SRC"
URL=$(gcloud run services describe "$MCP_SERVICE" --region "$REGION" --format='value(status.url)')
[ -n "$URL" ] || { echo "deploy failed"; exit 1; }
echo "  deployed in $(( $(now) - t )) s: $(echo "$URL" | mask)"
echo "$URL" > "$STATE/mcp-url"
gcloud run services describe "$MCP_SERVICE" --region "$REGION" \
  --format='value(metadata.annotations["apphub.cloud.google.com/functional-type"],spec.template.metadata.annotations["autoscaling.knative.dev/maxScale"])' \
  | awk '{print "  functional type: "$1", max instances: "$2}'

say "3. no token, no answer (a JSON-RPC body: an empty POST gets 411, not 403)"
INIT='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"lab","version":"1"}}}'
curl -s -o /dev/null -w '  POST /mcp with no token   -> HTTP %{http_code}\n' -H 'content-type: application/json' \
  -H 'accept: application/json, text/event-stream' -d "$INIT" "$URL/mcp"
curl -s -o /dev/null -w '  POST /mcp with YOUR token -> HTTP %{http_code} (you are a project owner)\n' -H 'content-type: application/json' \
  -H 'accept: application/json, text/event-stream' -H "Authorization: Bearer $(gcloud auth print-identity-token 2>/dev/null)" -d "$INIT" "$URL/mcp"

say "4. Agent Registry: what Cloud Run registered by itself"
sleep 15
gcloud agent-registry mcp-servers list --location "$REGION" --format=json \
  | "$PY" -c "
import json,sys
for s in json.load(sys.stdin):
    ifs=[i.get('url','') for i in s.get('interfaces',[])]
    print('  ', repr(s.get('displayName')), 'interfaces:', ifs or 'none', '| attributes:', ', '.join(s.get('attributes',{}).keys()) or 'none')" | mask

say "5. the explicit entry, with the /mcp interface the FX agent needs"
t=$(now)
if gcloud agent-registry services describe "$MCP_SERVICE" --location "$REGION" >/dev/null 2>&1; then
  echo "  (already there)"
else
  gcloud agent-registry services create "$MCP_SERVICE" --location "$REGION" --display-name "$MCP_DISPLAY_NAME"     --description "Fernhollow Treasury: ECB exchange rates and conversions (team treasury)"     --mcp-server-spec-type=no-spec --interfaces="url=$URL/mcp,protocolBinding=jsonrpc" >/dev/null 2>&1
  echo "  created in $(( $(now) - t )) s"
fi
list_mcp() { gcloud agent-registry mcp-servers list --location "$REGION" --format=json | "$PY" -c "
import json,sys
for s in json.load(sys.stdin):
    ifs=[i.get('protocolBinding','')+' '+i.get('url','') for i in s.get('interfaces',[])]
    print('  ', repr(s.get('displayName')), 'interfaces:', ifs or 'none')"; }
for _ in $(seq 1 30); do list_mcp | grep -q "'$MCP_DISPLAY_NAME'" && break; sleep 4; done
echo "  listed after $(( $(now) - t )) s:"
list_mcp | mask
