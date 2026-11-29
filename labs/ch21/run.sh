#!/usr/bin/env bash
# Chapter 21: both agents on Agent Runtime, each with its own identity.
# Run from the repo root: bash labs/ch21/run.sh 2>&1 | tee labs/ch21/run.out.txt
set -euo pipefail
cd "$(dirname "$0")/../.."
bash cloud/21_agents.sh
