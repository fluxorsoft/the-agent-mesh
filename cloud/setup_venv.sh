#!/usr/bin/env bash
# The deploy client in its own virtual environment (.venv-cloud, git-ignored): about 1 minute, 400 MB.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv-cloud
.venv-cloud/bin/pip install -q --upgrade pip
.venv-cloud/bin/pip install -q -r cloud/requirements-deploy.txt
.venv-cloud/bin/python -c "import importlib.metadata as m; print('installed:', ', '.join(p+' '+m.version(p) for p in ['google-cloud-aiplatform','google-adk','a2a-sdk','google-genai']))"
