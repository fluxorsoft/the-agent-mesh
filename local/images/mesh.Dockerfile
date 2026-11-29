# One image for the registry, fx_rates_mcp, fx_agent, ask_fern and the lab tools (each service runs its own command)
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv
WORKDIR /app
COPY local/images/requirements-mesh.txt /tmp/req.txt
RUN uv pip install --system --no-cache -r /tmp/req.txt && pip freeze > /app/versions.txt
RUN useradd -m -u 10001 mesh && mkdir -p /data && chown mesh /data
ENV PYTHONPATH=/app PYTHONUNBUFFERED=1
USER mesh
# ADK asks "Enable telemetry?" on first use (and adk web shows a "Help Improve ADK" dialog): say no once, here
RUN adk telemetry disable
COPY --chown=mesh mesh_common /app/mesh_common
COPY --chown=mesh registry /app/registry
COPY --chown=mesh fx_rates_mcp /app/fx_rates_mcp
COPY --chown=mesh fx_agent /app/fx_agent
COPY --chown=mesh agents /app/agents
COPY --chown=mesh evals /app/evals
