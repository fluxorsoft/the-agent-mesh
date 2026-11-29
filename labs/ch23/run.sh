#!/usr/bin/env bash
# Chapter 23: Cloud Trace for one question, and the evals against the deployed agents.
# Run from the repo root: bash labs/ch23/run.sh 2>&1 | tee labs/ch23/run.out.txt
set -euo pipefail
cd "$(dirname "$0")/../.."
. cloud/lib.sh
say "1. one question, then its trace in Cloud Trace"
"$PY" cloud/trace_cloud.py --ask "How much is 100 GBP in EUR?" | mask
say "2. the eval set (evals/ask_fern.evalset.json, the same deterministic checks as chapter 16) against the deployed agents"
"$PY" cloud/eval_cloud.py | mask
