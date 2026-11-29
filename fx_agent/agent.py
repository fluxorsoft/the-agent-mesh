"""fx_agent: Fernhollow Treasury's FX specialist, served over A2A.

It finds fx_rates_mcp in the mesh registry and calls it through the gateway with its own identity (a JWT whose
subject is fx_agent). Its model calls go to LiteLLM with its own virtual key (fx-agent, team treasury).
On the managed path (MESH_PLATFORM=cloud) it finds the MCP server in Agent Registry instead, calls it on Cloud Run
with an ID token, and calls Gemini on Vertex AI with its own Agent Identity.
"""
import logging
import os

from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

from mesh_common import telemetry
from mesh_common.models import mesh_model, on_cloud

log = logging.getLogger("fx_agent")
telemetry.setup("fx_agent")

INSTRUCTION = """You are the FX agent of Fernhollow Bank's Treasury team.
You answer exchange-rate and currency-conversion questions, nothing else.
Always call the get_exchange_rate tool first, passing the amount. Use only what the tool returns:
state the rate, its date and the "converted" amount exactly as returned. Do no arithmetic yourself.
If the tool returns an error, reply exactly: "FX_UNAVAILABLE: the rate service did not return a rate."
Never estimate, remember or invent a rate. For any other topic, reply: "I only handle exchange rates."
"""


def _mcp_headers(_ctx=None) -> dict[str, str]:
    # read the token on every call (a refreshed token works at once) and carry the trace: the MCP client
    # uses its own HTTP stack, which the httpx instrumentation does not see
    from mesh_common import identity

    return {**identity.auth_header(), **telemetry.trace_headers()}


def _local_tools() -> McpToolset:
    from mesh_common import identity, registry_client

    mcp_entry = registry_client.resolve(os.getenv("MCP_SERVER_NAME", "fx_rates_mcp"), "mcp-server")
    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=mcp_entry["url"], timeout=30,
            headers=identity.auth_header(),  # also used when the agent card lists the tools at start-up
        ),
        header_provider=_mcp_headers,
    )


def _cloud_tools():
    from mesh_common import cloud_registry

    return cloud_registry.mcp_toolset(os.getenv("MCP_SERVER_NAME", "fx_rates_mcp"))


fx_tools = _cloud_tools() if on_cloud() else _local_tools()

root_agent = LlmAgent(
    name="fx_agent",
    model=mesh_model(),
    description="Fernhollow Treasury FX agent: live ECB exchange rates and currency conversions.",
    instruction=INSTRUCTION,
    tools=[fx_tools],
)
