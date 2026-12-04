# Build stage: install locked dependencies into a virtualenv.
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.9.30 /uv /bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
# Download the search models now, so that starting the API needs no internet access.
ARG RERANK_MODEL=Xenova/ms-marco-MiniLM-L-6-v2
ENV FASTEMBED_CACHE_PATH=/srv/models
RUN .venv/bin/python -c "import os; from fastembed import SparseTextEmbedding; from fastembed.rerank.cross_encoder import TextCrossEncoder; SparseTextEmbedding('Qdrant/bm25'); TextCrossEncoder(os.environ['RERANK_MODEL'])" \n  && chmod -R a+rX models

# Runtime stage: no uv, no build tools, non-root user.
FROM python:3.12-slim
RUN useradd --create-home --uid 10001 preppilot
WORKDIR /srv
COPY --from=build /srv/.venv ./.venv
COPY --from=build /srv/models ./models
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts
COPY knowledge ./knowledge
ENV PATH=/srv/.venv/bin:$PATH PYTHONUNBUFFERED=1     FASTEMBED_CACHE_PATH=/srv/models HF_HUB_OFFLINE=1
USER preppilot
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --retries=5 \
  CMD ["python", "-c", "import os, urllib.request as r; r.urlopen('http://127.0.0.1:' + os.getenv('PORT', '8000') + '/health', timeout=2)"]
# Migrations run first, so the code never meets an old schema. Hosts such as Render set PORT.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --no-access-log"]
