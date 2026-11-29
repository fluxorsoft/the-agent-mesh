#!/usr/bin/env bash
# Chapter 16, evaluating a team of agents: deterministic checks (no judge model), a pass, then a failure on purpose.
# Run from the repo root: bash labs/ch16/run.sh 2>&1 | tee labs/ch16/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"
EVAL=(adk eval /app/agents/ask_fern /app/evals/ask_fern.evalset.json --config_file_path /app/evals/test_config.json)
summary() { grep -E "^(Eval Run Summary|ask_fern_core:|  Tests passed|  Tests failed)"; dc exec -T ask_fern python -m evals.show_result; }

say "1. does the rate check itself work? A made-up rate must fail (unit test, no model)"
dc exec -T ask_fern python -m evals.test_fern_metrics

say "2. adk eval: 3 cases (branch hours, an FX conversion, a refused card number), everything up"
t=$(now)
dc exec -T ask_fern "${EVAL[@]}" 2>&1 | summary
echo "(took $(( $(now) - t )) s)"

say "3. the same eval with the FX agent stopped: the FX case must FAIL (no rate to ground the answer)"
dc stop fx_agent
t=$(now)
dc exec -T ask_fern "${EVAL[@]}" 2>&1 | summary || true
echo "(took $(( $(now) - t )) s)"
dc up -d --wait fx_agent >/dev/null 2>&1; gw_refresh
wait_alive fx_agent a2a-agent
echo "(fx_agent is back)"
