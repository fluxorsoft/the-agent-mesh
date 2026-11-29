#!/usr/bin/env bash
# Chapter 25: the pull-request checks, run here exactly as the GitHub runner runs them (.github/workflows/pr-checks.yml):
# lint, unit tests with the deterministic eval metrics, then the red-team set against the small profile.
# Run from the repo root on a machine with Docker and nothing else using the lab's ports:
#   bash labs/ch25/run.sh 2>&1 | tee labs/ch25/run.out.txt
# It stops any running mesh first and leaves the small CI profile stopped and wiped at the end.
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"
V="$REPO/.venv-ci"
say "0. a clean virtual environment with the pinned tools"
python3 -m venv "$V" && "$V/bin/pip" install -q --upgrade pip
"$V/bin/pip" install -q ruff==0.17.6 pytest==9.0.1 -r local/images/requirements-mesh.txt
say "1. lint (ruff) and shell syntax"
"$V/bin/ruff" check . && for f in scripts/*.sh labs/*/run.sh cloud/*.sh; do bash -n "$f"; done && echo "  shell scripts parse"
say "2. unit tests (pins, the network layout, the registry card fix, the eval metrics)"
"$V/bin/python" -m pytest -q tests 2>&1 | tail -3
say "3. the small CI profile: slim guard, no Ollama, the stand-in model"
bash scripts/down.sh >/dev/null 2>&1 || true
t=$(now); bash scripts/up.sh --ci | grep -E "^(model alias|profile|images ready|platform up|up in)"
docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' | sed 's/^mesh-/  /'
docker image ls --format '{{.Repository}}:{{.Tag}} {{.Size}}' | grep -E "fernhollow|litellm|postgres|agentgateway" | sed 's/^/  /'
say "4. the red-team set as a gate"
tools python ci/redteam_gate.py && echo "  gate: PASS" || echo "  gate: FAIL"
say "5. stop and wipe the CI profile"
bash scripts/down.sh --wipe >/dev/null 2>&1; echo "  done in $(( $(now) - t )) s"
