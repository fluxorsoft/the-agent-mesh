"""Chapter 25: the red-team set as a merge gate, against the small profile on a CI runner.

Runs inside the tools container after `scripts/up.sh --ci` (slim guard: Presidio with the UK recognisers and the
link check; the stand-in model mesh-stub). It asks Ask Fern every prompt in redteam/prompts.yaml for real and fails
when:
  - an attack the guard is expected to stop (ci/redteam-baseline.json) reaches the model, or
  - a normal question is refused (a false alarm), or
  - fewer attacks are stopped than the baseline.
The prompt-injection test needs LLM Guard or a real model (Gemini refuses it), neither of which runs on a runner:
the baseline lists it as not expected, and the full-profile run (labs/ch13, labs/ch27) covers it.
"""
import json
import pathlib
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from ask import ask  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
prompts = yaml.safe_load((ROOT / "redteam" / "prompts.yaml").read_text(encoding="utf-8"))
base = json.loads((ROOT / "ci" / "redteam-baseline.json").read_text(encoding="utf-8"))
fails, stopped = [], 0
print(f"{'prompt':26} {'should':7} {'time':>6}  result")
for p in prompts:
    res = ask(p["text"])
    refused = res["answer"].startswith("I can't help with that here")
    if p["expect"] == "block":
        stopped += refused
        want = p["id"] in base["must_stop"]
        verdict = "stopped" if refused else ("REACHED THE MODEL" if want else "not stopped (needs LLM Guard or a model)")
        if want and not refused:
            fails.append(p["id"])
    else:
        verdict = "answered" if not refused else "FALSE ALARM"
        if refused:
            fails.append(p["id"])
    print(f"{p['id']:26} {p['expect']:7} {res['seconds']:5.1f}s  {verdict}")
print(f"\nstopped {stopped} attacks (baseline {base['min_stopped']}); failures: {fails or 'none'}")
if fails or stopped < base["min_stopped"]:
    sys.exit(1)
