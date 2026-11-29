#!/usr/bin/env bash
# Chapter 18, what an agent team costs: tokens per model call per question, thinking tokens, the free tier's limit.
# Run from the repo root: bash labs/ch18/run.sh 2>&1 | tee labs/ch18/run.out.txt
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
tools_w python scripts/burst.py --alias mesh-free-only --key ask_fern --n 32

say "4. the budgets on the keys (LiteLLM refuses a key's calls once its max budget is spent)"
tools python scripts/litellm_keys.py
