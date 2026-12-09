# The FastAPI backend (`arag serve`), decision 018.
# Build from the repository root: docker build -f docker/api.Dockerfile .
FROM python:3.12-slim

# Extras to install: "api" serves BM25 only; add "dense" for embedding models
# (torch, several GB), e.g. --build-arg EXTRAS="api dense".
ARG EXTRAS="api"

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1

# git: run.json records the commit and uncommitted changes of the mounted checkout.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system --add safe.directory /app

# uv itself is bootstrapped from PyPI; every project dependency comes from uv.lock.
RUN pip install --no-cache-dir uv==0.11.32

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project $(for e in $EXTRAS; do printf -- '--extra %s ' "$e"; done)
COPY src ./src
COPY configs ./configs
RUN uv sync --locked --no-dev $(for e in $EXTRAS; do printf -- '--extra %s ' "$e"; done)

EXPOSE 8000
CMD ["arag", "serve", "--config", "configs/default.yaml", "--host", "0.0.0.0"]
