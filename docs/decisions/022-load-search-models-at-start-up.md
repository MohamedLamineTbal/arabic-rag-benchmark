# 022: load the served config's search models when the API starts

**Context.** The API built retrievers lazily, so the first search after start-up loaded
the passages, the dense model and the reranker. It took about 53 seconds and the page
looked frozen.

**Options.** Load at the first search (as before); load synchronously before the server
accepts requests (the server and the Docker health check get no answer meanwhile);
load in a background thread at start-up and say so on `/health` (chosen).

**Decision.** With `api.warm_up: true` the lifespan starts a daemon thread that builds
every runnable system of the served config. `/health.search` is `loading` while it runs,
`ready` once every system of the current cached service is built, `failed` if the
warm-up failed, else `idle`. `ready` is read from the loaded models, so it turns back to
`idle` when the config or passages change. A search during warm-up waits on the same
lock and never loads the models twice. The Playground polls `/health` and shows a notice
while the models load or after they failed.

**Consequences.** The server answers at once; measured locally, warm-up takes about
12 s and the first hybrid search 0.25–0.4 s. The process holds the models from start-up.
Other configs still load at their first search, with no notice. Retrieval output and
evaluation results are unchanged: the warm-up fills the same caches as a first search.
