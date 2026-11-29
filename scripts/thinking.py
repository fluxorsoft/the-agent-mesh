"""Chapter 18: the same question with and without thinking. Thinking tokens are billed as output tokens.

python scripts/thinking.py
Two calls through LiteLLM with Ask Fern's key on mesh-free-only: the model's default, then
reasoning_effort=medium. Prints the tokens (input, output, of which thinking) and the list-price cost of each.
"""
import pathlib
import re
import time

import httpx

KEY = re.search(r"LITELLM_KEY=(\S+)", pathlib.Path("local/secrets/ask_fern.env").read_text()).group(1)
Q = ("A customer asks: is it cheaper to send 500 pounds abroad in the app or at the branch? "
     "Answer in two sentences for a bank help page.")
for label, extra in (("default", {}), ("reasoning_effort=medium", {"reasoning_effort": "medium"})):
    for attempt in range(3):  # the free tier sometimes answers 503 "high demand": wait and try again
        t0 = time.perf_counter()
        r = httpx.post("http://litellm:4000/v1/chat/completions", timeout=120,
                       headers={"Authorization": f"Bearer {KEY}"},
                       json={"model": "mesh-free-only", "messages": [{"role": "user", "content": Q}], **extra})
        secs = time.perf_counter() - t0
        if r.status_code != 503:
            break
        print(f"{label:24} HTTP 503 (the model is busy), trying again in 5 s")
        time.sleep(5)
    if r.status_code != 200:
        print(f"{label:24} HTTP {r.status_code}: {r.text[:160]}")
        continue
    u = r.json()["usage"]
    think = (u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
    cost = float(r.headers.get("x-litellm-response-cost", "0") or 0)
    print(f"{label:24} input {u['prompt_tokens']:4}  output {u['completion_tokens']:5} (thinking {think:5})  "
          f"${cost:.6f} at list price  {secs:.1f} s")
