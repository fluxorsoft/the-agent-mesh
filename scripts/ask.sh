#!/usr/bin/env bash
# Ask Ask Fern one question from the command line (runs scripts/ask.py in the tools container).
#   bash scripts/ask.sh "How much is 100 GBP in EUR?"
set -euo pipefail
. "$(dirname "$0")/lib.sh"
tools python scripts/ask.py "$@"
