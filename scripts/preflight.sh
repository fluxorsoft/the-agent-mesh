#!/usr/bin/env bash
# Check this machine before the first start. Prints OK / WARN / FAIL per check; exits 1 on any FAIL.
#   bash scripts/preflight.sh [--small]
set -uo pipefail
. "$(dirname "$0")/lib.sh"
SMALL=0; [ "${1:-}" = --small ] && SMALL=1
FAILS=0
ok() { printf 'OK    %s\n' "$*"; }
warn() { printf 'WARN  %s\n' "$*"; }
fail() { printf 'FAIL  %s\n' "$*"; FAILS=$((FAILS + 1)); }

echo "preflight for the $([ $SMALL = 1 ] && echo small || echo full) profile on $(uname -s) $(uname -m)"

if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  ok "docker $(docker version -f '{{.Server.Version}}' 2>/dev/null) is running"
else
  fail "docker is not installed or not running (Docker Desktop, or Docker Engine on Linux)"
fi
CV=$(docker compose version --short 2>/dev/null | sed 's/^v//; s/+.*//')
if [ -n "$CV" ] && [ "$(printf '%s\n2.20.0\n' "$CV" | sort -V | head -1)" = 2.20.0 ]; then ok "docker compose $CV"
else fail "docker compose v2.20 or later is needed (found: ${CV:-none})"; fi
if docker buildx version >/dev/null 2>&1; then ok "docker buildx $(docker buildx version | awk '{print $2}')"
else warn "docker buildx is missing: builds fall back to the legacy builder (works, slower). Linux: apt-get install docker-buildx"; fi

NEED=$([ $SMALL = 1 ] && echo 5.5 || echo 6)
MEM=$(docker info -f '{{.MemTotal}}' 2>/dev/null || echo 0)
MEMG=$(awk -v m="$MEM" 'BEGIN{printf "%.1f", m/1073741824}')
if awk -v m="$MEMG" -v n="$NEED" 'BEGIN{exit !(m+0.2 >= n)}'; then ok "memory Docker can use: $MEMG GiB (need $NEED)"
else fail "memory Docker can use: $MEMG GiB, need $NEED GiB. Docker Desktop: Settings > Resources; Windows WSL 2: memory=6GB in %UserProfile%\\.wslconfig, then wsl --shutdown"; fi
CPUS=$(docker info -f '{{.NCPU}}' 2>/dev/null || echo 0)
if [ "$CPUS" -ge 4 ]; then ok "CPUs for Docker: $CPUS"; else warn "CPUs for Docker: $CPUS (4 or more recommended; Ollama answers will be slow)"; fi

FREE=$(df -Pk "$REPO" | awk 'NR==2{printf "%d", $4/1048576}')
if docker image inspect fernhollow/mesh:1.0 fernhollow/guard:1.0 >/dev/null 2>&1; then ok "images already built; free disk here: $FREE GB"
elif [ "$FREE" -ge 30 ]; then ok "free disk here: $FREE GB (need 30)"; else warn "free disk here: $FREE GB; the images, model and volumes take about 30 GB (Docker Desktop keeps them in its own disk image)"; fi

for p in 8000 4000 6006 15000 3001 3002 8060 8070; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$p") 2>/dev/null; then
    if [ -n "$(docker ps -q --filter "publish=$p" --filter "label=com.docker.compose.project=mesh" 2>/dev/null)" ]; then ok "port $p is the mesh's own"
    else fail "port $p on 127.0.0.1 is taken by another program (set another in local/.env, see docker-compose.yml)"; fi
  else ok "port $p is free"; fi
done

if [ -f "$REPO/local/secrets/aistudio.env" ] && grep -qE '^GEMINI_API_KEY=.+' "$REPO/local/secrets/aistudio.env"; then
  ok "Gemini API key present (local/secrets/aistudio.env; not printed)"
else
  warn "no Gemini API key: the mesh runs on Ollama only (slower). See README: Get a free Gemini API key"
fi
for u in https://api.frankfurter.dev/v1/latest https://generativelanguage.googleapis.com/ https://registry.ollama.ai/; do
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$u" || echo 000)
  if [ "$code" != 000 ]; then ok "internet: $u answers ($code)"; else warn "internet: $u not reachable (needed for rates, Gemini and the first model pull)"; fi
done

case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    WSLC="${USERPROFILE:-}/.wslconfig"
    if [ -f "$WSLC" ] && grep -qi '^memory' "$WSLC"; then ok "Windows: $(grep -i '^memory' "$WSLC") in .wslconfig"
    else warn "Windows: no memory= line in %UserProfile%\\.wslconfig: WSL 2 gets half your RAM (4 GB on an 8 GB laptop)"; fi
    warn "Windows: an antivirus web shield can break MCP on plain HTTP; the lab keeps MCP inside Docker, so it is not affected" ;;
esac

if [ "$FAILS" -gt 0 ]; then echo "preflight: $FAILS check(s) failed"; exit 1; fi
echo "preflight: ready"
