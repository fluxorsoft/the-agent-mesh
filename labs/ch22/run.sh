#!/usr/bin/env bash
# Chapter 22: Agent Gateway and Model Armor; the red-team set rerun with real responses; a block at another step.
# Run from the repo root: bash labs/ch22/run.sh 2>&1 | tee labs/ch22/run.out.txt
set -euo pipefail
cd "$(dirname "$0")/../.."
. cloud/lib.sh
bash cloud/22_gateway.sh
say "8. the red-team set (redteam/prompts.yaml, the same fake data as chapter 13) through Ask Fern on Agent Runtime"
"$PY" cloud/redteam_cloud.py --direct --out cloud/.state/redteam-ch22.json | mask
bash cloud/22_poison.sh
