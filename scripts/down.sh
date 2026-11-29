#!/usr/bin/env bash
# Stop the mesh.
#   bash scripts/down.sh           stop and remove the containers (data, keys and the model are kept)
#   bash scripts/down.sh --wipe    also delete the volumes (LiteLLM's database, traces, registry, the model),
#                                  local/secrets and local/.env: the next up.sh starts from nothing
#   bash scripts/down.sh --images  with --wipe, also delete the two images this repo builds
set -euo pipefail
. "$(dirname "$0")/lib.sh"
WIPE=0; IMAGES=0
for arg in "$@"; do case "$arg" in --wipe) WIPE=1 ;; --images) IMAGES=1 ;; *) sed -n '2,7p' "$0"; exit 2 ;; esac; done
if [ "$WIPE" = 1 ]; then
  COMPOSE_PROFILES=full,tools dc down -v --remove-orphans
  rm -rf "$REPO/local/secrets" "$REPO/local/.env"
  echo "wiped: containers, volumes, local/secrets, local/.env"
  if [ "$IMAGES" = 1 ]; then docker image rm fernhollow/mesh:1.0 fernhollow/guard:1.0 || true; fi
else
  COMPOSE_PROFILES=full,tools dc down --remove-orphans
  echo "stopped (volumes, keys and the model kept; bash scripts/up.sh starts it again)"
fi
