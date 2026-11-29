# Slim guard image: Presidio (with the UK recognisers) and the link check, no LLM Guard and no torch.
# About a fifth of the full image: for CI runners and small machines (GUARD_LOAD=presidio).
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv
WORKDIR /app
RUN uv pip install --system --no-cache presidio-analyzer==2.2.358 fastapi==0.165.0 uvicorn==0.55.0 httpx==0.29.0 \
 && python -m spacy download en_core_web_sm \
 && pip freeze > /app/versions.txt
RUN useradd -m -u 10001 guard
USER guard
ENV PYTHONUNBUFFERED=1
COPY guard /app
