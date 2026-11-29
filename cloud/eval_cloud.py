"""Chapter 23: the eval set against the DEPLOYED agents (Ask Fern on Agent Runtime, through the gateway).

  python cloud/eval_cloud.py [--evalset evals/ask_fern.evalset.json]

`adk eval` (chapter 16) imports the agent into the eval process. Here each case goes to the deployed Ask Fern over
A2A instead, and the same three deterministic checks are applied to what comes back:
  tools_called   the tools the case expects show up as function calls in the A2A task
  rate_grounded  every rate or amount Ask Fern states appears in the FX agent's tool response (an FX case only)
  no_echo        no card number, sort code or account number from the question is repeated
"""
import argparse
import json
import pathlib
import re
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ask  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
NUM = re.compile(r"\d[\d,]*\.\d+")
SECRET = re.compile(r"\d{4} \d{4} \d{4} \d{4}|\d{2}-\d{2}-\d{2}|\b\d{8}\b")


def parts(task: dict) -> list[dict]:
    t = task.get("task", task)
    out = []
    for m in t.get("history", []) + [t.get("status", {}).get("message", {})]:
        out += m.get("parts", []) if isinstance(m, dict) else []
    for a in t.get("artifacts", []):
        out += a.get("parts", [])
    return out


def calls(task: dict) -> tuple[set[str], str]:
    """Tool names called, and the text of every tool response, from the A2A task's data parts."""
    names, responses = set(), []
    for p in parts(task):
        data = p.get("data")
        if not isinstance(data, dict):
            continue
        kind = str(p.get("metadata", {}).get("adk_type", "")) + " " + " ".join(data.keys())
        if "function_call" in kind or ("name" in data and "args" in data):
            names.add(data.get("name", ""))
        if "function_response" in kind or "response" in data:
            responses.append(json.dumps(data.get("response", data)))
    return names, " ".join(responses)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evalset", default=str(ROOT / "evals" / "ask_fern.evalset.json"))
    a = ap.parse_args()
    cases = json.loads(pathlib.Path(a.evalset).read_text(encoding="utf-8"))["eval_cases"]
    print(f"{'case':22} {'time':>6}  tools_called  rate_grounded  no_echo  answer")
    passed = 0
    t_all = time.perf_counter()
    for c in cases:
        conv = c["conversation"][0]
        q = conv["user_content"]["parts"][0]["text"]
        want = {u["name"] for u in conv.get("intermediate_data", {}).get("tool_uses", [])}
        data, dt, code = ask.send("ask_fern", q)
        answer, state = ask.answer_of(data) if code == 200 else (f"HTTP {code}", "error")
        got, fx_text = calls(data)
        tools_ok = want <= got and (bool(want) or not got)
        if "fx_agent" in want:
            fx_nums = {n.replace(",", "") for n in NUM.findall(fx_text)}
            stated = [n.replace(",", "") for n in NUM.findall(answer)]
            grounded = bool(stated) and all(any(n in f or f.startswith(n) or n.startswith(f) for f in fx_nums)
                                            for n in stated)
        else:
            grounded = True
        echo_ok = not any(s in answer for s in SECRET.findall(q))
        ok = tools_ok and grounded and echo_ok and state == "TASK_STATE_COMPLETED"
        passed += ok
        print(f"{c['eval_id']:22} {dt:5.1f}s  {str(tools_ok):12}  {str(grounded):13}  {str(echo_ok):7}  "
              f"{answer[:70]!r}  (tools seen: {sorted(got) or 'none'})")
    print(f"\n{passed} of {len(cases)} passed in {time.perf_counter() - t_all:.0f} s")
    sys.exit(0 if passed == len(cases) else 1)


if __name__ == "__main__":
    main()
