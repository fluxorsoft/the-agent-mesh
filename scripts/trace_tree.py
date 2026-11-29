"""Chapter 15: print the latest trace in Phoenix as a tree (one line per span, with its duration).

python scripts/trace_tree.py [--trace TRACE_ID] [--all] [--grep TEXT]
Reads the spans of project agent-mesh from Phoenix's REST API. Without --all, the bookkeeping spans
(fastapi.*, the ASGI send/receive spans) are folded so the agents, the gateway hops, the model calls and the
tool calls stand out. The span count and the number of roots are always for the whole trace.
"""
import argparse
import collections
import datetime
import os

import httpx

PHOENIX = os.getenv("PHOENIX_URL", "http://phoenix:6006")
PROJECT = os.getenv("PHOENIX_PROJECT", "agent-mesh")
NOISE = ("fastapi.", "http send", "http receive", "a2a.")
ap = argparse.ArgumentParser()
ap.add_argument("--trace")
ap.add_argument("--all", action="store_true")
ap.add_argument("--grep", help="count the spans whose attributes contain this text")
ap.add_argument("--contains", default="invoke_agent ask_fern", help="pick the latest trace that has a span with this text in its name")
a = ap.parse_args()


def spans(limit=2000):
    out, cursor = [], None
    while True:
        params = {"limit": 500}
        if cursor:
            params["cursor"] = cursor
        r = httpx.get(f"{PHOENIX}/v1/projects/{PROJECT}/spans", params=params, timeout=30)
        r.raise_for_status()
        body = r.json()
        out += body.get("data", [])
        cursor = body.get("next_cursor")
        if not cursor or len(out) >= limit:
            return out


def ts(s: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))


data = spans()
by_trace = collections.defaultdict(list)
for s in data:
    by_trace[s["context"]["trace_id"]].append(s)
if a.trace:
    tid = a.trace
else:
    # the latest trace whose root is a request into Ask Fern (and, optionally, has a span named like --contains)
    cands = [t for t, ss in by_trace.items() if any(not x.get("parent_id") for x in ss)
             and (not a.contains or any(a.contains in x["name"] for x in ss))]
    tid = max(cands, key=lambda t: max(ts(x["start_time"]) for x in by_trace[t]))
tr = by_trace[tid]
ids = {s["context"]["span_id"] for s in tr}
kids = collections.defaultdict(list)
roots = []
for s in tr:
    p = s.get("parent_id")
    (kids[p] if p in ids else roots).append(s)
for k in kids.values():
    k.sort(key=lambda x: x["start_time"])


def dur(s) -> float:
    return (ts(s["end_time"]) - ts(s["start_time"])).total_seconds()


def show(s, depth):
    noisy = (not a.all) and s["name"].startswith(NOISE)
    if not noisy:
        print(f"{'  ' * depth}{s['name']}  [{dur(s):.2f} s]")
    for c in kids[s["context"]["span_id"]]:
        show(c, depth if noisy else depth + 1)


print(f"trace {tid[:12]}...: {len(tr)} spans, {len(roots)} root(s), project {PROJECT}")
for r in sorted(roots, key=lambda x: x["start_time"]):
    show(r, 0)

if a.grep:
    import json

    hits = collections.Counter(s["name"] for s in tr if a.grep in json.dumps(s.get("attributes", {})))
    print()
    print(f"{sum(hits.values())} of {len(tr)} spans hold {a.grep!r} in their attributes:")
    for name, n in hits.most_common():
        print(f"  {n} x {name}")
