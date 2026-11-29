"""The model an agent uses: always an alias on the LiteLLM gateway, with the agent's own virtual key.

The agents never name a real model. LiteLLM maps the alias (MODEL_ALIAS) to Gemini or Ollama and owns the
fallback chain. Retries are off in the agent (num_retries=0, max_retries=0): when the gateway says 429, the
agent sees the error at once instead of stalling while the client quietly retries.
"""
import os

from google.adk.models.lite_llm import LiteLlm


def mesh_model(alias: str | None = None, key: str | None = None, fail_fast: bool = True) -> LiteLlm:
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
