"""Agent Registry lookups for the managed path (MESH_PLATFORM=cloud, on Agent Runtime).

The same job as registry_client.py on the open-source path: agents and MCP servers find each other by name, never
by a typed address. Here the catalogue is Google Cloud's Agent Registry, and every call carries the agent's own
identity (Agent Identity, with mTLS certificates the platform puts in the container).

Two fixes are needed with the pinned versions (both seen live):
- the registry's copy of an Agent Runtime card says http://localhost:9999/ (a placeholder written at deploy time);
  the real address is the engine's /a2a endpoint, so we rebuild it from the engine's resource name;
- Agent Identity access tokens are bound to the mTLS certificate, so calls to *.googleapis.com go to the
  *.mtls.googleapis.com host with the certificate, and calls to Cloud Run (*.run.app) carry an OIDC ID token
  for the service URL instead.
"""
import functools
import json
import logging
import os
import re
import time

import httpx

log = logging.getLogger("mesh.cloud_registry")
PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT", "")
REGION = os.getenv("MESH_REGION", "europe-west1")


@functools.lru_cache(maxsize=1)
def registry():
    from google.adk.integrations.agent_registry import AgentRegistry

    return AgentRegistry(project_id=PROJECT, location=REGION, header_provider=_id_token_headers)


# ---------- tokens ----------
_id_tokens: dict[str, tuple[str, float]] = {}


def id_token(audience: str) -> str:
    """An OIDC ID token for a Cloud Run URL (cached for 45 minutes; they last an hour)."""
    tok, exp = _id_tokens.get(audience, ("", 0.0))
    if tok and exp > time.time():
        return tok
    import google.auth.transport.requests
    from google.oauth2 import id_token as _idt

    tok = _idt.fetch_id_token(google.auth.transport.requests.Request(), audience, bind_id_token=False)
    _id_tokens[audience] = (tok, time.time() + 45 * 60)
    return tok


def _id_token_headers(_ctx=None) -> dict[str, str]:
    url = os.getenv("MCP_AUDIENCE", "")
    return {"Authorization": f"Bearer {id_token(url)}"} if url else {}


@functools.lru_cache(maxsize=1)
def _credentials():
    import google.auth

    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    return creds


def access_token() -> str:
    import google.auth.transport.requests

    creds = _credentials()
    if not creds.valid:
        creds.refresh(google.auth.transport.requests.Request())
    return creds.token


# ---------- lookups ----------
def _newest(items: list[dict], display_name: str) -> dict | None:
    """Entries whose display name matches, newest first (an old entry with the same name may exist)."""
    rows = [i for i in items if i.get("displayName") == display_name]
    rows.sort(key=lambda i: i.get("createTime", ""), reverse=True)
    return rows[0] if rows else None


def find_agent(display_name: str) -> dict | None:
    return _newest(registry().list_agents(page_size=100).get("agents", []), display_name)


def find_mcp_server(display_name: str) -> dict | None:
    return _newest(registry().list_mcp_servers(page_size=100).get("mcpServers", []), display_name)


def alive(display_name: str) -> bool:
    """Is the agent still in the registry? (Agent Runtime removes the entry when the engine is deleted.)"""
    try:
        return find_agent(display_name) is not None
    except Exception as exc:  # the lookup itself failing is not proof the agent is gone
        log.warning("registry lookup for %s failed: %s", display_name, exc)
        return True


_ENGINE = re.compile(r"projects/[^/]+/locations/[^/]+/reasoningEngines/\d+")


def real_a2a_url(entry: dict) -> str:
    """The engine's /a2a endpoint, rebuilt from its resource name (the stored card holds a placeholder)."""
    m = _ENGINE.search(json.dumps(entry))
    if not m:
        raise LookupError(f"no reasoningEngines resource in the registry entry {entry.get('name')}")
    return f"https://{REGION}-aiplatform.googleapis.com/v1beta1/{m.group(0)}/a2a"


def fixed_card(entry: dict) -> dict:
    """The registry's agent card with the placeholder address replaced by the real one."""
    card = entry.get("card", {}).get("content")
    card = json.loads(card) if isinstance(card, str) else dict(card or {})
    url = real_a2a_url(entry)
    for i in card.get("supportedInterfaces", []):
        if "localhost" in i.get("url", "") or not i.get("url"):
            log.info("card address %s replaced by %s", i.get("url"), url)
            i["url"] = url
    if "localhost" in card.get("url", ""):
        card["url"] = url
    return card


# ---------- clients ----------
def googleapis_client(timeout: float = 300.0) -> httpx.AsyncClient:
    """httpx client for *.googleapis.com with this agent's identity: mTLS certificate (when the platform gives one)
    and a bearer token read fresh on every request."""
    from google.adk.utils import _mtls_utils

    kwargs = _mtls_utils.client_cert_httpx_kwargs(url="https://aiplatform.googleapis.com")
    hooks = list(kwargs.pop("event_hooks", {}).get("request", []))

    async def _bearer(request: httpx.Request) -> None:
        request.headers["Authorization"] = f"Bearer {access_token()}"

    log.info("A2A client: mTLS %s", "on" if hooks else "off (no client certificate)")
    return httpx.AsyncClient(timeout=timeout, event_hooks={"request": hooks + [_bearer]}, **kwargs)


def remote_a2a_agent(display_name: str, description: str):
    """A RemoteA2aAgent for a registered Agent Runtime agent, with the card fix and this agent's identity."""
    from google.adk.a2a import _compat
    from google.adk.agents.remote_a2a_agent import RemoteA2aAgent

    entry = find_agent(display_name)
    if not entry:
        raise LookupError(f"agent {display_name!r} is not in Agent Registry ({REGION})")
    card = _compat.parse_agent_card(fixed_card(entry))
    return RemoteA2aAgent(name=display_name, agent_card=card, description=description,
                          httpx_client=googleapis_client())


def mcp_toolset(display_name: str):
    """An McpToolset for a registered MCP server on Cloud Run, called with an ID token for its URL."""
    entry = find_mcp_server(display_name)
    if not entry:
        raise LookupError(f"MCP server {display_name!r} is not in Agent Registry ({REGION})")
    urls = [i.get("url", "") for i in entry.get("interfaces", [])]
    urls += [i.get("url", "") for p in entry.get("protocols", []) for i in p.get("interfaces", [])]
    url = next((u for u in urls if u), "")
    if not url:
        raise LookupError(f"MCP server {display_name!r} has no interface (add the explicit /mcp entry)")
    os.environ["MCP_AUDIENCE"] = url.split("/mcp")[0]  # the ID token's audience is the service URL
    return registry().get_mcp_toolset(entry["name"])
