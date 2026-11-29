# Shared by the scripts and the labs: source it, do not run it.
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export MSYS_NO_PATHCONV=1   # Git Bash on Windows: do not rewrite /app/... paths given to docker
COMPOSE_FILE_PATH="$REPO/local/docker-compose.yml"

dc() { docker compose -f "$COMPOSE_FILE_PATH" "$@"; }
# the lab tools container, on the mesh's network (reads only)
tools() { dc run --rm -T --no-deps tools "$@"; }
# the same, as your own user, for scripts that write files into the repo (tokens, keys)
tools_w() { dc run --rm -T --no-deps --user "$(id -u):$(id -g)" -e HOME=/tmp tools "$@"; }
# a lab heading
say() { printf '\n=== %s\n' "$*"; }
now() { date +%s; }
# set KEY=VALUE in local/.env (portable: no sed -i, which differs on macOS)
setenv() {
  local f="$REPO/local/.env" tmp="$REPO/local/.env.tmp"
  awk -v k="$1" -v v="$2" 'BEGIN{d=0} $0 ~ "^"k"=" {print k"="v; d=1; next} {print} END{if(!d) print k"="v}' "$f" > "$tmp"
  mv "$tmp" "$f"
}
getenv() { { grep -E "^$1=" "$REPO/local/.env" || true; } | tail -1 | cut -d= -f2-; }
# wait until Ask Fern's ADK web answers (after a restart)
wait_fern() {
  local port; port=$(getenv ASK_FERN_PORT); port=${port:-8000}
  for _ in $(seq 1 90); do curl -sf -o /dev/null "http://127.0.0.1:$port/list-apps" && return 0; sleep 2; done
  echo "Ask Fern did not come back" >&2; return 1
}
# wait until NAME (KIND) is alive in the registry
wait_alive() {
  local port; port=$(getenv REGISTRY_PORT); port=${port:-8070}
  for _ in $(seq 1 90); do curl -sf -o /dev/null "http://127.0.0.1:$port/entries/$2/$1" && return 0; sleep 2; done
  echo "$1 did not register" >&2; return 1
}
# agentgateway v1.7.0 keeps a backend's address once resolved: after a backend container is recreated (new IP)
# its route fails with "Connection refused" until the gateway restarts. Call this after recreating fx_agent or
# fx_rates_mcp.
gw_refresh() { dc restart agentgateway >/dev/null 2>&1; sleep 2; }
