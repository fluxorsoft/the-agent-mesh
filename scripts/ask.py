"""Ask Ask Fern one question through the ADK web API and print what happened.

bash scripts/ask.sh "What time does the Leeds branch open?"
(inside the tools container: python scripts/ask.py "..." [--json out.json])

Prints the answer, the seconds it took, every tool call with its arguments and reply, and the model tokens
the agent reported (prompt, output, thinking) for each model call Ask Fern made itself.
"""
import json
import os
import sys
import time
import uuid

import httpx

BASE = os.getenv("ASK_FERN_URL", "http://ask_fern:8000")


def ask(text: str, user: str = "customer") -> dict:
    sid = f"s-{uuid.uuid4().hex[:8]}"
    httpx.post(f"{BASE}/apps/ask_fern/users/{user}/sessions/{sid}", json={}, timeout=30).raise_for_status()
    t0 = time.perf_counter()
    r = httpx.post(f"{BASE}/run", timeout=900, json={
        "app_name": "ask_fern", "user_id": user, "session_id": sid,
        "new_message": {"role": "user", "parts": [{"text": text}]}})
    secs = time.perf_counter() - t0
    events = r.json() if r.status_code == 200 else []
    tools, answer, usage = [], "", []
    for ev in events:
        um = ev.get("usageMetadata") or {}
        if um and ev.get("author") == "ask_fern":
            usage.append({k: um.get(k) for k in ("promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount",
                                                 "totalTokenCount") if um.get(k) is not None})
        for p in (ev.get("content") or {}).get("parts") or []:
            if p.get("functionCall"):
                fc = p["functionCall"]
                tools.append(f"call {fc['name']}({json.dumps(fc.get('args'))[:200]})")
            if p.get("functionResponse"):
                fr = p["functionResponse"]
                tools.append(f"  <- {fr['name']}: {json.dumps(fr.get('response'))[:240]}")
            if p.get("text") and ev.get("author") == "ask_fern" and not p.get("thought"):
                answer = p["text"]
    return {"question": text, "status": r.status_code, "seconds": round(secs, 1), "tools": tools,
            "answer": answer.strip(), "ask_fern_model_calls": usage, "session": sid,
            "error": None if r.status_code == 200 else r.text[:300]}


def show(out: dict) -> None:
    print(f"Q: {out['question']}")
    for t in out["tools"]:
        print(f"   {t}")
    print(f"A: {out['answer'] or '(no answer) ' + str(out['error'])}")
    print(f"   [{out['seconds']} s, HTTP {out['status']}, Ask Fern model calls: {len(out['ask_fern_model_calls'])}]")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:]]
    path = None
    if "--json" in args:
        i = args.index("--json")
        path = args[i + 1]
        del args[i:i + 2]
    result = ask(" ".join(args))
    show(result)
    if path:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
