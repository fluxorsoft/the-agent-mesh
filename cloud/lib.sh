# Shared by the cloud scripts: source it, do not run it.
CLOUD="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$CLOUD/.." && pwd)"
[ -f "$CLOUD/.env" ] || cp "$CLOUD/.env.example" "$CLOUD/.env"
set -a; . "$CLOUD/.env"; set +a
[ "$PROJECT_ID" = your-project-id ] && { echo "set PROJECT_ID in cloud/.env first" >&2; exit 2; }
# every command names the project and region itself; your gcloud configuration is never changed
export CLOUDSDK_CORE_PROJECT="$PROJECT_ID" GOOGLE_CLOUD_PROJECT="$PROJECT_ID" GOOGLE_CLOUD_QUOTA_PROJECT="$PROJECT_ID"
export CLOUDSDK_CORE_DISABLE_PROMPTS=1
# Model Armor's regional endpoint, for this shell only (not `gcloud config set api_endpoint_overrides/...`)
export CLOUDSDK_API_ENDPOINT_OVERRIDES_MODELARMOR="https://modelarmor.$REGION.rep.googleapis.com/"
STATE="$CLOUD/.state"; mkdir -p "$STATE"
PY="${PYTHON:-$REPO/.venv-cloud/bin/python}"
say() { printf '\n=== %s\n' "$*"; }
now() { date +%s; }
took() { echo "  ($(( $(now) - $1 )) s)"; }
project_number() { gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)'; }
# print a command's output with the project id and number replaced, for recorded runs
PN_CACHE="$STATE/.pn"; [ -s "$PN_CACHE" ] || project_number > "$PN_CACHE" 2>/dev/null || true
mask() { sed -e "s/$PROJECT_ID/your-project-id/g" -e "s/$(cat "$PN_CACHE" 2>/dev/null || echo NOPN)/PROJECT_NUMBER/g" \
  -e 's/org-[0-9]\{6,\}/org-ORG_ID/g' -e 's#operations/[0-9]\{12,\}#operations/OPERATION_ID#g' -e 's/reasoningEngines\/[0-9]\{6,\}/reasoningEngines\/ENGINE_ID/g' \
  -e 's/[A-Za-z0-9._%+-]*@gmail\.com/person@example.com/g' -e 's/-[a-z0-9]\{10\}-ew\.a\.run\.app/-HASH-ew.a.run.app/g' \
  -e 's/\.\{4,\}/.../g'; }
principal() { "$PY" -c "import json,sys; i=json.load(open('$STATE/$1.json'))['identity']; print(i if i.startswith('principal://') else 'principal://'+i)"; }
# fill ${VARS} in a policy template from the environment (no envsubst needed). string.Template, not
# os.path.expandvars: on Windows expandvars leaves ${VAR} inside single quotes as it is.
render() { "$PY" -c "import os,string,sys; print(string.Template(open(sys.argv[1]).read()).safe_substitute(os.environ), end='')" "$1"; }
# remember a grant so teardown can remove exactly it: grant_note MEMBER ROLE
grant_note() { echo "$1 $2" >> "$STATE/project-grants"; }
