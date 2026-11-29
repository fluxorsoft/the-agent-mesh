#!/usr/bin/env bash
# Start the Fernhollow mesh on this machine. Safe to run again.
#
#   bash scripts/up.sh           start with the profile in local/.env (full the first time)
#   bash scripts/up.sh --small   no Phoenix, no LLM Guard: for a laptop with 8 GB of RAM
#   bash scripts/up.sh --full    everything
#   bash scripts/up.sh --ci      small, slim guard image, no Ollama, the stand-in model (a GitHub runner)
#
# First run: about 15 minutes (image pulls, two builds, the Ollama model). Later runs: under a minute.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
PROFILE=""
CI_MODE=""
for arg in "$@"; do
  case "$arg" in
    --full) PROFILE=full ;;
    --small) PROFILE=small ;;
    --ci) PROFILE=small; CI_MODE=1 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "unknown option $arg" >&2; exit 2 ;;
  esac
done
cd "$REPO/local"
T0=$(now)
LOG="$REPO/local/up.log"; : > "$LOG"
quiet() { "$@" >> "$LOG" 2>&1 || { tail -40 "$LOG"; echo "failed: $* (full log: local/up.log)" >&2; exit 1; }; }
mkdir -p secrets/ma secrets/id secrets/gateway secrets/trust secrets/signing

rand() { head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 32; }
if [ ! -f .env ]; then
  cp .env.example .env
  setenv PG_PW "$(rand)"; setenv LITELLM_MASTER_KEY "sk-$(rand)"; setenv LITELLM_SALT_KEY "$(rand)"
  setenv LITELLM_UI_PW "$(rand)"
  setenv AGW_SESSION_KEY "$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')"
  echo "made local/.env (random passwords; the LiteLLM UI password is LITELLM_UI_PW in local/.env)"
fi
[ -f secrets/aistudio.env ] || printf 'GEMINI_API_KEY=\n' > secrets/aistudio.env
[ -f secrets/ma/modelarmor.token ] || : > secrets/ma/modelarmor.token
for f in ask_fern fx_agent looping_agent; do [ -f "secrets/$f.env" ] || : > "secrets/$f.env"; done
chmod 600 secrets/aistudio.env secrets/*.env

if [ -n "$CI_MODE" ]; then
  setenv MODEL_ALIAS mesh-stub; setenv GUARD_DOCKERFILE local/images/guard-slim.Dockerfile; setenv GUARD_TAG slim
fi
if [ "$(getenv MODEL_ALIAS)" = auto ]; then
  if grep -qE '^GEMINI_API_KEY=.+' secrets/aistudio.env; then setenv MODEL_ALIAS mesh-free; else setenv MODEL_ALIAS mesh-local; fi
fi
echo "model alias: $(getenv MODEL_ALIAS) (mesh-free = Gemini free tier with fallbacks, mesh-local = Ollama only)"

if [ "$PROFILE" = small ]; then
  setenv MESH_PROFILE small; setenv COMPOSE_PROFILES ""; setenv MESH_TRACE_ENDPOINT ""
  setenv GUARD_ENGINES presidio,urls; setenv GUARD_LOAD presidio
elif [ "$PROFILE" = full ]; then
  setenv MESH_PROFILE full; setenv COMPOSE_PROFILES full; setenv MESH_TRACE_ENDPOINT http://phoenix:6006
  setenv GUARD_ENGINES presidio,llmguard,urls; setenv GUARD_LOAD presidio,llmguard
fi
PROFILE=$(getenv MESH_PROFILE)
echo "profile: $PROFILE"

# the gateway's config: the small profile has no Phoenix, so it drops the tracing block
if [ "$PROFILE" = small ]; then
  awk '/# tracing-begin/{skip=1} !skip{print} /# tracing-end/{skip=0}' ../gateway/agentgateway.yaml > secrets/gateway/agentgateway.yaml
else
  cp ../gateway/agentgateway.yaml secrets/gateway/agentgateway.yaml
fi

echo "building images (first time: about 5 minutes) ..."
t=$(now); quiet dc build -q; echo "images ready in $(( $(now) - t )) s"
tools_w python scripts/make_tokens.py --out local/secrets
chmod -R a+rX secrets/id secrets/gateway secrets/trust   # the containers run as their own users

PLATFORM="postgres litellm ollama registry guard agentgateway fx_rates_mcp"
[ -n "$CI_MODE" ] && PLATFORM="${PLATFORM/ollama /}"   # CI: no Ollama (the stand-in model needs none)
[ "$PROFILE" = full ] && PLATFORM="$PLATFORM phoenix"
t=$(now); quiet dc up -d $PLATFORM; quiet dc up -d --force-recreate agentgateway
[ "$PROFILE" = small ] && dc rm -sf phoenix >/dev/null 2>&1 || true
echo "platform up in $(( $(now) - t )) s"
t=$(now)
[ -z "$CI_MODE" ] && for m in ${OLLAMA_MODELS:-qwen2.5:3b}; do quiet dc exec -T ollama ollama pull "$m"; done
echo "ollama model ready in $(( $(now) - t )) s"
tools_w python scripts/litellm_setup.py local/secrets
quiet dc up -d fx_agent ask_fern
quiet dc restart agentgateway   # it keeps backend addresses once resolved; the agents may have new ones
ASK_PORT=$(getenv ASK_FERN_PORT); ASK_PORT=${ASK_PORT:-8000}
printf 'waiting for Ask Fern '
for _ in $(seq 1 90); do
  curl -sf -o /dev/null "http://127.0.0.1:$ASK_PORT/list-apps" && break
  printf '.'; sleep 2
done
echo
echo "up in $(( $(now) - T0 )) s ($PROFILE profile)."
echo "  ADK web (talk to Ask Fern)  http://127.0.0.1:8000/dev-ui/?app=ask_fern"
[ "$PROFILE" = full ] && echo "  Phoenix (traces)            http://127.0.0.1:6006"
echo "  LiteLLM (keys, spend)       http://127.0.0.1:4000/ui   user admin, password LITELLM_UI_PW in local/.env"
echo "  agentgateway admin          http://127.0.0.1:15000/ui"
echo "  registry                    http://127.0.0.1:8070/"
