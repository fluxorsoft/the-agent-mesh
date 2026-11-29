"""Chapter 17: a looping agent hits its rate limit. Does it stall, or fail fast?

python scripts/rate_limit_demo.py [--turns 5]
The looping-agent key allows 3 requests a minute. The same small ADK agent asks 5 questions in a row:
  1. with the client's default retries: the 4th call waits for the limit to reset (the agent just stalls);
  2. with retries off (num_retries=0, max_retries=0, as every mesh agent is built): the 4th call fails at once
     with LiteLLM's 429, so a runaway loop shows up as an error you can alert on.
Run 2 starts after the minute is over.
"""
import argparse
import asyncio
import logging
import pathlib
import re
import time

from google.adk.agents import LlmAgent
from google.adk.runners import InMemoryRunner
from google.genai import types

import litellm

from mesh_common.models import mesh_model

litellm.suppress_debug_info = True
logging.disable(logging.CRITICAL)  # ADK logs the failed call with a full traceback; the lab prints one line instead

ap = argparse.ArgumentParser()
ap.add_argument("--turns", type=int, default=5)
ap.add_argument("--alias", default="mesh-free")
a = ap.parse_args()
KEY = re.search(r"LITELLM_KEY=(\S+)", pathlib.Path("local/secrets/looping_agent.env").read_text()).group(1)


async def run(fail_fast: bool) -> None:
    agent = LlmAgent(name="looping_agent", model=mesh_model(a.alias, KEY, fail_fast=fail_fast),
                     instruction="Answer in five words or fewer.")
    runner = InMemoryRunner(agent=agent, app_name="loop")
    s = await runner.session_service.create_session(app_name="loop", user_id="lab")
    print(f"--- {'retries off (fail fast)' if fail_fast else 'client default retries'}")
    for i in range(1, a.turns + 1):
        t0 = time.perf_counter()
        try:
            text = ""
            async for ev in runner.run_async(user_id="lab", session_id=s.id, new_message=types.Content(
                    role="user", parts=[types.Part(text=f"Question {i}: name a colour.")])):
                if ev.content and ev.content.parts:
                    text = "".join(p.text or "" for p in ev.content.parts) or text
                if ev.error_code:
                    text = f"ERROR {ev.error_code}: {ev.error_message[:100]}"
            print(f"turn {i}: {time.perf_counter() - t0:5.1f} s  {text.strip()[:110]}", flush=True)
        except Exception as exc:
            msg = re.sub(r"api_key: [0-9a-f]+", "api_key: <hash>", re.sub(r"\s+", " ", str(exc)))
            m = re.search(r"Rate limit exceeded[^.]*\.[^.]*\.", msg)
            print(f"turn {i}: {time.perf_counter() - t0:5.1f} s  FAILED {type(exc).__name__}: "
                  f"{m.group(0) if m else msg[:140]}", flush=True)


async def main():
    await run(fail_fast=False)
    print("(waiting 65 s for the limit to reset)", flush=True)
    await asyncio.sleep(65)
    await run(fail_fast=True)


asyncio.run(main())
