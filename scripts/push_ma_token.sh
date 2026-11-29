#!/usr/bin/env bash
# Optional, chapter 13: give the guard a short-lived Google Cloud access token for Model Armor.
#
# On a laptop with gcloud:   bash scripts/push_ma_token.sh
# For a VM with no Google credentials, run on your laptop (it pipes the token over SSH, never a gcloud folder):
#   gcloud auth print-access-token | ssh <your-vm> 'cat > ~/the-agent-mesh/local/secrets/ma/modelarmor.token.new \
#     && mv ~/the-agent-mesh/local/secrets/ma/modelarmor.token.new ~/the-agent-mesh/local/secrets/ma/modelarmor.token'
#
# An access token lasts up to an hour, and gcloud may hand back a cached one with only minutes left: push a fresh
# one right before you run the Model Armor tests. If it expires, the guard fails closed (every message blocked).
set -euo pipefail
. "$(dirname "$0")/lib.sh"
mkdir -p "$REPO/local/secrets/ma"
gcloud auth print-access-token > "$REPO/local/secrets/ma/modelarmor.token.new"
chmod 644 "$REPO/local/secrets/ma/modelarmor.token.new"
mv "$REPO/local/secrets/ma/modelarmor.token.new" "$REPO/local/secrets/ma/modelarmor.token"
echo "Model Armor token refreshed (not printed)"
