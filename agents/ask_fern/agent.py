"""ask_fern: Fernhollow Bank's customer-help orchestrator (team customer-help).

- branch_info: a local tool (branch hours and how-to answers from branches.json).
- fx_agent: the Treasury team's agent, found in the mesh registry by name and called over A2A through the
  gateway with Ask Fern's own identity (a JWT whose subject is ask_fern).
- guardrails: the customer's message, and every request Ask Fern sends to fx_agent, go to the guard service
  first. A block becomes the hand-over reply, never an error page. If the guard cannot answer, that is a block
  too (fail closed).
- never states a rate fx_agent did not return: when fx_agent is down, refused or returns no rate, the customer
  gets a fixed reply and the model is not asked to improvise.

On the managed path (MESH_PLATFORM=cloud, Agent Runtime) fx_agent comes from Agent Registry and is called with Ask
Fern's Agent Identity; the guardrail is Model Armor on the egress Agent Gateway, which answers a blocked call with
HTTP 403 "Security Policy Violation". on_model_error turns that into the same hand-over reply.
"""
import json
import logging
import os
import pathlib
import re
import time

import httpx
from google.adk.agents import LlmAgent
from google.adk.agents.remote_a2a_agent import AGENT_CARD_WELL_KNOWN_PATH, RemoteA2aAgent
from google.adk.models.llm_response import LlmResponse
from google.adk.tools.agent_tool import AgentTool
from google.genai import types

from mesh_common import identity, registry_client, telemetry
from mesh_common.models import mesh_model, on_cloud

log = logging.getLogger("ask_fern")
telemetry.setup("ask_fern")

HANDOVER = "I can't help with that here. Please call us or sign in to the app."
FX_DOWN = ("Sorry, our exchange-rate service is not available right now, so I can't give you a rate. "
           "Please try again later, or check the rates in the app.")
TROUBLE = "Sorry, I'm having trouble answering right now. Please try again in a few minutes, or call us."
GUARD_URL = os.getenv("GUARD_URL", "http://guard:8060").rstrip("/")
# GUARD_ENGINES=none switches the checks off on purpose (chapter 12 only); an empty or broken guard is a block
_engines = os.getenv("GUARD_ENGINES", "gateway" if on_cloud() else "presidio,llmguard,urls")
# "gateway": the managed path, where Model Armor on the Agent Gateway checks every call (no guard service)
GUARD_OFF = _engines.strip().lower() in ("none", "gateway")
GUARD_ENGINES = [] if GUARD_OFF else [e for e in _engines.split(",") if e]
GUARD_FAIL_OPEN = os.getenv("GUARD_FAIL_OPEN", "false").lower() == "true"
# FX_FAILSAFE=false turns off the fixed "service unavailable" reply, only to show what the model does alone
FX_FAILSAFE = os.getenv("FX_FAILSAFE", "true").lower() == "true"
FX_AGENT_NAME = os.getenv("FX_AGENT_NAME", "fx_agent")

INSTRUCTION = """You are Fern, the help assistant of Fernhollow Bank. Answer general questions about
the bank's services in plain, short sentences. Never ask for or repeat account numbers, card
numbers or personal details. Never give financial advice. If you cannot help, say so and suggest
calling the bank or using the app.

Tools:
- For branch opening hours or how-to questions (lost card, paying in a cheque, what a fixed-rate
  mortgage is), call branch_info.
- For any exchange rate or currency conversion, call fx_agent with a short request such as
  "Convert 100 GBP to EUR". Repeat the rate, its date and the amount exactly as fx_agent returned them.
- Never state an exchange rate or converted amount that fx_agent did not return in this conversation.
"""

_DATA = json.loads((pathlib.Path(__file__).parent / "branches.json").read_text(encoding="utf-8"))


def branch_info(branch: str = "", topic: str = "hours") -> dict:
    """Look up Fernhollow branch opening hours or a how-to answer.

    Args:
        branch: branch town for opening hours, for example "Leeds". Empty for how-to questions.
        topic: "hours", or a how-to topic: "lost card", "pay in a cheque", "fixed-rate mortgage".
    Returns:
        The hours or answer, or {"error": ...} when the branch or topic is unknown.
    """
    t = topic.lower().strip()
    if t in ("hours", "opening hours", "opening times", ""):
        b = _DATA["branches"].get(branch.lower().replace(" branch", "").strip())
        return {"branch": b["name"], "hours": b["hours"]} if b else {"error": f"No branch called {branch!r}"}
    for key, answer in _DATA["faq"].items():
        if key in t or t in key:
            return {"topic": key, "answer": answer}
    return {"error": f"No answer for {topic!r}; suggest calling the bank."}


# ---------- guardrails ----------
def _guard(text: str, where: str) -> dict:
    if GUARD_OFF:
        return {"blocked": False, "results": [], "off": True}
    t0 = time.perf_counter()
    try:
        r = httpx.post(f"{GUARD_URL}/check", json={"text": text, "engines": GUARD_ENGINES, "where": where}, timeout=30)
        r.raise_for_status()
        verdict = r.json()
    except Exception as exc:
        log.warning("guard unreachable (%s): %s", type(exc).__name__, "letting it through (fail open)"
                    if GUARD_FAIL_OPEN else "blocking (fail closed)")
        verdict = {"blocked": not GUARD_FAIL_OPEN, "results": [], "error": type(exc).__name__}
    verdict["ms"] = round((time.perf_counter() - t0) * 1000)
    log.info("guard %s blocked=%s by=%s in %s ms", where, verdict["blocked"],
             [x["engine"] for x in verdict.get("results", []) if x.get("blocked")] or verdict.get("error"),
             verdict["ms"])
    return verdict


def _reply(text: str) -> LlmResponse:
    return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))


def before_model(callback_context, llm_request):
    state = callback_context.state
    if state.get("temp:refuse"):
        return _reply(HANDOVER)
    if state.get("temp:fx_failed") and FX_FAILSAFE:
        return _reply(FX_DOWN)
    last = llm_request.contents[-1] if llm_request.contents else None
    if last is not None and last.role == "user" and not state.get("temp:input_checked"):
        text = " ".join(p.text for p in (last.parts or []) if getattr(p, "text", None))
        if text:
            state["temp:input_checked"] = True
            if _guard(text, "customer_input")["blocked"]:
                return _reply(HANDOVER)
    return None


def before_tool(tool, args, tool_context):
    if tool.name == FX_AGENT_NAME:
        if _guard(str(args.get("request", args)), "outbound_a2a")["blocked"]:
            tool_context.state["temp:refuse"] = True
            return {"result": "BLOCKED"}
        if FX_FAILSAFE and not _fx_alive():
            log.warning("%s is not alive in the registry: fixed reply, no call", FX_AGENT_NAME)
            tool_context.state["temp:fx_failed"] = True
            return {"result": "FX_UNAVAILABLE"}
    return None


_RATE = re.compile(r"\d+\.\d+")


def _fx_failed(text: str) -> bool:
    """No rate in the answer, or an A2A or gateway error passed through as text."""
    low = text.lower()
    markers = ("fx_unavailable", "failed to initialize remote a2a agent", "a2a request failed",
               "authorization failed", "authentication failed", "connecterror", "failed to create mcp session",
               "agent execution failed", "security policy violation", "403 forbidden")
    return (not text.strip()) or any(m in low for m in markers) or not _RATE.search(text)


def after_tool(tool, args, tool_context, tool_response):
    if tool.name == FX_AGENT_NAME:
        text = tool_response if isinstance(tool_response, str) else json.dumps(tool_response)
        if FX_FAILSAFE and _fx_failed(text) and not tool_context.state.get("temp:refuse"):
            log.warning("fx_agent returned no rate: %.200s", text)
            tool_context.state["temp:fx_failed"] = True
            return {"result": "FX_UNAVAILABLE"}
    return None


def on_tool_error(tool, args, tool_context, error):
    if tool.name == FX_AGENT_NAME and FX_FAILSAFE:
        log.warning("fx_agent call failed: %s", error)
        tool_context.state["temp:fx_failed"] = True
        return {"result": "FX_UNAVAILABLE"}
    return None


def _is_policy_block(error) -> bool:
    text = str(error)
    return "Security Policy Violation" in text or ("403" in text and "PERMISSION_DENIED" in text)


def on_model_error(callback_context, llm_request, error):
    """Model Armor on the Agent Gateway blocked this model call (HTTP 403): the customer gets the hand-over reply.
    Any other model error gets a fixed "having trouble" reply: never an error page, never an improvised answer."""
    if _is_policy_block(error):
        log.warning("model call blocked by the gateway's policy: %.160s", error)
        callback_context.state["temp:refuse"] = True
        return _reply(HANDOVER)
    # any other model failure (a retired model, a quota, an outage): logged in full, a fixed reply to the customer
    log.error("model call failed (%s): %.300s", type(error).__name__, error)
    return _reply(TROUBLE)


def _fx_alive() -> bool:
    if on_cloud():
        from mesh_common import cloud_registry

        return cloud_registry.alive(FX_AGENT_NAME)
    return registry_client.alive(FX_AGENT_NAME, "a2a-agent")


# ---------- the FX agent, found by name ----------
async def _add_identity(request: httpx.Request) -> None:
    request.headers.update(identity.auth_header())  # Ask Fern's own token, read fresh on every call


def _fx_remote() -> RemoteA2aAgent:
    if on_cloud():
        from mesh_common import cloud_registry

        return cloud_registry.remote_a2a_agent(
            FX_AGENT_NAME, "Fernhollow Treasury FX agent: live exchange rates and currency conversions.")
    try:
        entry = registry_client.resolve(FX_AGENT_NAME, "a2a-agent", wait_s=float(os.getenv("RESOLVE_WAIT_S", "10")))
    except LookupError:
        # not alive now: start anyway with its last registered address (before_tool checks the heartbeat on every
        # call and gives the fixed reply while it stays down); if it was never registered, the mesh is still
        # starting, so wait for it
        entry = registry_client.known(FX_AGENT_NAME, "a2a-agent")
        if entry:
            log.warning("%s is not alive; using its last registered address %s", FX_AGENT_NAME, entry["url"])
        else:
            entry = registry_client.resolve(FX_AGENT_NAME, "a2a-agent", wait_s=180)
    client = httpx.AsyncClient(timeout=float(os.getenv("A2A_TIMEOUT", "300")),
                               event_hooks={"request": [_add_identity]})
    return RemoteA2aAgent(
        name=FX_AGENT_NAME,
        description="Fernhollow Treasury FX agent: live exchange rates and currency conversions.",
        agent_card=entry["url"].rstrip("/") + AGENT_CARD_WELL_KNOWN_PATH,
        httpx_client=client,
    )


root_agent = LlmAgent(
    name="ask_fern",
    model=mesh_model(),
    description="Fernhollow Bank customer help: branch hours, how-to answers and exchange rates.",
    instruction=INSTRUCTION,
    tools=[branch_info, AgentTool(agent=_fx_remote())],
    before_model_callback=before_model,
    before_tool_callback=before_tool,
    after_tool_callback=after_tool,
    on_tool_error_callback=on_tool_error,
    on_model_error_callback=on_model_error,
)
