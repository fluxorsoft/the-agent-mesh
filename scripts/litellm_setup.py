"""Make LiteLLM's teams and one virtual key per agent, and write each agent's key to its own env file.

Run by scripts/up.sh inside the tools container (it needs LITELLM_MASTER_KEY). Safe to run again: a team or a
key that already exists is kept; a key LiteLLM no longer knows (the database was wiped) is made again.

teams:  customer-help (Ask Fern), treasury (the FX agent)
keys:   ask-fern -> local/secrets/ask_fern.env, fx-agent -> local/secrets/fx_agent.env,
        looping-agent (customer-help, 3 requests a minute: chapter 17) -> local/secrets/looping_agent.env
"""
import os
import pathlib
import sys
import time

import httpx

BASE = os.getenv("LITELLM_BASE", "http://litellm:4000")
H = {"Authorization": f"Bearer {os.environ['LITELLM_MASTER_KEY']}"}
SECRETS = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "local/secrets")
MODELS = ["mesh-free", "mesh-free-2", "mesh-local", "mesh-free-only", "mesh-broken"]
TEAMS = {"customer-help": "Ask Fern, the customer-help chatbot", "treasury": "the FX agent and its rates server"}
KEYS = [  # alias, team, env file, extra settings
    ("ask-fern", "customer-help", "ask_fern.env", {"max_budget": 1.0}),
    ("fx-agent", "treasury", "fx_agent.env", {"max_budget": 1.0}),
    ("looping-agent", "customer-help", "looping_agent.env", {"max_budget": 0.1, "rpm_limit": 3}),
]

for _ in range(120):
    try:
        if httpx.get(f"{BASE}/health/liveliness", timeout=3).status_code == 200:
            break
    except Exception:
        pass
    time.sleep(2)
else:
    sys.exit("LiteLLM did not become ready")

teams = {t["team_alias"]: t["team_id"] for t in httpx.get(f"{BASE}/team/list", headers=H, timeout=30).json()
         if t.get("team_alias")}
for alias, desc in TEAMS.items():
    if alias not in teams:
        r = httpx.post(f"{BASE}/team/new", headers=H, timeout=30,
                       json={"team_alias": alias, "models": MODELS, "metadata": {"description": desc}})
        r.raise_for_status()
        teams[alias] = r.json()["team_id"]
        print(f"team {alias}: created")
    else:
        print(f"team {alias}: exists")


def key_ok(path: pathlib.Path) -> bool:
    if not path.exists():
        return False
    key = dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line).get("LITELLM_KEY", "")
    return bool(key) and httpx.get(f"{BASE}/key/info", params={"key": key}, headers=H, timeout=30).status_code == 200


for alias, team, env_file, extra in KEYS:
    path = SECRETS / env_file
    if key_ok(path):
        print(f"key {alias}: exists (team {team})")
        continue
    r = httpx.post(f"{BASE}/key/generate", headers=H, timeout=30, json={
        "key_alias": alias, "team_id": teams[team], "models": MODELS,
        "metadata": {"agent": alias, "team": team}, **extra})
    r.raise_for_status()
    path.write_text(f"LITELLM_KEY={r.json()['key']}\n")
    path.chmod(0o600)
    print(f"key {alias}: created (team {team}, {', '.join(f'{k}={v}' for k, v in extra.items())})")
