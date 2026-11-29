"""Chapter 18: a virtual key with a tiny budget, spent until LiteLLM refuses it. The key is never printed.

python scripts/budget_demo.py --budget 0.0001
Makes a throwaway key `budget-demo` (team customer-help) with max_budget=BUDGET, sends the same longish question on
mesh-free until LiteLLM refuses the key (or --max requests), prints status, the key's spend after each call, and the
refusal LiteLLM gives, then deletes the key.
"""
import argparse
import json
import os
import time

import httpx

ap = argparse.ArgumentParser()
ap.add_argument("--budget", type=float, default=0.0001)
ap.add_argument("--alias", default="mesh-free")
ap.add_argument("--max", type=int, default=15)
a = ap.parse_args()
B = "http://litellm:4000"
H = {"Authorization": f"Bearer {os.environ['LITELLM_MASTER_KEY']}"}

teams = {t.get("team_alias"): t["team_id"] for t in httpx.get(f"{B}/team/list", headers=H, timeout=30).json()}
old = httpx.get(f"{B}/key/list", headers=H, params={"key_alias": "budget-demo", "return_full_object": "true"},
                timeout=30).json().get("keys", [])
if old:  # a key left by an earlier run
    httpx.post(f"{B}/key/delete", headers=H, json={"key_aliases": ["budget-demo"]}, timeout=30)
r = httpx.post(f"{B}/key/generate", headers=H, timeout=30, json={
    "key_alias": "budget-demo", "team_id": teams["customer-help"], "models": ["mesh-free", "mesh-free-2", "mesh-local"],
    "max_budget": a.budget})
r.raise_for_status()
KEY = r.json()["key"]
print(f"key budget-demo: created (team customer-help, max_budget={a.budget} USD, asking {a.alias}; key not printed)")

# about 1,500 tokens of fake branch notes, so each call costs a visible amount at list price
notes = " ".join(f"Note {i}: the Leeds branch keeps leaflets about savings, cards and travel money on shelf {i}."
                  for i in range(1, 90))
msg = [{"role": "user", "content": notes + "\nIn one word: which city is the branch in?"}]

for i in range(1, a.max + 1):
    t0 = time.perf_counter()
    resp = httpx.post(f"{B}/v1/chat/completions", headers={"Authorization": f"Bearer {KEY}"}, timeout=120,
                      json={"model": a.alias, "messages": msg, "max_tokens": 5})
    ms = (time.perf_counter() - t0) * 1000
    time.sleep(1)
    info = httpx.get(f"{B}/key/info", headers=H, params={"key": KEY}, timeout=30).json().get("info", {})
    spend = info.get("spend") or 0
    if resp.status_code == 200:
        u = resp.json().get("usage", {})
        who = resp.json().get("model", "?")
        print(f"{i:3}  200  {who:22} {u.get('prompt_tokens', '?'):>5} in {u.get('completion_tokens', '?'):>3} out  "
              f"key spend {spend:.7f} of {a.budget}  {ms:5.0f} ms", flush=True)
    else:
        try:
            err = resp.json().get("error", {})
            text = err.get("message", json.dumps(err)) if isinstance(err, dict) else str(err)
        except Exception:
            text = resp.text
        print(f"{i:3}  {resp.status_code}  REFUSED by LiteLLM: {text[:230]}  {ms:5.0f} ms", flush=True)
        print(f"     key spend {spend:.7f} of {a.budget}")
        break
else:
    print(f"not refused after {a.max} requests (spend {spend:.7f})")

httpx.post(f"{B}/key/delete", headers=H, json={"key_aliases": ["budget-demo"]}, timeout=30).raise_for_status()
print("key budget-demo: deleted")
