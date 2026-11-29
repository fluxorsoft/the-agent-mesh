"""Serve fx_agent over A2A (JSON-RPC, agent card at /.well-known/agent-card.json) and keep it registered.

The card must advertise the address callers use (the gateway), or the caller's same-origin check fails:
the card is fetched from https://agentgateway:3001, so its RPC URL must be https://agentgateway:3001 too.
"""
import logging
import os
import time
from urllib.parse import urlparse

import httpx
from google.adk.a2a.utils.agent_to_a2a import to_a2a

logging.basicConfig(format="[%(levelname)s] %(name)s: %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)  # no line per heartbeat

from fx_agent.agent import root_agent  # noqa: E402
from mesh_common import registry_client, telemetry  # noqa: E402

PORT = int(os.getenv("PORT", "8081"))
PUBLIC_URL = os.getenv("PUBLIC_URL", f"http://localhost:{PORT}")
public = urlparse(PUBLIC_URL)
a2a_app = to_a2a(root_agent, host=public.hostname, port=public.port or 443, protocol=public.scheme)
app = telemetry.asgi(a2a_app)


def _own_card() -> dict:
    for _ in range(120):
        try:
            return httpx.get(f"http://127.0.0.1:{PORT}/.well-known/agent-card.json", timeout=3).json()
        except Exception:
            time.sleep(1)
    raise RuntimeError("fx_agent did not start")


if __name__ == "__main__":
    import uvicorn

    registry_client.keep_registered("a2a-agent", "fx_agent", PUBLIC_URL, team="treasury", card_fn=_own_card)
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="warning")
