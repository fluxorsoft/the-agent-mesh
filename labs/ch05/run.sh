#!/usr/bin/env bash
# Chapter 5, the lab: check the machine, start the mesh in both profiles, measure the memory.
# Run from the repo root: bash labs/ch05/run.sh 2>&1 | tee labs/ch05/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"

say "1. preflight (full profile)"
bash scripts/preflight.sh || true

say "2. start the full profile"
bash scripts/up.sh --full | grep -E "^(model alias|profile|images ready|platform up|ollama model|key |team |up in)"
dc ps --format 'table {{.Service}}\t{{.Image}}\t{{.Status}}'

dc exec -T ollama ollama stop qwen2.5:3b >/dev/null 2>&1 || true   # start with no model loaded
say "3. memory while Ask Fern answers an FX question (full profile, Gemini answers)"
bash scripts/mem_sample.sh "How much is 100 GBP in EUR?"

say "3b. the same with the agents on Ollama (no key, or offline): the model now loads on this machine"
MODEL_ALIAS=mesh-local dc up -d --wait fx_agent ask_fern >/dev/null 2>&1; gw_refresh; wait_alive fx_agent a2a-agent
bash scripts/mem_sample.sh "How much is 100 GBP in EUR?"
echo "(the same again, model warm: docker stats counts the model's memory-mapped file only once it is in use)"
bash scripts/mem_sample.sh "How much is 200 GBP in USD?"

say "4. switch to the small profile (no Phoenix, no LLM Guard)"
bash scripts/up.sh --small | grep -E "^(profile|up in)"
dc ps --format 'table {{.Service}}\t{{.Status}}'

dc exec -T ollama ollama stop qwen2.5:3b >/dev/null 2>&1 || true   # start with no model loaded
say "5. memory while Ask Fern answers an FX question (small profile, Gemini answers)"
bash scripts/mem_sample.sh "How much is 100 GBP in EUR?"

say "5b. small profile with the agents on Ollama: the worst case for an 8 GB laptop"
MODEL_ALIAS=mesh-local dc up -d --wait fx_agent ask_fern >/dev/null 2>&1; gw_refresh; wait_alive fx_agent a2a-agent
bash scripts/mem_sample.sh "How much is 100 GBP in EUR?"
echo "(the same again, model warm: docker stats counts the model's memory-mapped file only once it is in use)"
bash scripts/mem_sample.sh "How much is 200 GBP in USD?"

say "6. back to the full profile for the next chapters"
bash scripts/up.sh --full | grep -E "^(profile|up in)"
