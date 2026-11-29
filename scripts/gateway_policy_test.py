"""Prove the gateway's policy: only ask_fern may call fx_agent, only fx_agent may call fx_rates_mcp.

Runs in the tools container (on the mesh's network, trusting the lab CA):
  bash -c '. scripts/lib.sh; tools python scripts/gateway_policy_test.py'
Each identity's token is read from local/secrets/id/<name>/token.jwt; "none" sends no token.
"""
import pathlib

import httpx

IDS = pathlib.Path("local/secrets/id")
A2A = "https://agentgateway:3001/.well-known/agent-card.json"
MCP = "https://agentgateway:3002/mcp"
INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "policy-test", "version": "1"}}}
callers = ["ask_fern", "fx_agent", "intruder"]
if (IDS / "ask_fern-expired" / "token.jwt").exists():
    callers.append("ask_fern-expired")
callers.append("none")


def short(r: httpx.Response) -> str:
    body = r.text.strip().replace("\n", " ")
    if r.status_code == 200 and r.headers.get("content-type", "").startswith("application/json") and "name" in body:
        try:
            return f"card '{r.json()['name']}'"
        except Exception:
            pass
    if r.status_code == 200:
        sid = r.headers.get("mcp-session-id")
        return "MCP session opened" if sid else body[:40]
    return body[:48]


print(f"{'caller (JWT sub)':18} | {'A2A: GET fx_agent card (:3001)':44} | MCP: initialize fx_rates_mcp (:3002)")
print("-" * 112)
for who in callers:
    h = {}
    if who != "none":
        h["Authorization"] = f"Bearer {(IDS / who / 'token.jwt').read_text().strip()}"
    a = httpx.get(A2A, headers=h, timeout=10)
    m = httpx.post(MCP, headers={**h, "accept": "application/json, text/event-stream",
                                 "content-type": "application/json"}, json=INIT, timeout=10)
    print(f"{who:18} | {a.status_code} {short(a):40} | {m.status_code} {short(m)}")
