"""Chapter 9: look at the mesh registry.

python scripts/registry_show.py list [--all]          what is registered (and alive)
python scripts/registry_show.py resolve NAME KIND      what a caller gets for a name
python scripts/registry_show.py register-direct        try to register fx_agent's own address (refused)
python scripts/registry_show.py watch NAME KIND [S]    print the entry's heartbeat age until it drops out
"""
import sys
import time

import httpx

R = "http://registry:8070"
cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
if cmd == "list":
    rows = httpx.get(f"{R}/entries", params={"all": "--all" in sys.argv}, timeout=10).json()
    print(f"{'kind':11} {'name':13} {'team':14} {'address (the gateway)':32} {'alive':5} heartbeat")
    for e in sorted(rows, key=lambda x: (x["kind"], x["name"])):
        print(f"{e['kind']:11} {e['name']:13} {e['team']:14} {e['url']:32} {str(e['alive']):5} "
              f"{e['seconds_since_heartbeat']:.0f} s ago")
elif cmd == "resolve":
    r = httpx.get(f"{R}/entries/{sys.argv[3]}/{sys.argv[2]}", timeout=10)
    body = r.json()
    print(f"HTTP {r.status_code}: " + (f"{body['name']} -> {body['url']} (team {body['team']})" if r.status_code == 200
                                       else body.get("detail", "")))
elif cmd == "register-direct":
    r = httpx.post(f"{R}/entries", timeout=10, json={"kind": "a2a-agent", "name": "fx_agent_direct",
                                                     "url": "http://fx-agent:8081", "team": "treasury"})
    print(f"HTTP {r.status_code}: {r.json().get('detail', r.json())}")
elif cmd == "watch":
    name, kind = sys.argv[2], sys.argv[3]
    limit = float(sys.argv[4]) if len(sys.argv) > 4 else 60
    t0 = time.time()
    while time.time() - t0 < limit:
        r = httpx.get(f"{R}/entries/{kind}/{name}", timeout=10)
        age = r.json().get("seconds_since_heartbeat") if r.status_code == 200 else None
        print(f"t+{time.time() - t0:4.0f} s  resolve {name}: HTTP {r.status_code}"
              + (f" (last heartbeat {age:.0f} s ago)" if age is not None else f"  {r.json().get('detail')}"),
              flush=True)
        if r.status_code != 200:
            break
        time.sleep(5)
