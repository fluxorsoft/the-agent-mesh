"""Chapter 23: ask one question, then read its spans back from Cloud Trace and print them as a tree.

  python cloud/trace_cloud.py --ask "How much is 100 GBP in EUR?"
  python cloud/trace_cloud.py --since-minutes 10            the traces of the last minutes, no new question

Answers the chapter's question with data: is one customer question ONE trace across Ask Fern, the FX agent and the
MCP server, or does the trace split at the A2A hop? Bookkeeping spans (a2a.server.events...) are folded.
"""
import argparse
import datetime as dt
import os
import pathlib
import sys
import time

import httpx

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ask  # noqa: E402

PROJECT = os.environ["PROJECT_ID"]
NOISE = ("a2a.server.events",)


def iso(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse(s: str) -> dt.datetime:
    s = s.rstrip("Z")
    if "." in s:
        head, frac = s.split(".")
        s = f"{head}.{frac[:6]}"
        return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%f")
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S")


def traces(start: dt.datetime, end: dt.datetime) -> list[dict]:
    out, token = [], None
    while True:
        params = {"startTime": iso(start), "endTime": iso(end), "view": "COMPLETE", "pageSize": 100}
        if token:
            params["pageToken"] = token
        r = httpx.get(f"https://cloudtrace.googleapis.com/v1/projects/{PROJECT}/traces", params=params,
                      headers={"Authorization": f"Bearer {ask.token()}"}, timeout=60)
        r.raise_for_status()
        d = r.json()
        out += d.get("traces", [])
        token = d.get("nextPageToken")
        if not token:
            return out


def show(tr: dict) -> None:
    spans = tr.get("spans", [])
    by_id = {s["spanId"]: s for s in spans}
    kids: dict[str, list] = {}
    for s in spans:
        kids.setdefault(s.get("parentSpanId", "0"), []).append(s)
    roots = [s for s in spans if s.get("parentSpanId", "0") not in by_id]
    noise = sum(s["name"].startswith(NOISE) for s in spans)
    print(f"trace {tr['traceId'][:12]}...: {len(spans)} spans ({noise} bookkeeping, folded), {len(roots)} root(s)")

    def walk(s, depth):
        if s["name"].startswith(NOISE):
            return
        d = (parse(s["endTime"]) - parse(s["startTime"])).total_seconds()
        if depth <= 6:
            print(f"  {'  ' * depth}{s['name'][:70]:<{72 - 2 * depth}} {d:7.2f} s")
        for k in sorted(kids.get(s["spanId"], []), key=lambda x: x["startTime"]):
            walk(k, depth + 1)

    for r in sorted(roots, key=lambda x: x["startTime"]):
        walk(r, 0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ask")
    ap.add_argument("--since-minutes", type=float, default=0)
    a = ap.parse_args()
    start = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - dt.timedelta(minutes=a.since_minutes or 0.2)
    if a.ask:
        ask.ask("ask_fern", a.ask)
    print("waiting 60 s for the spans to reach Cloud Trace ...", flush=True)
    time.sleep(60)
    trs = [t for t in traces(start, dt.datetime.now(dt.timezone.utc).replace(tzinfo=None))
           if any(s["name"].startswith(("invoke_agent", "invoke_workflow", "call_llm", "generate_content"))
                  for s in t.get("spans", []))]
    fern = [t for t in trs if any("ask_fern" in s["name"] for s in t["spans"])]
    fx = [t for t in trs if any("fx_agent" in s["name"] and s["name"].startswith("invoke_agent") for s in t["spans"])]
    both = [t for t in fern if t in fx]
    print(f"agent traces since {start:%H:%M:%S}: {len(trs)} (with Ask Fern: {len(fern)}, with the FX agent's own "
          f"invoke_agent span: {len(fx)}, both in one trace: {len(both)})")
    for t in (both or fern)[-1:] + ([] if both else fx[-1:]):
        show(t)
    print("verdict:", "ONE trace across the A2A hop" if both else "the trace SPLITS at the A2A hop (two traces)")


if __name__ == "__main__":
    main()
