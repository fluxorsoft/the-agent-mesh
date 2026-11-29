"""The model an agent uses.

Open-source path (MESH_PLATFORM unset or "local"): always an alias on the LiteLLM gateway, with the agent's own
virtual key. The agents never name a real model. LiteLLM maps the alias (MODEL_ALIAS) to Gemini or Ollama and owns
the fallback chain. Retries are off in the agent (num_retries=0, max_retries=0): when the gateway says 429, the
agent sees the error at once instead of stalling while the client quietly retries.

Managed path (MESH_PLATFORM=cloud, on Agent Runtime): Gemini on Vertex AI, named by MODEL (for example
gemini-3.8-flash) on the MODEL_LOCATION endpoint (global by default), called with the agent's own identity.
LiteLLM is not imported there, so the agents' runtime image does not need it.
"""
import os


def on_cloud() -> bool:
    return os.getenv("MESH_PLATFORM", "local").lower() == "cloud"


def mesh_model(alias: str | None = None, key: str | None = None, fail_fast: bool = True):
    if on_cloud():
        return cloud_model()
    from google.adk.models.lite_llm import LiteLlm  # only the open-source path needs LiteLLM

    kwargs = {}
    if fail_fast:
        kwargs = {"num_retries": 0, "max_retries": 0}
    return LiteLlm(
        model=f"openai/{alias or os.getenv('MODEL_ALIAS', 'mesh-free')}",
        api_base=os.getenv("LITELLM_BASE", "http://litellm:4000"),
        api_key=key or os.environ["LITELLM_KEY"],  # this agent's own virtual key
        timeout=float(os.getenv("MODEL_TIMEOUT", "180")),
        **kwargs,
    )


def cloud_model(model: str | None = None):
    """Gemini on Vertex AI. The model's endpoint (MODEL_LOCATION) can differ from the agent's region."""
    from google.adk.models.google_llm import Gemini

    return Gemini(
        model=model or os.getenv("MODEL", "gemini-3.8-flash"),
        client_kwargs={"vertexai": True, "project": os.environ["GOOGLE_CLOUD_PROJECT"],
                       "location": os.getenv("MODEL_LOCATION", "global")},
    )
