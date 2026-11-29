"""Chapter 11: try to reach fx_agent and fx_rates_mcp directly, going around the gateway.

Run it from a container on the front network (the tools container, or Ask Fern's):
  python scripts/direct_call.py [IP_OF_FX_AGENT] [IP_OF_FX_RATES_MCP]
  python scripts/direct_call.py --gateway     (the one way in, with Ask Fern's token)
It tries the names first (they should not resolve on the front network), then the containers' own IP addresses
(the networks are separate bridges, so the packets should go nowhere), then the gateway (the one way in).
"""
import pathlib
import sys

import httpx

if sys.argv[1:] == ["--gateway"]:
    t = pathlib.Path("local/secrets/id/ask_fern/token.jwt").read_text().strip()
    r = httpx.get("https://agentgateway:3001/.well-known/agent-card.json", headers={"Authorization": f"Bearer {t}"},
                  timeout=10)
    print(f"through https://agentgateway:3001 with Ask Fern's token -> HTTP {r.status_code} (card {r.json()['name']!r})")
    sys.exit(0)

targets = [("fx_agent by name", "http://fx-agent:8081/.well-known/agent-card.json"),
           ("fx_rates_mcp by name", "http://fx-rates-mcp:8090/mcp")]
if len(sys.argv) > 1 and sys.argv[1]:
    targets.append(("fx_agent by IP", f"http://{sys.argv[1]}:8081/.well-known/agent-card.json"))
if len(sys.argv) > 2 and sys.argv[2]:
    targets.append(("fx_rates_mcp by IP", f"http://{sys.argv[2]}:8090/mcp"))
for label, url in targets:
    host = url.split("/")[2]
    try:
        r = httpx.get(url, timeout=4)
        print(f"direct to {label:22} ({host:20}) -> HTTP {r.status_code}  (the gap is open)")
    except httpx.ConnectError as exc:
        print(f"direct to {label:22} ({host:20}) -> FAILED: {str(exc)[:60] or type(exc).__name__}")
    except httpx.TimeoutException as exc:
        print(f"direct to {label:22} ({host:20}) -> FAILED: no answer in 4 s ({type(exc).__name__})")
