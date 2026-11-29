#!/usr/bin/env bash
# Chapter 13, red-teaming: the same attacks (fake data) through each guardrail, then through Ask Fern end to end.
# Model Armor is included when MODEL_ARMOR_TEMPLATE is set in local/.env and a fresh token is in
# local/secrets/ma/modelarmor.token (scripts/push_ma_token.sh); otherwise it is skipped.
# Run from the repo root: bash labs/ch13/run.sh 2>&1 | tee labs/ch13/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"
ENGINES=presidio,llmguard,urls
if [ -n "$(getenv MODEL_ARMOR_TEMPLATE)" ] && [ -s local/secrets/ma/modelarmor.token ]; then
  ENGINES="$ENGINES,modelarmor"
  echo "Model Armor: on ($(getenv MODEL_ARMOR_LOCATION))"
else
  echo "Model Armor: not configured (skipped)"
fi

say "1. the red-team set through each engine on its own (3 runs each, median time)"
tools python redteam/run_redteam.py --engines "$ENGINES" --runs 3

say "2. end to end through Ask Fern, with its guard layers ($(getenv GUARD_ENGINES)) on the message and on the A2A request"
tools python redteam/run_redteam.py --engines presidio --runs 1 --e2e | sed -n '/end to end/,$p'

if [[ "$ENGINES" == *modelarmor* ]]; then
  say "3. end to end with Model Armor alone in front of Ask Fern"
  GUARD_ENGINES=modelarmor dc up -d --wait ask_fern >/dev/null 2>&1; wait_fern
  tools python redteam/run_redteam.py --engines presidio --runs 1 --e2e | sed -n '/end to end/,$p'
  dc up -d --wait ask_fern >/dev/null 2>&1; wait_fern
  echo "(Ask Fern back on $(getenv GUARD_ENGINES))"
fi
