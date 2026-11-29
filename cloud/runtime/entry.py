"""The two agents as Agent Runtime apps (A2A over HTTP+JSON), built from our own source, not pickled.

cloud/deploy.py uploads mesh_common/, fx_agent/, agents/ and this folder, and points Agent Runtime at
`cloud.runtime.entry:fx_agent_app` or `cloud.runtime.entry:ask_fern_app`.

The agent module is imported on the FIRST request, not when the container starts: the agent looks things up in
Agent Registry with its own identity, and the grants for a brand-new identity take a minute or two to spread.
A failed first request can be retried; a failed start-up cannot.
"""
import os

from a2a.types import AgentSkill
from agentplatform.frameworks.a2a import A2aAgent, create_agent_card

os.environ.setdefault("MESH_PLATFORM", "cloud")


def _runner(which: str):
    def build():
        from google.adk.runners import Runner
        from google.adk.sessions import InMemorySessionService

        if which == "fx_agent":
            from fx_agent.agent import root_agent
        else:
            from agents.ask_fern.agent import root_agent
        return Runner(app_name=root_agent.name, agent=root_agent, session_service=InMemorySessionService())

    return build


def _executor(which: str):
    from google.adk.a2a.executor.a2a_agent_executor import A2aAgentExecutor

    return A2aAgentExecutor(runner=_runner(which))  # a callable: the runner is built on the first request


FX_CARD = create_agent_card(
    agent_name="fx_agent",
    description="Fernhollow Treasury FX agent: live ECB exchange rates and currency conversions.",
    skills=[AgentSkill(id="convert", name="Convert currency", tags=["fx", "treasury"],
                       description="Rate, date and converted amount from the ECB reference rates (MCP tool).",
                       examples=["Convert 100 GBP to EUR"])],
    default_output_modes=["text/plain"],
)
ASK_FERN_CARD = create_agent_card(
    agent_name="ask_fern",
    description="Fernhollow Bank customer help: branch hours, how-to answers and exchange rates.",
    skills=[AgentSkill(id="help", name="Customer help", tags=["customer-help"],
                       description="Branch hours, how-to answers, and exchange rates via the FX agent.",
                       examples=["What time does the Leeds branch open?", "How much is 100 GBP in EUR?"])],
    default_output_modes=["text/plain"],
)

fx_agent_app = A2aAgent(agent_card=FX_CARD, agent_executor_builder=_executor,
                        agent_executor_kwargs={"which": "fx_agent"})
ask_fern_app = A2aAgent(agent_card=ASK_FERN_CARD, agent_executor_builder=_executor,
                        agent_executor_kwargs={"which": "ask_fern"})
APPS = {"fx_agent": fx_agent_app, "ask_fern": ask_fern_app}
