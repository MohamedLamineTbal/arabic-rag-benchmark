# 010: an HTTP API over the engine, in an optional extra

**Context.** The web platform (decision 007) needs a backend that searches, lists configs
and runs, and starts evaluations. The engine is a Python package with a CLI and a Gradio app.

**Options.** Call the CLI from the frontend (no types, no errors as data); write new
logic for the web (two engines that drift apart); a thin FastAPI layer over the
existing modules (chosen).

**Decision.** `src/arag/api/`: `service.py` holds the behaviour without FastAPI and
reuses `load_config`, the app's `SearchService`, the runner's files and `evaluate`;
`app.py` only maps HTTP to service calls. FastAPI, uvicorn and httpx2 are an optional
`api` extra (`make install-api`, `make serve`); routes use `add_api_route`, so strict
mypy passes with or without the extra. Settings (host, port, CORS origins, default
number of results) are the config's `api` section.

- Requests name configs, runs and jobs, never file paths. Only configs in the served
  config's folder can be named, only existing run ids are read.
- Runs are returned as written: `metrics.json` and `run.json` verbatim, CSV values as
  strings. No route writes questions or relevance labels.
- Evaluations run in a background thread, one at a time (a second one gets 409); each
  writes a new run folder, as from the CLI. Jobs live in memory and are lost on restart;
  their runs are not.
- CORS allows only the configured origins (the local Next.js dev server).

**Consequences.** CI without extras type-checks the service and tests it; a separate CI
job installs the extra and tests the routes. The API is for local use: no
authentication, bound to 127.0.0.1 by default. `/ask` (cited answers) comes with the
generation step (#12).
