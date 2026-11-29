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

say "3. memory while Ask Fern answers an FX question (full profile)"
bash scripts/mem_sample.sh "How much is 100 GBP in EUR?"

say "4. switch to the small profile (no Phoenix, no LLM Guard)"
bash scripts/up.sh --small | grep -E "^(profile|up in)"
dc ps --format 'table {{.Service}}\t{{.Status}}'

say "5. memory while Ask Fern answers an FX question (small profile)"
bash scripts/mem_sample.sh "How much is 100 GBP in EUR?"

say "6. back to the full profile for the next chapters"
bash scripts/up.sh --full | grep -E "^(profile|up in)"
