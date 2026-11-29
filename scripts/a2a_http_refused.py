"""Chapter 7: ADK will not call a remote agent over plain http unless it is on loopback.

python scripts/a2a_http_refused.py
Points a RemoteA2aAgent at http://agentgateway:3001 (plain http, not loopback) and prints ADK's refusal.
That is why the lab's gateway speaks HTTPS with a lab CA: an agent's token must not travel in clear text.
Then the same call over https, with Ask Fern's token, goes through.
"""
import asyncio
import pathlib

import httpx
from google.adk.agents.remote_a2a_agent import AGENT_CARD_WELL_KNOWN_PATH, RemoteA2aAgent
from google.adk.runners import InMemoryRunner
from google.genai import types


TOKEN = pathlib.Path("local/secrets/id/ask_fern/token.jwt").read_text().strip()


async def main() -> None:
    for url in ("http://agentgateway:3001", "https://agentgateway:3001"):
        agent = RemoteA2aAgent(name="fx_agent", agent_card=url + AGENT_CARD_WELL_KNOWN_PATH,
                               httpx_client=httpx.AsyncClient(
                                   timeout=120, headers={"Authorization": f"Bearer {TOKEN}"}))
        runner = InMemoryRunner(agent=agent, app_name="probe")
        s = await runner.session_service.create_session(app_name="probe", user_id="lab")
        try:
            out = ""
            async for ev in runner.run_async(user_id="lab", session_id=s.id, new_message=types.Content(
                    role="user", parts=[types.Part(text="Convert 1 GBP to EUR")])):
                if ev.error_message:
                    out = f"error: {ev.error_message[:200]}"
                    break
                elif ev.content and ev.content.parts:
                    out = "".join(p.text or "" for p in ev.content.parts)[:200] or out
            print(f"{url:28} -> {out}")
        except Exception as exc:
            print(f"{url:28} -> {type(exc).__name__}: {str(exc)[:220]}")


asyncio.run(main())
