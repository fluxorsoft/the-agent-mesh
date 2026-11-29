#!/usr/bin/env bash
# Chapter 22: the egress Agent Gateway, IAP authorization in audit mode (DRY_RUN), and Model Armor on the gateway;
# then both agents bound to it.
#   bash cloud/22_gateway.sh
set -euo pipefail
. "$(dirname "$0")/lib.sh"
cd "$REPO"
PN=$(cat "$PN_CACHE")
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT

say "1. Model Armor template: prompt injection and jailbreak, malicious links, sensitive data (basic)"
t=$(now)
if gcloud model-armor templates describe "$MA_TEMPLATE" --location "$REGION" >/dev/null 2>&1; then echo "  (already there)"; else
gcloud model-armor templates create "$MA_TEMPLATE" --location "$REGION" \
  --pi-and-jailbreak-filter-settings-enforcement=enabled \
  --pi-and-jailbreak-filter-settings-confidence-level=MEDIUM_AND_ABOVE \
  --malicious-uri-filter-settings-enforcement=enabled \
  --basic-config-filter-enforcement=enabled >/dev/null 2>&1
fi
echo "  template $MA_TEMPLATE$(took $t)"
gcloud model-armor templates describe "$MA_TEMPLATE" --location "$REGION" --format=yaml | grep -v -E "^(createTime|updateTime|name):" | sed 's/^/  /'

say "2. the egress gateway (Agent-to-Anywhere, governs this project's Agent Registry)"
t=$(now)
render cloud/policies/gateway.yaml.tmpl > "$TMP/gw.yaml"
gcloud beta network-services agent-gateways import "$GATEWAY_NAME" --source "$TMP/gw.yaml" --location "$REGION" --quiet > "$TMP/out" 2>&1 || { grep -E "ERROR|INVALID|denied|violation" "$TMP/out" | mask; exit 1; }
echo "  gateway$(took $t)"
SA=$(gcloud beta network-services agent-gateways describe "$GATEWAY_NAME" --location "$REGION" \
  --format='value(agentGatewayCard.serviceExtensionsServiceAccount)')
echo "  its service-extensions account (read from describe, never built by hand): $(echo "$SA" | sed 's/service-[0-9]*/service-N/')"

say "3. Model Armor roles for the gateway's service accounts"
for m in "serviceAccount:$SA" "serviceAccount:service-$PN@gcp-sa-dep.iam.gserviceaccount.com"; do
  for r in roles/modelarmor.calloutUser roles/serviceusage.serviceUsageConsumer roles/modelarmor.user; do
    gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="$m" --role="$r" --condition=None --quiet >/dev/null 2>&1 && grant_note "$m" "$r"
  done
done
echo "  calloutUser, serviceUsageConsumer, modelarmor.user -> both accounts"

say "4. IAP authorization, audit mode (DRY_RUN)"
t=$(now)
render cloud/policies/iap-extension.yaml.tmpl > "$TMP/iapx.yaml"
gcloud beta service-extensions authz-extensions import "$IAP_EXTENSION" --source "$TMP/iapx.yaml" --location "$REGION" --quiet > "$TMP/out" 2>&1 || { grep -E "ERROR|INVALID|denied|violation" "$TMP/out" | mask; exit 1; }
render cloud/policies/iap-policy.yaml.tmpl > "$TMP/iapp.yaml"
gcloud beta network-security authz-policies import "$IAP_POLICY" --source "$TMP/iapp.yaml" --location "$REGION" --quiet > "$TMP/out" 2>&1 || { grep -E "ERROR|INVALID|denied|violation" "$TMP/out" | mask; exit 1; }
echo "  IAP extension and REQUEST_AUTHZ policy$(took $t)"

say "5. Model Armor on the gateway"
t=$(now)
render cloud/policies/model-armor-extension.yaml.tmpl > "$TMP/max.yaml"
gcloud beta service-extensions authz-extensions import "$MA_EXTENSION" --source "$TMP/max.yaml" --location "$REGION" --quiet > "$TMP/out" 2>&1 || { grep -E "ERROR|INVALID|denied|violation" "$TMP/out" | mask; exit 1; }
render cloud/policies/model-armor-policy.yaml.tmpl > "$TMP/map.yaml"
gcloud beta network-security authz-policies import "$MA_POLICY" --source "$TMP/map.yaml" --location "$REGION" --quiet > "$TMP/out" 2>&1 || { grep -E "ERROR|INVALID|denied|violation" "$TMP/out" | mask; exit 1; }
echo "  Model Armor extension and CONTENT_AUTHZ policy$(took $t)"

say "6. bind both agents to the gateway (all agents in a project and region use the same egress gateway)"
t=$(now)
"$PY" cloud/deploy.py bind-gateway fx_agent > "$TMP/b1.log" 2>&1 &
"$PY" cloud/deploy.py bind-gateway ask_fern > "$TMP/b2.log" 2>&1 &
wait
grep -h -E "updated|agent_gateway_config|Error" "$TMP/b1.log" "$TMP/b2.log" | mask
echo "  both bound$(took $t)"

say "7. a normal question through the gateway"
"$PY" cloud/ask.py --wait ask_fern "How much is 100 GBP in EUR?" | mask
