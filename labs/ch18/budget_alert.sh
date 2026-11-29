#!/usr/bin/env bash
# Chapter 18: a Cloud Billing budget with alert thresholds, created, shown and deleted with gcloud.
# Run where gcloud is signed in with a user who can manage the billing account (Billing Account Administrator
# or Costs Manager). The budget sends e-mail to the billing account's admins at each threshold; it never stops spend.
#   BILLING_ACCOUNT=XXXXXX-XXXXXX-XXXXXX PROJECT_ID=your-project-id bash labs/ch18/budget_alert.sh
set -uo pipefail
: "${BILLING_ACCOUNT:?set BILLING_ACCOUNT}" "${PROJECT_ID:?set PROJECT_ID}"
PN=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
mask() { sed -e "s/$BILLING_ACCOUNT/BILLING_ACCOUNT_ID/g" -e "s/$PROJECT_ID/your-project-id/g" -e "s/$PN/PROJECT_NUMBER/g" \
  -e 's/[0-9a-f]\{8\}-[0-9a-f]\{4\}-[0-9a-f]\{4\}-[0-9a-f]\{4\}-[0-9a-f]\{12\}/BUDGET_ID/g' -e 's/[A-Za-z0-9._%+-]*@gmail\.com/person@example.com/g'; }
say() { printf '\n=== %s\n' "$*"; }
export CLOUDSDK_CORE_DISABLE_PROMPTS=1 CLOUDSDK_BILLING_QUOTA_PROJECT="$PROJECT_ID"

say "0. the Cloud Billing Budget API in your project (gcloud calls it through your project; free to have on)"
gcloud services enable billingbudgets.googleapis.com --project "$PROJECT_ID" 2>&1 | mask

CUR=$(gcloud billing accounts describe "$BILLING_ACCOUNT" --format='value(currencyCode)')   # the amount must be in it
say "1. create a $CUR 5 budget for this project, alerts at 50, 90 and 100 percent"
t=$(date +%s)
gcloud billing budgets create --billing-account="$BILLING_ACCOUNT" --display-name="mesh-lab-budget" \
  --budget-amount="5$CUR" --filter-projects="projects/$PROJECT_ID" \
  --threshold-rule=percent=0.5 --threshold-rule=percent=0.9 --threshold-rule=percent=1.0 \
  --format='value(name)' 2>&1 | mask | tee /tmp/budget.name.$$
echo "  ($(( $(date +%s) - t )) s)"
NAME=$(gcloud billing budgets list --billing-account="$BILLING_ACCOUNT" \
  --filter='displayName=mesh-lab-budget' --format='value(name)' 2>/dev/null | head -1)

say "2. what was created"
gcloud billing budgets describe "$NAME" --format=yaml 2>&1 | mask

say "3. delete it"
gcloud billing budgets delete "$NAME" --quiet 2>&1 | mask

say "4. budgets named mesh-lab-budget left (should be 0)"
gcloud billing budgets list --billing-account="$BILLING_ACCOUNT" --filter='displayName=mesh-lab-budget' \
  --format='value(name)' 2>/dev/null | grep -c . || true
rm -f /tmp/budget.name.$$
