# fx_rates_mcp on Cloud Run: the same server as the open-source path, without the mesh registry (Agent Registry
# takes its place) and without the OTLP exporter (Cloud Run traces requests itself).
FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt /tmp/req.txt
RUN pip install --no-cache-dir -r /tmp/req.txt && useradd -m -u 10001 mesh
COPY mesh_common /app/mesh_common
COPY fx_rates_mcp /app/fx_rates_mcp
# MCP_STATELESS: Cloud Run starts new instances and revisions at will; sessions held in memory would not survive
ENV PYTHONPATH=/app PYTHONUNBUFFERED=1 MCP_STATELESS=true
USER mesh
# Cloud Run sets PORT (8080); PUBLIC_URL is left unset, so the server does not look for the mesh registry
CMD ["python", "-m", "fx_rates_mcp.server"]
