#!/usr/bin/env bash
# Chapter 20: a private MCP server on Cloud Run and its Agent Registry entry.
# Run from the repo root: bash labs/ch20/run.sh 2>&1 | tee labs/ch20/run.out.txt
set -euo pipefail
cd "$(dirname "$0")/../.."
bash cloud/20_mcp.sh
