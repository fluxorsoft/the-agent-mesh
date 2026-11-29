#!/usr/bin/env bash
# Chapter 18, what an agent team costs: tokens per model call per question, thinking tokens, the free tier's limit.
# Run from the repo root: bash labs/ch18/run.sh 2>&1 | tee labs/ch18/run.out.txt
# Recordings: run.out.txt (morning, steps 1 to 4, before step 5 existed); run-evening.out.txt (the same day at 22:15
# UTC, steps 1 to 5, after the free tier's daily quota for the first model was spent). The billing budget alert is
# labs/ch18/budget_alert.sh (gcloud, on your laptop), recorded in budget-alert.out.txt.
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"
sleep 65   # start with a fresh free-tier minute

say "1. one branch question and one FX question: every model call, per agent key"
tools python scripts/ask.py "What time does the Leeds branch open?"
tools python scripts/ask.py "How much is 100 GBP in EUR?"
sleep 20   # LiteLLM writes its spend log in batches
tools python scripts/spend_report.py --since-seconds 75 --calls

say "2. thinking tokens: the same question with the model's default, then with reasoning on"
tools_w python scripts/thinking.py

say "3. the free tier's limit, observed: requests in a burst on mesh-free-only (no fallback)"
sleep 65
tools_w python scripts/burst.py --alias mesh-free-only --key ask_fern --n 24

say "4. the budgets on the keys (LiteLLM refuses a key's calls once its max budget is spent)"
tools python scripts/litellm_keys.py

say "5. a key with a tiny budget (USD 0.0001), spent: LiteLLM refuses the key's next call"
tools python scripts/budget_demo.py --budget 0.0001 --alias mesh-free-2   # the free model with quota left when recorded
