"""Chapter 17: LiteLLM's teams and virtual keys (one per agent), with limits and spend. Keys are never printed.

python scripts/litellm_keys.py
"""
import os

import httpx

H = {"Authorization": f"Bearer {os.environ['LITELLM_MASTER_KEY']}"}
B = "http://litellm:4000"
teams = httpx.get(f"{B}/team/list", headers=H, timeout=30).json()
names = {t["team_id"]: t.get("team_alias") for t in teams}
print(f"{'team':14} {'spend USD':>10}  models")
for t in sorted(teams, key=lambda x: x.get("team_alias") or ""):
    print(f"{t.get('team_alias'):14} {t.get('spend') or 0:10.6f}  {', '.join(t.get('models') or [])}")
keys = httpx.get(f"{B}/key/list", headers=H, params={"return_full_object": "true", "size": 100}, timeout=30).json()
print(f"\n{'key alias':14} {'team':14} {'spend USD':>10} {'budget':>7} {'rpm limit':>9}")
for k in sorted(keys.get("keys", []), key=lambda x: x.get("key_alias") or ""):
    if not isinstance(k, dict) or not k.get("key_alias"):
        continue
    print(f"{k['key_alias']:14} {names.get(k.get('team_id'), '-'):14} {k.get('spend') or 0:10.6f} "
          f"{k.get('max_budget') if k.get('max_budget') is not None else '-':>7} "
          f"{k.get('rpm_limit') if k.get('rpm_limit') is not None else '-':>9}")
