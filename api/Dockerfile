# syntax=docker/dockerfile:1

FROM ghcr.io/astral-sh/uv:0.14.0 AS uv

FROM python:3.12-slim-bookworm AS builder

COPY --from=uv /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

# onnxruntime, used by the encounter-image embedder, needs OpenMP at import.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock ./

RUN uv sync --frozen --no-dev --extra images --no-install-project

COPY agent ./agent
COPY api ./api
COPY db ./db
COPY game ./game

RUN uv sync --frozen --no-dev --extra images

# Bake the embedding model into the image: the request path loads it with
# local_files_only=True, so a container without network access still matches.
ENV INK_DEEP_IMAGE_EMBEDDING_CACHE=/app/.cache/fastembed
RUN .venv/bin/python -c "from fastembed import TextEmbedding; TextEmbedding(model_name='sentence-transformers/all-MiniLM-L6-v2', cache_dir='/app/.cache/fastembed')"

FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    INK_DEEP_IMAGE_EMBEDDING_CACHE=/app/.cache/fastembed
# Trust forwarding headers only from this address by default. A platform proxy
# must set FORWARDED_ALLOW_IPS to its own address or subnet, or the client IP
# stays the proxy and every visitor shares one rate-limit budget.
ENV FORWARDED_ALLOW_IPS=127.0.0.1

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 inkdeep \
    && useradd --system --uid 10001 --gid inkdeep --create-home --shell /usr/sbin/nologin inkdeep \
    && mkdir -p /data \
    && chown inkdeep:inkdeep /data

WORKDIR /app

COPY --from=builder --chown=inkdeep:inkdeep /app /app

USER inkdeep

EXPOSE 8000

# Render and similar platforms inject PORT (Render's default is 10000) and route
# only the bound port, so the entrypoint has to honor it. `exec` keeps Uvicorn as
# PID 1 so it receives platform stop signals.
HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=5 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT', '8000'), timeout=2)"

CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port \"${PORT:-8000}\" --proxy-headers"]
