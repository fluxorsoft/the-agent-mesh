# Guard image: Presidio + LLM Guard + a Model Armor client.
# llm-guard 0.3.16 needs Python < 3.13, so this image is Python 3.12 (the mesh image is 3.13).
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv
WORKDIR /app
RUN uv pip install --system --no-cache --index-url https://download.pytorch.org/whl/cpu torch==2.7.1 \
 && uv pip install --system --no-cache llm-guard==0.3.16 transformers==4.51.3 presidio-analyzer==2.2.358 fastapi==0.165.0 uvicorn==0.55.0 httpx==0.29.0 \
 && python -m spacy download en_core_web_sm \
 && pip freeze > /app/versions.txt
RUN useradd -m -u 10001 guard
USER guard
ENV HF_HOME=/home/guard/.cache/huggingface PYTHONUNBUFFERED=1
# download the prompt-injection model at build time, so the service starts offline
RUN python -c "from llm_guard.input_scanners import PromptInjection; PromptInjection()"
COPY guard /app
