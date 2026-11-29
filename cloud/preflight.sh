#!/usr/bin/env bash
# Chapter 19: check this machine and the project before anything is created. Changes nothing except, with
# --enable, turning on the APIs the managed path needs (free while unused).
#   bash cloud/preflight.sh [--enable]
set -uo pipefail
. "$(dirname "$0")/lib.sh"
ok() { printf '  OK    %s\n' "$*"; }
bad() { printf '  FAIL  %s\n' "$*"; FAILED=1; }
FAILED=0
APIS="aiplatform agentregistry networkservices networksecurity iap modelarmor cloudtrace telemetry logging run cloudbuild artifactregistry"

say "tools"
v=$(gcloud version 2>/dev/null | awk '/Google Cloud SDK/{print $4}')
if [ -n "$v" ] && [ "${v%%.*}" -ge 594 ]; then ok "gcloud $v (594 or later: agent-registry, agent-gateways, --functional-type)"
else bad "gcloud ${v:-missing}: install 594 or later (older ones lack the agent-registry and agent-gateways commands)"; fi
gcloud agent-registry --help >/dev/null 2>&1 && ok "gcloud agent-registry" || bad "gcloud agent-registry missing"
if "$PY" -c "import agentplatform, google.adk, a2a" 2>/dev/null; then
  ok "Python packages: $("$PY" -c "import importlib.metadata as m; print(', '.join(p+' '+m.version(p) for p in ['google-cloud-aiplatform','google-adk','a2a-sdk']))")"
else bad "Python packages missing: bash cloud/setup_venv.sh"; fi

say "account and project"
acct=$(curl -s "https://oauth2.googleapis.com/tokeninfo?access_token=$(gcloud auth print-access-token 2>/dev/null)"   | "$PY" -c "import json,sys; print(json.load(sys.stdin).get('email',''))" 2>/dev/null)
[ -n "$acct" ] && ok "gcloud signed in as $acct (is it the account you meant?)" || bad "gcloud is not signed in: gcloud auth login"
gcloud auth application-default print-access-token >/dev/null 2>&1 && ok "Application Default Credentials (the deploy client uses them)" \
  || bad "no Application Default Credentials: gcloud auth application-default login"
if gcloud projects describe "$PROJECT_ID" --format='value(projectId)' >/dev/null 2>&1; then ok "project exists (never created by these scripts)"
else bad "project $PROJECT_ID not found or not yours"; fi
be=$(gcloud billing projects describe "$PROJECT_ID" --format='value(billingEnabled)' 2>/dev/null)
[ "$be" = True ] && ok "billing enabled" || bad "billing not enabled on the project (or you cannot see it)"
echo "  NOTE  on a NEW Free Trial, Gemini platform services (Gemini models, Agent Runtime, Agent Gateway) need a paid"
echo "        billing account: upgrade, then set a budget alert (Billing > Budgets & alerts, for example USD 10)."
echo "        A full run of chapters 19 to 23 cost under USD 2 when these labs were recorded."

say "APIs (region $REGION)"
on=$(gcloud services list --enabled --format='value(config.name)' 2>/dev/null)
missing=""
for a in $APIS; do echo "$on" | grep -qx "$a.googleapis.com" && ok "$a" || { missing="$missing $a.googleapis.com"; echo "  OFF   $a"; }; done
if [ -n "$missing" ]; then
  if [ "${1:-}" = --enable ]; then t=$(now); gcloud services enable $missing && ok "enabled:$missing$(took $t)"
  else bad "APIs off:$missing (run again with --enable)"; fi
fi
[ "$FAILED" = 0 ] && echo && echo "ready." || { echo; echo "fix the FAIL lines first."; exit 1; }
