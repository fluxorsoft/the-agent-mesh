"""Client for the mesh registry: agents and MCP servers find each other by name, never by a typed address.

A service registers once, then sends a heartbeat every REGISTRY_HEARTBEAT_S seconds. If it stops (a crash,
`docker compose stop`), the registry drops it after its time to live, so callers stop finding a dead agent.
"""
import logging
import os
import threading
import time

import httpx

try:  # registry calls (a heartbeat every 10 s) are bookkeeping: keep them out of the traces
    from opentelemetry.instrumentation.utils import suppress_instrumentation as _quiet
except Exception:  # pragma: no cover
    from contextlib import nullcontext as _quiet

log = logging.getLogger("mesh.registry")
REGISTRY_URL = os.getenv("REGISTRY_URL", "http://registry:8070").rstrip("/")
HEARTBEAT_S = float(os.getenv("REGISTRY_HEARTBEAT_S", "10"))


def register(kind: str, name: str, url: str, team: str, card: dict | None = None, retries: int = 60) -> dict:
    body = {"kind": kind, "name": name, "url": url, "team": team, "card": card or {}}
    for attempt in range(retries):
        try:
            with _quiet():
                r = httpx.post(f"{REGISTRY_URL}/entries", json=body, timeout=5)
        except Exception as exc:
            log.warning("register %s failed (%s), retry %d", name, exc, attempt + 1)
            time.sleep(2)
            continue
        if r.status_code == 400:  # refused by policy (for example an address that is not the gateway)
            raise ValueError(r.json().get("detail"))
        if r.status_code < 300:
            log.info("registered %s %s -> %s", kind, name, url)
            return r.json()
        log.warning("register %s: HTTP %s, retry %d", name, r.status_code, attempt + 1)
        time.sleep(2)
    raise RuntimeError(f"could not register {name} in the registry at {REGISTRY_URL}")


def keep_registered(kind: str, name: str, url: str, team: str, card_fn=None) -> threading.Thread:
    """Register, then send a heartbeat for ever in a daemon thread (re-register if the registry forgot us)."""

    def loop():
        card = card_fn() if card_fn else {}
        register(kind, name, url, team, card)
        while True:
            time.sleep(HEARTBEAT_S)
            try:
                with _quiet():
                    r = httpx.post(f"{REGISTRY_URL}/entries/{kind}/{name}/heartbeat", timeout=5)
                if r.status_code == 404:
                    register(kind, name, url, team, card)
            except Exception as exc:
                log.warning("heartbeat for %s failed: %s", name, exc)

    t = threading.Thread(target=loop, daemon=True, name=f"registry-{name}")
    t.start()
    return t


def resolve(name: str, kind: str, wait_s: float = 120) -> dict:
    """Return the live registry entry for `name`, waiting up to wait_s seconds for it to appear."""
    deadline = time.time() + wait_s
    while True:
        try:
            with _quiet():
                r = httpx.get(f"{REGISTRY_URL}/entries/{kind}/{name}", timeout=5)
            if r.status_code == 200:
                return r.json()
        except Exception as exc:
            log.warning("registry not reachable yet: %s", exc)
        if time.time() > deadline:
            raise LookupError(f"{kind} {name} is not alive in the registry at {REGISTRY_URL}")
        time.sleep(2)


def alive(name: str, kind: str) -> bool:
    """One quick look: is `name` registered and still sending heartbeats?"""
    try:
        with _quiet():
            return httpx.get(f"{REGISTRY_URL}/entries/{kind}/{name}", timeout=3).status_code == 200
    except Exception:
        return False


def known(name: str, kind: str) -> dict | None:
    """The last registered entry for `name`, alive or not (a catalogue lookup, no waiting)."""
    try:
        with _quiet():
            rows = httpx.get(f"{REGISTRY_URL}/entries", params={"kind": kind, "all": True}, timeout=5).json()
        for e in rows:
            if e["name"] == name:
                return e
    except Exception:
        return None
    return None
