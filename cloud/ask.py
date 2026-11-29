"""Ask an agent on Agent Runtime one question over A2A (HTTP+JSON), as you: your Application Default Credentials.

  python cloud/ask.py ask_fern "How much is 100 GBP in EUR?"
  python cloud/ask.py --wait fx_agent "Convert 1 GBP to EUR"     retry until the grants have spread (up to 4 min)
  python cloud/ask.py --json ask_fern "..."                       print the raw A2A task too
  python cloud/ask.py --card fx_agent                             the agent card the runtime serves

Prints the answer, the task state, and the time. A failed task is printed as it is, never as a made-up answer.
"""
import json
import os
import pathlib
import sys
import time
import uuid

import google.auth
import google.auth.transport.requests
import httpx

ROOT = pathlib.Path(__file__).resolve().parent
REGION = os.getenv("REGION", "europe-west1")


def token() -> str:
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(google.auth.transport.requests.Request())
    return creds.token


def base(name: str) -> str:
    rec = json.loads((ROOT / ".state" / f"{name}.json").read_text(encoding="utf-8"))
    return f"https://{REGION}-aiplatform.googleapis.com/v1beta1/{rec['name']}/a2a"


def texts(obj) -> list[str]:
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "text" and isinstance(v, str):
                out.append(v)
            else:
                out.extend(texts(v))
    elif isinstance(obj, list):
        for v in obj:
            out.extend(texts(v))
    return out


def answer_of(task: dict) -> tuple[str, str]:
    t = task.get("task", task)
    state = t.get("status", {}).get("state", "?")
    arts = texts(t.get("artifacts", []))
    if arts:
        return " ".join(arts).strip(), state
    msg = texts(t.get("status", {}).get("message", {}))
    if msg:
        return " ".join(msg).strip(), state
    hist = [m for m in t.get("history", []) if m.get("role") == "ROLE_AGENT"]
    return (" ".join(texts(hist[-1])).strip() if hist else ""), state


def send(name: str, text: str, timeout: float = 180) -> tuple[dict, float, int]:
    body = {"message": {"messageId": uuid.uuid4().hex, "role": "ROLE_USER", "parts": [{"text": text}]}}
    t0 = time.perf_counter()
    r = httpx.post(f"{base(name)}/message:send", json=body, timeout=timeout,
                   headers={"Authorization": f"Bearer {token()}", "Content-Type": "application/json",
                            "A2A-Version": "1.0"})  # without it the runtime assumes 0.3 and answers 400
    dt = time.perf_counter() - t0
    try:
        data = r.json()
    except Exception:
        data = {"raw": r.text[:300]}
    return data, dt, r.status_code


def ask(name: str, text: str, wait: bool = False, show_json: bool = False) -> int:
    deadline = time.time() + (240 if wait else 0)
    attempt = 0
    while True:
        attempt += 1
        data, dt, code = send(name, text)
        ans, state = answer_of(data) if code == 200 else (json.dumps(data)[:300], f"HTTP {code}")
        good = code == 200 and state == "TASK_STATE_COMPLETED" and ans
        if good or time.time() > deadline:
            break
        print(f"   attempt {attempt}: {state} after {dt:.1f} s ({ans[:90]}); waiting for the grants to spread ...",
              flush=True)
        time.sleep(20)
    print(f"Q ({name}): {text}")
    print(f"A: {ans}")
    print(f"   [{dt:.1f} s, {state}{f', attempt {attempt}' if wait else ''}]")
    if show_json:
        print(json.dumps(data, indent=1)[:4000])
    return 0 if good else 1


def card(name: str) -> None:
    r = httpx.get(f"{base(name)}/v1/card", headers={"Authorization": f"Bearer {token()}"}, timeout=30)
    print(json.dumps(r.json(), indent=1))


if __name__ == "__main__":
    args = sys.argv[1:]
    wait = "--wait" in args
    show = "--json" in args
    args = [a for a in args if a not in ("--wait", "--json")]
    if args and args[0] == "--card":
        card(args[1])
        sys.exit(0)
    sys.exit(ask(args[0], " ".join(args[1:]), wait=wait, show_json=show))
