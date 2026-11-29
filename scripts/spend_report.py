"""Chapters 17 and 18: what each agent's model calls cost, from LiteLLM's spend log.

python scripts/spend_report.py [--since-seconds 600] [--calls]
Groups LiteLLM's spend log by virtual key (one per agent): calls, input, output and thinking tokens, the cost at
list prices, and how many calls needed a fallback. --calls also lists every call. On the Gemini free tier your
bill is 0: the cost column is what the same calls would cost on the paid tier, from LiteLLM's price map.
"""
import argparse
import collections
import datetime
import os

import httpx

ap = argparse.ArgumentParser()
ap.add_argument("--since-seconds", type=int, default=600)
ap.add_argument("--calls", action="store_true")
a = ap.parse_args()
H = {"Authorization": f"Bearer {os.environ['LITELLM_MASTER_KEY']}"}
now = datetime.datetime.now(datetime.timezone.utc)
since = now - datetime.timedelta(seconds=a.since_seconds)
rows = httpx.get("http://litellm:4000/spend/logs", params={"summarize": "false"}, headers=H, timeout=60).json()


def t(s: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))


rows = sorted((r for r in rows if t(r["startTime"]) >= since), key=lambda r: r["startTime"])
agg = collections.defaultdict(lambda: collections.Counter())
for r in rows:
    md = r.get("metadata") or {}
    usage = md.get("usage_object") or {}
    thinking = ((usage.get("completion_tokens_details") or {}).get("reasoning_tokens")) or 0
    k = md.get("user_api_key_alias") or "?"
    c = agg[k]
    c["calls"] += 1
    c["failed"] += r.get("status") != "success"
    c["in"] += r.get("prompt_tokens") or 0
    c["out"] += r.get("completion_tokens") or 0
    c["thinking"] += thinking
    c["fallbacks"] += 1 if (md.get("attempted_fallbacks") or 0) else 0
    c["usd"] += r.get("spend") or 0.0
    if a.calls:
        print(f"{r['startTime'][11:19]}  {k:13} {r.get('model_group') or '-':12} {r.get('model') or '-':30} "
              f"in {r.get('prompt_tokens') or 0:5}  out {r.get('completion_tokens') or 0:4}  thinking {thinking:4}  "
              f"${r.get('spend') or 0:.6f}  {r.get('status')}  fallbacks {md.get('attempted_fallbacks') or 0}  "
              f"{r.get('request_duration_ms') or 0} ms")
print(f"LiteLLM spend log, last {a.since_seconds} s ({len(rows)} calls)")
print(f"{'key (agent)':14} {'calls':>5} {'failed':>6} {'input':>7} {'output':>7} {'thinking':>8} {'fallbacks':>9} {'USD (list price)':>17}")
tot = collections.Counter()
for k, c in sorted(agg.items()):
    tot.update(c)
    print(f"{k:14} {c['calls']:5} {c['failed']:6} {c['in']:7} {c['out']:7} {c['thinking']:8} {c['fallbacks']:9} {c['usd']:17.6f}")
print(f"{'total':14} {tot['calls']:5} {tot['failed']:6} {tot['in']:7} {tot['out']:7} {tot['thinking']:8} {tot['fallbacks']:9} {tot['usd']:17.6f}")
