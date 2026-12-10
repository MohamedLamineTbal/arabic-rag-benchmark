# 018: Docker layout for the platform

**Context.** The platform has three parts: the FastAPI backend over the engine
(decision 010), the Next.js web app (#17–#20) and Qdrant (decision 011). A fresh clone
should run all of it with one command, and running it in containers must not weaken
the evaluation rules: provenance in every run, read-only source PDFs, nothing exposed
without authentication.

**Options.** One image with everything (Python and Node in one container, two
processes); an image per service with the code baked in and data in named volumes
(runs lose the host's git commit, results are hidden in a volume); an image per
service that provides the environment while the checkout is mounted (chosen).

**Decision.** `compose.yaml` runs three services; `docker compose up --build`
(`make up`) starts them and the platform is at http://localhost:3000.

- **api** (`docker/api.Dockerfile`): Python 3.12 slim, dependencies from `uv.lock`
  with uv (bootstrapped from PyPI), the `api` extra by default. `ARAG_EXTRAS="api
  dense"` adds the embedding models (torch, several GB); without it, dense systems
  show as unavailable rather than failing. The repository is bind-mounted at `/app`,
  so configs, `data/`, `results/` and the commit recorded in `run.json` are the
  host's; git is in the image for that. `data/raw` is mounted again read-only. The
  API binds 0.0.0.0 inside the container (`arag serve --host`); the config keeps
  127.0.0.1 for local runs. `ARAG_CONFIG` picks the served config.
- **web** (`web/Dockerfile`): Next.js standalone server, built in a multi-stage
  image, running as a non-root user. It reaches the API by service name through
  `ARAG_API_URL=http://api:8000`, read at request time, and starts once the API's
  health check passes.
- **qdrant**: the official image, pinned (v1.20.0, matching qdrant-client >=1.20 of
  #21), storage in a named volume. The API gets `ARAG_QDRANT_URL=http://qdrant:6333`.
  numpy stays the backend of reported numbers (decision 011); a config uses the
  server only when its `retrieval.vector_store.qdrant.url` points there, which needs
  the Qdrant step (#21) merged.
- Every port is bound to 127.0.0.1: the API has no authentication (decision 010).
- CI checks `docker compose config` and builds both images on every pull request;
  nothing is pushed to a registry.

**Consequences.** Containers run as root on the bind mount, so files they write
(collections, run folders, configs saved from the lab) belong to root on Linux hosts.
The image needs a rebuild when dependencies change, not when code changes. Downloading
and ingesting the benchmark PDFs is done inside the API container
(`docker compose exec api arag download -c configs/default.yaml`, then `ingest`), so
the pinned SHA-256 check runs as from the CLI.
