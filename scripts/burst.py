"""Chapters 17 and 18: send N tiny requests through LiteLLM and show who answered each one.

python scripts/burst.py --alias mesh-free-only --key ask_fern --n 22
For each request: HTTP status, the model group and the model that answered, the number of fallbacks LiteLLM
tried, the time, and for an error the provider's reason (for example the free tier's per-minute quota).
"""
import argparse
import json
import pathlib
import re
import time

import httpx

ap = argparse.ArgumentParser()
ap.add_argument("--alias", default="mesh-free")
ap.add_argument("--key", default="ask_fern", help="whose virtual key: ask_fern, fx_agent or looping_agent")
ap.add_argument("--n", type=int, default=5)
ap.add_argument("--gap", type=float, default=0.0, help="seconds between requests")
a = ap.parse_args()
env = pathlib.Path(f"local/secrets/{a.key}.env").read_text()
KEY = re.search(r"LITELLM_KEY=(\S+)", env).group(1)
summary = {}
for i in range(1, a.n + 1):
    t0 = time.perf_counter()
    r = httpx.post("http://litellm:4000/v1/chat/completions", timeout=120,
                   headers={"Authorization": f"Bearer {KEY}"},
                   json={"model": a.alias, "messages": [{"role": "user", "content": "Reply with the single word OK."}],
                         "max_tokens": 5})
    ms = (time.perf_counter() - t0) * 1000
    h = r.headers
    if r.status_code == 200:
        body = r.json()
        who = body.get("model", "?")
        line = (f"{i:3}  200  group={h.get('x-litellm-model-group', '?'):12} model={who:28} "
                f"fallbacks={h.get('x-litellm-attempted-fallbacks', '0')}  {ms:6.0f} ms")
        summary[who] = summary.get(who, 0) + 1
    else:
        try:
            msg = json.dumps(r.json())
        except Exception:
            msg = r.text
        reason = (re.search(r"(GenerateRequestsPer[\w-]+)", msg)
                  or re.search(r"(Rate limit exceeded[^.\"]*|RESOURCE_EXHAUSTED|high demand|not found[^\"]{0,60})", msg))
        retry = re.search(r'retryDelay[\\"]*: ?[\\"]*(\d+s)', msg)
        line = (f"{i:3}  {r.status_code}  {'RESOURCE_EXHAUSTED ' if 'RESOURCE_EXHAUSTED' in msg and reason and 'Generate' in reason.group(1) else ''}"
                f"{reason.group(1) if reason else msg[:120]}"
                f"{'  retry in ' + retry.group(1) if retry else ''}  {ms:6.0f} ms")
        summary[f"HTTP {r.status_code}"] = summary.get(f"HTTP {r.status_code}", 0) + 1
    print(line, flush=True)
    if a.gap:
        time.sleep(a.gap)
print("summary:", ", ".join(f"{k}: {v}" for k, v in summary.items()))
