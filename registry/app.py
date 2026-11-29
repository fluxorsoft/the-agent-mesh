"""The mesh registry: a small catalogue of A2A agent cards and MCP servers, found by name.

kind is "a2a-agent" or "mcp-server". Three rules:
1. The url is the address callers must use: the gateway, never the service itself. A url whose host is not in
   REGISTRY_ALLOWED_HOSTS is refused, so nobody can bypass the gateway's policy by reading the registry.
2. Every entry must send a heartbeat. An entry with no heartbeat for REGISTRY_TTL_S seconds is not alive:
   resolve answers 404 and the list hides it (add ?all=true to see it, marked alive=false).
3. Entries are kept in a JSON file on a volume, so a restart keeps them.
"""
import html
import json
import os
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

DATA = os.getenv("REGISTRY_FILE", "/data/registry.json")
TTL_S = float(os.getenv("REGISTRY_TTL_S", "30"))
ALLOWED_HOSTS = {h for h in os.getenv("REGISTRY_ALLOWED_HOSTS", "agentgateway").split(",") if h}
KINDS = {"a2a-agent", "mcp-server"}
_lock = threading.Lock()


def _load() -> dict:
    try:
        with open(DATA, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def _save(entries: dict) -> None:
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    tmp = DATA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=2)
    os.replace(tmp, DATA)


def _now() -> float:
    return time.time()


def _view(e: dict) -> dict:
    age = round(_now() - e.get("last_seen", 0), 1)
    return {**e, "seconds_since_heartbeat": age, "alive": age <= TTL_S}


class Entry(BaseModel):
    kind: str
    name: str
    url: str
    team: str
    card: dict = {}


app = FastAPI(title="Fernhollow mesh registry", version="1.0.0")


@app.get("/healthz")
def healthz():
    return {"ok": True, "ttl_s": TTL_S, "allowed_hosts": sorted(ALLOWED_HOSTS)}


@app.post("/entries", status_code=201)
def register(entry: Entry):
    if entry.kind not in KINDS:
        raise HTTPException(400, f"kind must be one of {sorted(KINDS)}")
    host = urlparse(entry.url).hostname or ""
    if ALLOWED_HOSTS and host not in ALLOWED_HOSTS:
        raise HTTPException(400, f"refused: {entry.url} is not behind the gateway (allowed hosts: {sorted(ALLOWED_HOSTS)})")
    with _lock:
        entries = _load()
        record = entry.model_dump()
        record["registered"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        record["last_seen"] = _now()
        entries[f"{entry.kind}/{entry.name}"] = record
        _save(entries)
    return _view(record)


@app.post("/entries/{kind}/{name}/heartbeat")
def heartbeat(kind: str, name: str):
    with _lock:
        entries = _load()
        e = entries.get(f"{kind}/{name}")
        if not e:
            raise HTTPException(404, f"{kind} {name} is not registered")
        e["last_seen"] = _now()
        _save(entries)
    return {"ok": True}


@app.get("/entries")
def list_entries(kind: str | None = None, all: bool = False):
    views = [_view(e) for e in _load().values() if kind is None or e["kind"] == kind]
    return [v for v in views if all or v["alive"]]


@app.get("/entries/{kind}/{name}")
def resolve(kind: str, name: str):
    e = _load().get(f"{kind}/{name}")
    if not e:
        raise HTTPException(404, f"{kind} {name} is not registered")
    v = _view(e)
    if not v["alive"]:
        raise HTTPException(404, f"{kind} {name} has sent no heartbeat for {v['seconds_since_heartbeat']} s "
                                 f"(time to live {TTL_S:.0f} s): not alive")
    return v


@app.delete("/entries/{kind}/{name}")
def deregister(kind: str, name: str):
    with _lock:
        entries = _load()
        if entries.pop(f"{kind}/{name}", None) is None:
            raise HTTPException(404, f"{kind} {name} is not registered")
        _save(entries)
    return {"deleted": f"{kind}/{name}"}


@app.get("/", response_class=HTMLResponse)
def page():
    rows = []
    for v in sorted((_view(e) for e in _load().values()), key=lambda x: (x["kind"], x["name"])):
        card = v.get("card") or {}
        detail = card.get("description") or ", ".join(card.get("tools", [])) or ""
        state = "alive" if v["alive"] else "not alive"
        rows.append(
            f"<tr class='{'ok' if v['alive'] else 'dead'}'><td>{html.escape(v['kind'])}</td><td><b>{html.escape(v['name'])}</b></td>"
            f"<td>{html.escape(v['team'])}</td><td><code>{html.escape(v['url'])}</code></td><td>{html.escape(detail)}</td>"
            f"<td>{state} ({v['seconds_since_heartbeat']:.0f} s)</td></tr>")
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Mesh registry</title>
<style>body{{font:15px system-ui,sans-serif;margin:24px;color:#1e1b4b}}table{{border-collapse:collapse}}
td,th{{border:1px solid #c7d2fe;padding:6px 10px;text-align:left}}th{{background:#eef2ff}}
tr.dead td{{color:#9ca3af}}code{{font-size:13px}}</style></head><body>
<h2>Fernhollow mesh registry</h2><p>Every address is the gateway's. Time to live {TTL_S:.0f} s.</p>
<table><tr><th>Kind</th><th>Name</th><th>Team</th><th>Address (the gateway)</th><th>What it does</th><th>Heartbeat</th></tr>
{''.join(rows) or '<tr><td colspan=6>empty</td></tr>'}</table></body></html>"""
