#!/usr/bin/env bash
# Chapter 25: keyless deploys from GitHub Actions (Workload Identity Federation), then the repository variables.
#   bash cloud/25_wif.sh OWNER/REPO            set up (needs gh, signed in to GitHub, for the variables)
#   bash cloud/25_wif.sh OWNER/REPO --remove   delete the deploy service account, the provider and the variables
# The pool itself is free and may stay. No key file is ever made: GitHub's OIDC token is exchanged for a
# short-lived credential, and only for this repository's main branch.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
REPO_SLUG=${1:?usage: 25_wif.sh OWNER/REPO [--remove]}
PN=$(cat "$PN_CACHE")
POOL=github-agent-mesh; PROVIDER=the-agent-mesh
SA="mesh-deployer@$PROJECT_ID.iam.gserviceaccount.com"
VARS="PROJECT_ID REGION WIF_PROVIDER DEPLOY_SA FX_AGENT_ENGINE ASK_FERN_ENGINE DEPLOYERS"
if [ "${2:-}" = --remove ]; then
  for v in $VARS; do gh variable delete "$v" --repo "$REPO_SLUG" >/dev/null 2>&1 && echo "  variable $v removed"; done
  gcloud projects remove-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$SA" --role roles/aiplatform.user --condition=None --quiet >/dev/null 2>&1 || true
  gcloud iam service-accounts delete "$SA" --quiet >/dev/null 2>&1 && echo "  service account deleted"
  gcloud iam workload-identity-pools providers delete "$PROVIDER" --workload-identity-pool "$POOL" --location global --quiet >/dev/null 2>&1 && echo "  provider deleted (the empty pool stays: it is free)"
  exit 0
fi
say "1. a pool and a provider that trusts only $REPO_SLUG on main"
gcloud iam workload-identity-pools describe "$POOL" --location global >/dev/null 2>&1 \
  || gcloud iam workload-identity-pools create "$POOL" --location global --display-name "GitHub: the-agent-mesh" >/dev/null 2>&1
gcloud iam workload-identity-pools providers describe "$PROVIDER" --workload-identity-pool "$POOL" --location global >/dev/null 2>&1 \
  || gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --location global --workload-identity-pool "$POOL" \
    --issuer-uri https://token.actions.githubusercontent.com \
    --attribute-mapping "google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref,attribute.actor=assertion.actor" \
    --attribute-condition "assertion.repository == '$REPO_SLUG' && assertion.ref == 'refs/heads/main'" >/dev/null 2>&1
echo "  pool $POOL, provider $PROVIDER (condition: repository $REPO_SLUG, ref main)"
say "2. the deploy identity: may update agents on Agent Runtime and call them, nothing else"
gcloud iam service-accounts describe "$SA" >/dev/null 2>&1 \
  || gcloud iam service-accounts create mesh-deployer --display-name "the-agent-mesh deploy (GitHub Actions)" >/dev/null 2>&1
gcloud iam service-accounts add-iam-policy-binding "$SA" --role roles/iam.workloadIdentityUser \
  --member "principalSet://iam.googleapis.com/projects/$PN/locations/global/workloadIdentityPools/$POOL/attribute.repository/$REPO_SLUG" >/dev/null 2>&1
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$SA" --role roles/aiplatform.user --condition=None >/dev/null 2>&1
echo "  mesh-deployer: roles/aiplatform.user; GitHub may act as it only from $REPO_SLUG"
say "3. repository variables (not secrets: nothing here is a credential)"
name() { "$PY" -c "import json; print(json.load(open('$STATE/$1.json'))['name'])"; }
gh variable set PROJECT_ID --repo "$REPO_SLUG" --body "$PROJECT_ID"
gh variable set REGION --repo "$REPO_SLUG" --body "$REGION"
gh variable set WIF_PROVIDER --repo "$REPO_SLUG" --body "projects/$PN/locations/global/workloadIdentityPools/$POOL/providers/$PROVIDER"
gh variable set DEPLOY_SA --repo "$REPO_SLUG" --body "$SA"
gh variable set FX_AGENT_ENGINE --repo "$REPO_SLUG" --body "$(name fx_agent)"
gh variable set ASK_FERN_ENGINE --repo "$REPO_SLUG" --body "$(name ask_fern)"
gh variable set DEPLOYERS --repo "$REPO_SLUG" --body "$(gh api user -q .login)"
echo "  set: $VARS"
