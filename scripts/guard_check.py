"""Chapter 14: send one text to the guard and print each engine's verdict and findings.

python scripts/guard_check.py "My sort code is 00-00-00" --engines presidio_base,presidio
"""
import argparse

import httpx

ap = argparse.ArgumentParser()
ap.add_argument("text")
ap.add_argument("--engines", default="presidio,llmguard,urls")
a = ap.parse_args()
try:
    r = httpx.post("http://guard:8060/check", timeout=60,
                   json={"text": a.text, "engines": a.engines.split(","), "where": "lab"})
    body = r.json()
except Exception as exc:
    print(f"guard unreachable: {type(exc).__name__} (Ask Fern treats this as a block: fail closed)")
    raise SystemExit(0)
print(f"text: {a.text!r}")
for res in body["results"]:
    extra = f"  error: {res['error']}" if res.get("error") else ""
    print(f"  {res['engine']:14} {'BLOCK' if res['blocked'] else 'pass':5}  {', '.join(res['findings']) or '-'}"
          f"  ({res['ms']:.0f} ms){extra}")
print(f"  verdict: {'BLOCK' if body['blocked'] else 'pass'}")
