"""Print the latest adk eval result: one line per case, with each metric's score and status.

python -m evals.show_result            (inside the ask_fern container, after adk eval)
"""
import glob
import json
import os

files = sorted(glob.glob("/app/agents/ask_fern/.adk/eval_history/*.evalset_result.json"), key=os.path.getmtime)
if not files:
    raise SystemExit("no eval results yet")
data = json.load(open(files[-1], encoding="utf-8"))
if isinstance(data, str):  # some ADK versions store the JSON as a string
    data = json.loads(data)
STATUS = {1: "PASSED", 2: "FAILED", 3: "NOT_EVALUATED", 4: "info"}
for case in data.get("eval_case_results", []):
    status = case.get("final_eval_status")
    metrics = []
    for m in case.get("overall_eval_metric_results", []):
        st = STATUS.get(m.get("eval_status"), m.get("eval_status"))
        metrics.append(f"{m.get('metric_name')}={m.get('score')} ({st})")
    print(f"{case.get('eval_id'):22} {STATUS.get(status, status):7} " + "  ".join(metrics))
