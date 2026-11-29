"""Chapters 11 and 12: read agentgateway's JSON access log from stdin and print one line per request.

docker compose -f local/docker-compose.yml logs --no-log-prefix --since 2m agentgateway | python scripts/agw_log.py
Shows what the gateway knows about each call: the listener, the caller's identity (jwt.sub), the A2A or MCP
method, the status and the reason for a refusal. It never sees the conversation's text in these fields.
"""
import json
import sys

KEEP = ("listener.name", "route.name", "http.method", "http.path", "http.status", "jwt.sub", "a2a.method",
        "mcp.method", "mcp.resource.name", "reason", "error", "duration")
n = 0
for line in sys.stdin:
    line = line.strip()
    if not line.startswith("{"):
        continue
    try:
        e = json.loads(line)
    except ValueError:
        continue
    if "http.status" not in e:
        continue
    n += 1
    print("  ".join(f"{k}={e[k]}" for k in KEEP if k in e))
if not n:
    print("(no requests in this window)")
