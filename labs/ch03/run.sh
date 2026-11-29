#!/usr/bin/env bash
# Chapter 3: the task states an A2A task can be in, printed from the a2a-sdk installed in the mesh image.
# Needs the mesh running (bash scripts/up.sh). Run from the repo root: bash labs/ch03/run.sh 2>&1 | tee labs/ch03/run.out.txt
set -euo pipefail
. "$(dirname "$0")/../../scripts/lib.sh"
cd "$REPO"
dc exec -T fx_agent python -c '
import importlib.metadata as m
import a2a.types as t
print("a2a-sdk", m.version("a2a-sdk"))
print("TaskState from", t.TaskState.DESCRIPTOR.file.name, "(a protobuf enum, as in the A2A 1.0 specification)")
for name, num in t.TaskState.items():
    print(f"  {num:2}  {name}")
'
