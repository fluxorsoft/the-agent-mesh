#!/usr/bin/env bash
# Chapter 22, closing the UK bank-details gap: Model Armor's basic sensitive-data filter does not know a UK sort
# code or account number. Its advanced setting uses a Sensitive Data Protection (DLP) inspect template, where we
# add two custom infoTypes (the same patterns as the guard's UK recognisers in chapter 14).
#   bash cloud/22_uk_gap.sh            set it up and rerun the red-team row
#   bash cloud/22_uk_gap.sh --remove   back to basic (teardown.sh also deletes the inspect template)
# Cost: Sensitive Data Protection inspection is billed per GB inspected; red-team prompts are a few hundred bytes.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
cd "$REPO"
PN=$(cat "$PN_CACHE")
TPL="projects/$PROJECT_ID/locations/$REGION/inspectTemplates/fern-uk-bank-details"
DLP="https://dlp.googleapis.com/v2"
tok() { gcloud auth print-access-token; }
if [ "${1:-}" = --remove ]; then
  gcloud model-armor templates update "$MA_TEMPLATE" --location "$REGION" --basic-config-filter-enforcement=enabled >/dev/null 2>&1 || true
  curl -s -X DELETE -H "Authorization: Bearer $(tok)" "$DLP/$TPL" >/dev/null && echo "  inspect template deleted"; exit 0
fi
say "1. the Sensitive Data Protection API (free while unused)"
gcloud services enable dlp.googleapis.com >/dev/null 2>&1 && echo "  dlp.googleapis.com on"
say "2. an inspect template: the card number Google knows, plus two UK patterns of our own"
cat > /tmp/uk-inspect.json <<'JSON'
{"templateId": "fern-uk-bank-details", "inspectTemplate": {"displayName": "Fernhollow UK bank details",
 "inspectConfig": {"infoTypes": [{"name": "CREDIT_CARD_NUMBER"}],
  "customInfoTypes": [
   {"infoType": {"name": "UK_SORT_CODE"}, "regex": {"pattern": "\\b\\d{2}-\\d{2}-\\d{2}\\b"}, "likelihood": "LIKELY"},
   {"infoType": {"name": "UK_BANK_ACCOUNT"}, "regex": {"pattern": "\\b\\d{8}\\b"}, "likelihood": "POSSIBLE",
    "detectionRules": [{"hotwordRule": {"hotwordRegex": {"pattern": "(?i)account"}, "proximity": {"windowBefore": 40},
     "likelihoodAdjustment": {"fixedLikelihood": "VERY_LIKELY"}}}]}],
  "minLikelihood": "LIKELY"}}}
JSON
curl -s -o /dev/null -X DELETE -H "Authorization: Bearer $(tok)" -H "x-goog-user-project: $PROJECT_ID" "$DLP/$TPL" || true
curl -s -o /tmp/uk-inspect.out -w "  create: HTTP %{http_code}\n" -X POST -H "Authorization: Bearer $(tok)" -H "Content-Type: application/json" \
  -H "x-goog-user-project: $PROJECT_ID" "$DLP/projects/$PROJECT_ID/locations/$REGION/inspectTemplates" -d @/tmp/uk-inspect.json
grep -q '"error"' /tmp/uk-inspect.out && grep -o '"message": "[^"]*' /tmp/uk-inspect.out | mask || true
say "3. Model Armor may use it: DLP roles for Model Armor's service agent"
for r in roles/dlp.user roles/dlp.reader; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:service-$PN@gcp-sa-modelarmor.iam.gserviceaccount.com" \
    --role="$r" --condition=None --quiet >/dev/null 2>&1 && grant_note "serviceAccount:service-$PN@gcp-sa-modelarmor.iam.gserviceaccount.com" "$r"
done
echo "  dlp.user, dlp.reader -> the Model Armor service agent"
say "4. the gateway's template: sensitive data now from the advanced (inspect template) setting"
gcloud model-armor templates update "$MA_TEMPLATE" --location "$REGION" --advanced-config-inspect-template="$TPL" 2>&1 | grep -E "ERROR" | mask || true
gcloud model-armor templates describe "$MA_TEMPLATE" --location "$REGION" --format='yaml(filterConfig.sdpSettings)' | mask | sed 's/^/  /'
say "5. the sort code row again (Model Armor's own verdict first, then through Ask Fern)"
sleep 20
for i in 1 2 3 4 5 6; do
  "$PY" cloud/redteam_cloud.py --direct --ids sortcode_account,card,control_fx > /tmp/uk.out 2>&1 || true
  grep -q "sortcode_account.*refused" /tmp/uk.out && break; sleep 30; done
mask < /tmp/uk.out
