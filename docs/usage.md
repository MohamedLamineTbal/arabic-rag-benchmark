# Usage reference

Details behind the short instructions in the [README](../README.md).

## Experiments

```bash
uv run arag evaluate -c configs/normalization_ablation.yaml --name ablation
uv run arag evaluate -c configs/embedding_models.yaml --name embeddings  # e5 vs BGE-M3
uv run arag ingest -c configs/chunking_articles.yaml  # after the default ingest
uv run arag evaluate -c configs/chunking_articles.yaml --name articles
```

Each chunking writes its own `data/processed/passages_<tag>.jsonl`. Question labels
refer to the default chunking; the chunking configs map them onto their own passages
by shared text ([decision 009](decisions/009-labels-across-chunkings.md)), so
ingest `configs/default.yaml` first.

### Qdrant

Dense search runs in numpy unless a config sets `retrieval.vector_store.backend: qdrant`.
Qdrant is an optional extra; search in it is always exact, so rankings do not change:

```bash
make install-qdrant    # the dense extra plus qdrant-client
uv run arag evaluate -c configs/vector_store_qdrant.yaml --name qdrant  # same numbers as default
```

## Files of a run

Every evaluation writes `results/<run_id>/` and never overwrites an earlier run:

| File | Content |
|---|---|
| `run.json` | git commit, uncommitted-changes flag, library versions, seed |
| `config.yaml` | the exact config used |
| `metrics.json` | overall and per-category metrics with intervals, comparisons, the cross-lingual gap on twin pairs ([decision 014](decisions/014-cross-lingual-twins.md)), latency |
| `per_query.csv` | every question × system, with hits, ranks and extraction flags |
| `summary.md` | readable tables |
| `failures.md` | every miss in the top 10, with expected vs retrieved passages and cause hints |
| `failures.jsonl` | the same failures as one JSON record each, for the Reports page and other tools |
| `answers.jsonl` | with a `generation` section: every answer, its claims, citations and problems |
| `answer_scores.csv` | every answer × metric: abstention, citation precision and recall, faithfulness, correctness |
| `judgments.jsonl` | with `generation.judge`: every LLM-judge decision, its reason and its id |

## Answers with citations

`configs/generation.yaml` adds a `generation` section: a language model writes a short
answer from the top five passages, as claims that each cite passage ids, or abstains when
the passages do not contain the answer ([decision 016](decisions/016-answer-prompt-and-citations.md)).
The config uses `openai/gpt-oss-120b` on Groq
([decision 023](decisions/023-groq-provider.md)); Claude through the Anthropic API
also works ([decision 015](decisions/015-llm-for-answer-generation.md)).

```bash
make install-llm                       # adds the anthropic and openai SDKs
export GROQ_API_KEY=...                # Groq (the default); ANTHROPIC_API_KEY for Claude
                                       # read from the environment, never stored
uv run arag ask -c configs/generation.yaml "ما مدة فترة التجربة؟"
uv run arag evaluate -c configs/generation.yaml --name answers   # + answers.jsonl
```

Every reply is cached on disk by model and prompt hash, so repeating a run costs
nothing and gives the same answers. The prompt is a versioned file in `prompts/`.

The run then reports answer quality next to retrieval, overall and per category with
bootstrap intervals: abstention accuracy (abstains on `no_answer`, answers the rest),
citation precision and recall against the labelled passages, and, with an LLM judge,
faithfulness (each claim supported by the passages it cites) and correctness against
an optional reference answer written by a person.

Judged metrics are only trusted as far as the judge agrees with people. Every judged
run reports percent agreement and Cohen's kappa (per metric and language, with
intervals) against human labels of a sample of its decisions:

```bash
uv run arag judge-sample -c configs/generation.yaml --run RUN_ID     # blind sheet to label
uv run arag judge-agreement -c configs/generation.yaml --run RUN_ID  # after labelling
```

## Web platform

```bash
make serve                      # the API, see below
make web-install && make web    # http://localhost:3000
```

A Next.js app in [web/](../web/README.md) over the HTTP API. The **Retrieval
Playground** asks one question with several methods side by side: passages with
scores, rank changes against a reference method, extraction flags, and whether the
labelled evidence was retrieved. A cross-lingual question picked from the benchmark
searches only the passages in the answer's language, as the benchmark does; editing the
question searches all of them again. With a config that has a `generation` section it
also writes an answer from one method's passages, citing them, or says the passages
do not answer (needs the API key of the config's model provider). The **Experiment
Lab** copies a config, changes chunking, methods, embedding models and the reranker,
saves it as a new config file, runs it and opens the results. **Datasets** creates collections, uploads PDFs with
their source, license and date, shows extracted pages with quality flags and the
chunks, and is where a person writes questions and ticks the passages that answer
them (it replaces the Gradio question tab; nothing is generated). It shows the
benchmark's own documents the same way, read-only, with a link from each page to the
same page of the PDF; page numbers in the Playground and in Reports open it at that
page. **Reports**
compares two systems, from one run or two, per category with confidence intervals
(charts and tables), lists every failure by cause, and exports Markdown or CSV.
Arabic is shown right to left; light and dark mode follow the system or a toggle. The browser calls `/api/*` and the Next.js server
forwards to `ARAG_API_URL`.

## HTTP API

```bash
make install-api   # adds FastAPI and uvicorn (the `api` extra)
make serve         # http://127.0.0.1:8000, interactive docs at /docs
```

A backend for the web platform, over the same engine as the CLI (decision 010).
Host, port, CORS origins, the default number of results and `warm_up` are the
config's `api` section. With `warm_up: true` the server loads the served config's
search models in the background when it starts, so the first search does not wait
for them.

| Route | What it does |
|---|---|
| `GET /health` | status, version, served config, and whether its search models are loaded (`search`: `loading`, `ready`, `failed` or `idle`) |
| `GET /configs` | the configs next to the served one, their systems, ingested or not |
| `POST /search` | passages per system, with text, pages, language, flags and scores; an optional `category` of `ar_to_en` or `en_to_ar` searches only the answer's language (`searched_lang` in the reply) |
| `POST /ask` | a cited answer or an abstention from one system's passages, as the model wrote it; takes the same `category`; needs a `generation` section (409 without it, 503 when the reply is not cached and no key is set) |
| `GET /runs`, `/runs/{id}` | finished runs with each system's headline score and interval (`headline_scores`); a run's files exactly as written |
| `GET /runs/{id}/queries`, `/runs/{id}/failures` | per-query rows, failure report (Markdown and records) |
| `GET /compare` | paired bootstrap difference of two systems from one run or two, overall and per category |
| `POST /evaluations`, `GET /evaluations[/{job_id}]` | run an evaluation in the background, one at a time; missing passages are ingested first |
| `GET /configs/{name}`, `POST /configs` | what the Experiment Lab can change; save a new config from a base (decision 019) |
| `GET /configs/{name}/documents`, `/configs/{name}/documents/{doc_id}/pages`, `/passages`, `/pdf` | the documents a config evaluates on; one document's pages with quality flags, its chunks, its pinned PDF |
| `GET/POST /collections`, `GET /collections/{id}` | document collections, their documents and last ingestion report |
| `POST /collections/{id}/documents` | upload a PDF (multipart) with its source, license and date |
| `POST /collections/{id}/ingest` | ingest a collection with a config's extraction and chunking |
| `GET /collections/{id}/documents/{doc_id}/pages`, `/collections/{id}/passages` | pages with quality flags; chunks |
| `GET/POST /collections/{id}/questions`, `/configs/{name}/questions` | read questions; save one a person wrote |

Requests name configs, runs and collections, never file paths. Uploaded PDFs go to
`data/collections/<id>/raw/`, never to `data/raw` (decision 017). Questions are only
saved as a person submits them, through the same validator as the app; the API never
generates questions or labels, and has no route that edits or deletes them.

## Local interface

```bash
make install-app   # adds Gradio (and the dense extra)
make app           # opens http://127.0.0.1:7860
```

The **Search** page is for end users: one question box, and results showing only
the document, the page and the text. It searches with the method set in the
config's `app` section (hybrid by default). Started with a config that has a
`generation` section, it also shows a cited answer above the passages.

The **Admin** tab holds the benchmark tools: compare BM25, dense and hybrid side
by side (with scores, languages and extraction warnings), write questions and tick
the passages that answer them (the app only saves what you entered, and refuses
anything the validator rejects), and browse past evaluation runs.

## Docker

```bash
docker compose up --build       # or: make up
# http://localhost:3000 (web), http://localhost:8000/docs (API), http://localhost:6333 (Qdrant)
docker compose exec api arag download -c configs/default.yaml
docker compose exec api arag ingest -c configs/default.yaml
```

Three services (decision 018): the API, the web app and Qdrant. The checkout is
mounted into the API container, so configs, data, results and the git commit in
`run.json` are the host's, and `data/raw` stays read-only. Ports are bound to
127.0.0.1 only. `ARAG_EXTRAS="api dense" docker compose up --build` adds the
embedding models (several GB); `ARAG_CONFIG=<name>` serves another config.
