# Arabic RAG Benchmark

Where Arabic and bilingual enterprise retrieval breaks, and why.

[![CI](https://github.com/MohamedLamineTbal/arabic-rag-benchmark/actions/workflows/ci.yml/badge.svg)](https://github.com/MohamedLamineTbal/arabic-rag-benchmark/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)

> **Status: first results are in.** The full pipeline works end to end on ten real
> Saudi enterprise documents and 107 questions: download, extraction with quality
> checks, passages, BM25 / dense / hybrid / reranked retrieval, and evaluation with
> confidence intervals.

## Results

**Keyword search (BM25) puts a correct passage in the top 5 for 57% of answerable
questions. Hybrid search with a reranker does it for 87%.**

| Method | recall@5 [95% CI] | Difference from BM25 [95% CI] | Better than BM25? |
|---|---|---|---|
| BM25 | 0.461 [0.370, 0.546] | – | – |
| Dense | 0.536 [0.441, 0.625] | +0.075 [-0.028, 0.175] | not shown |
| Hybrid | 0.577 [0.485, 0.665] | +0.116 [0.029, 0.207] | yes |
| Hybrid + rerank | 0.748 [0.672, 0.815] | +0.287 [0.187, 0.381] | yes |

recall@5 is the share of a question's correct passages found in the top 5, averaged
over the 97 questions that have an answer.

- Reranking is slow: about 650 ms per question, against under 10 ms for the others.
- BM25 found nothing in the top 5 when the question and the answer were in different
  languages (0 of 24 questions).
- Of the eight Arabic normalization rules tested one at a time, only removing tatweel
  is shown to help BM25.

This is a small first set: see [Limitations](#limitations). Full log, including what
did not work: [docs/experiments.md](docs/experiments.md).

## Why this matters

Most retrieval-augmented generation (RAG) systems are built and tested in English.
Arabic enterprise documents add problems English benchmarks never see: PDFs that
extract with letters in the wrong order, spelling variants (أ/إ/ا, ة/ه, ى/ي),
diacritics, Arabic-Indic digits, and questions asked in one language about documents
written in the other. This project measures how much each of these costs, per method
and per question type.

## Research questions

1. How do BM25, dense, hybrid (RRF) and reranked retrieval compare on Arabic and
   bilingual enterprise documents?
2. How much does each Arabic normalization rule help, measured one rule at a time?
3. How much worse is cross-lingual retrieval than same-language retrieval?
4. Which failure causes dominate: extraction, normalization, chunking, numbers and
   dates, or semantics?

## First finding: extraction breaks before retrieval starts

Running ingestion on the ten documents ([report](docs/ingestion_report.md)):

| | Documents | Pages | Passages | Pages flagged `swapped_lam_alef` |
|---|---:|---:|---:|---:|
| Arabic | 7 | 275 | 363 | 142 (6 of 7 documents) |
| English | 3 | 170 | 234 | 0 |

In 6 of the 7 Arabic PDFs the lam-alef ligature comes out in the wrong order:
**الأجر** is extracted as **األجر**, **عملائنا** as **عمالئنا**. A user searching for
the correct word cannot match it exactly. These pages are flagged, not silently
repaired, so the evaluation can show how much this costs each retriever.

## How it works

```mermaid
flowchart LR
    A[documents.csv] -->|arag download| B[PDFs in data/raw]
    B -->|arag ingest| C[pages + quality flags]
    C --> D[clean + chunk + language tag]
    D --> E[passages_TAG.jsonl]
    E --> F[BM25]
    E --> G[Dense e5]
    F --> H[Hybrid RRF]
    G --> H
    H --> R[Cross-encoder rerank]
    Q[questions.jsonl<br/>107 questions] -->|arag evaluate| I[results/run_id]
    F --> I
    G --> I
    H --> I
    R --> I
```

- **Extraction:** PyMuPDF, page by page, cached by file hash. Each page is checked
  for empty, reversed, broken and swapped-ligature text.
- **Passages:** about 300 words, cut at sentence ends, tagged `ar`, `en` or `mixed`,
  carrying the quality flags of their pages.
- **Normalization:** six Arabic character rules, each switchable in the config, applied
  the same way to questions and passages. Two more rules, off by default and measured
  in the ablation: repair of the lam-alef swap from PDF extraction, and stripping the
  article (ال and its light proclitics).
- **Retrievers:** BM25 (`rank_bm25`), dense (`intfloat/multilingual-e5-small`,
  embeddings cached on disk), hybrid with reciprocal rank fusion, and a multilingual
  cross-encoder that reranks the top 50 hybrid results. Models are pinned to exact
  versions.
- **Vector store:** exact cosine search in numpy by default; Qdrant (in memory, on disk
  or a server) as an optional backend with the same rankings
  ([decision 011](docs/decisions/011-qdrant-vector-store.md)).
- **Evaluation:** recall, hit, MRR and nDCG at 1/5/10, overall and per question
  category, with seeded bootstrap 95% intervals. Systems are compared with a paired
  bootstrap and only called better when the whole interval of the difference is
  above zero.

## Reproduce it

Requires [uv](https://docs.astral.sh/uv/); it installs Python 3.12 itself.

```bash
make install-dense                                   # dependencies incl. torch (several GB)
uv run arag download -c configs/default.yaml         # ten PDFs, about 17 MB
uv run arag ingest -c configs/default.yaml           # about 2 s -> 597 passages + report
uv run arag search -c configs/default.yaml --system hybrid "ما مدة فترة التجربة؟"
uv run arag evaluate -c configs/default.yaml --name default   # needs questions.jsonl
uv run arag evaluate -c configs/normalization_ablation.yaml --name ablation
uv run arag evaluate -c configs/embedding_models.yaml --name embeddings  # e5 vs BGE-M3
uv run arag ingest -c configs/chunking_articles.yaml  # after the default ingest
uv run arag evaluate -c configs/chunking_articles.yaml --name articles
```

Each chunking writes its own `data/processed/passages_<tag>.jsonl`. Question labels
refer to the default chunking; the chunking configs map them onto their own passages
by shared text ([decision 009](docs/decisions/009-labels-across-chunkings.md)), so
ingest `configs/default.yaml` first.

The first dense run embeds all passages (about 75 s on a 4-core CPU); later runs reuse
the cached embeddings. Without `make install-dense`, BM25 works on its own.

Dense search runs in numpy unless a config sets `retrieval.vector_store.backend: qdrant`.
Qdrant is an optional extra; search in it is always exact, so rankings do not change:

```bash
make install-qdrant    # the dense extra plus qdrant-client
uv run arag evaluate -c configs/vector_store_qdrant.yaml --name qdrant  # same numbers as default
```

Every evaluation writes `results/<run_id>/` and never overwrites an earlier run:

| File | Content |
|---|---|
| `run.json` | git commit, uncommitted-changes flag, library versions, seed |
| `config.yaml` | the exact config used |
| `metrics.json` | overall and per-category metrics with intervals, comparisons, the cross-lingual gap on twin pairs ([decision 014](docs/decisions/014-cross-lingual-twins.md)), latency |
| `per_query.csv` | every question × system, with hits, ranks and extraction flags |
| `summary.md` | readable tables |
| `failures.md` | every miss in the top 10, with expected vs retrieved passages and cause hints |
| `failures.jsonl` | the same failures as one JSON record each, for the Reports page and other tools |
| `answers.jsonl` | with a `generation` section: every answer, its claims, citations and problems |
| `answer_scores.csv` | every answer × metric: abstention, citation precision and recall, faithfulness, correctness |
| `judgments.jsonl` | with `generation.judge`: every LLM-judge decision, its reason and its id |

## Answers with citations

`configs/generation.yaml` adds a `generation` section: Claude (Anthropic API,
[decision 015](docs/decisions/015-llm-for-answer-generation.md)) writes a short answer
from the top five passages, as claims that each cite passage ids, or abstains when the
passages do not contain the answer ([decision 016](docs/decisions/016-answer-prompt-and-citations.md)).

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
| `POST /search` | passages per system, with text, pages, language, flags and scores |
| `POST /ask` | a cited answer or an abstention from one system's passages, as the model wrote it; needs a `generation` section (409 without it, 503 when the reply is not cached and no key is set) |
| `GET /runs`, `/runs/{id}` | finished runs; a run's files exactly as written |
| `GET /runs/{id}/queries`, `/runs/{id}/failures` | per-query rows, failure report (Markdown and records) |
| `GET /compare` | paired bootstrap difference of two systems from one run or two, overall and per category |
| `POST /evaluations`, `GET /evaluations[/{job_id}]` | run an evaluation in the background, one at a time; missing passages are ingested first |
| `GET /configs/{name}`, `POST /configs` | what the Experiment Lab can change; save a new config from a base (decision 019) |
| `GET/POST /collections`, `GET /collections/{id}` | document collections, their documents and last ingestion report |
| `POST /collections/{id}/documents` | upload a PDF (multipart) with its source, license and date |
| `POST /collections/{id}/ingest` | ingest a collection with a config's extraction and chunking |
| `GET /collections/{id}/documents/{doc_id}/pages`, `/collections/{id}/passages` | pages with quality flags; chunks |
| `GET/POST /collections/{id}/questions`, `/configs/{name}/questions` | read questions; save one a person wrote |

Requests name configs, runs and collections, never file paths. Uploaded PDFs go to
`data/collections/<id>/raw/`, never to `data/raw` (decision 017). Questions are only
saved as a person submits them, through the same validator as the app; the API never
generates questions or labels, and has no route that edits or deletes them.

## Web platform

```bash
make serve                      # the API, as above
make web-install && make web    # http://localhost:3000
```

A Next.js app in [web/](web/README.md) over the HTTP API. The **Retrieval
Playground** asks one question with several methods side by side: passages with
scores, rank changes against a reference method, extraction flags, and whether the
labelled evidence was retrieved. With a config that has a `generation` section it
also writes an answer from one method's passages, citing them, or says the passages
do not answer (needs `ANTHROPIC_API_KEY`). The **Experiment Lab** copies a config, changes
chunking, methods, embedding models and the reranker, saves it as a new config file,
runs it and opens the results. **Datasets** creates collections, uploads PDFs with
their source, license and date, shows extracted pages with quality flags and the
chunks, and is where a person writes questions and ticks the passages that answer
them (it replaces the Gradio question tab; nothing is generated). **Reports**
compares two systems, from one run or two, per category with confidence intervals
(charts and tables), lists every failure by cause, and exports Markdown or CSV. Arabic is shown right to left; light and dark mode
follow the system or a toggle. The browser calls `/api/*` and the Next.js server
forwards to `ARAG_API_URL`.

## Run everything with Docker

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

## Writing the questions

The first 107 questions and their labels were drafted by an AI assistant, then reviewed
and accepted by the owner ([dataset card](docs/dataset_card.md)). To add more,
`arag search` and `arag show` help find the passages that answer a question, and
`arag validate-questions` checks the file. See [data/qrels/README.md](data/qrels/README.md).

## Project structure

```
configs/            experiment configs (default, normalization ablation, generation)
prompts/           versioned prompts for answer generation
data/documents.csv  the ten source documents
data/raw/           downloaded PDFs (not committed) and SOURCES.md
data/qrels/         questions and relevance labels
data/collections/   uploaded document collections (not committed)
src/arag/           ingest/, normalize/, retrievers/, eval/, generate/, app/, api/, cli.py
web/                Next.js web platform over the API (playground, lab, datasets, reports)
docker/, compose.yaml  Docker images and the full stack
tests/              unit tests, fixture PDFs, end-to-end test
docs/               ingestion report, dataset card, experiment log, decisions/
```

## Development

```bash
make check      # ruff, strict mypy, fast tests (a few seconds)
make test-all   # also slow tests that download the embedding model
make hooks      # install pre-commit hooks
make web-check  # web app: ESLint, tsc, Vitest
make up         # the whole platform in Docker
```

Design choices are recorded in [docs/decisions](docs/decisions), and every
experiment, including failed ones, in [docs/experiments.md](docs/experiments.md).

## Limitations

- Small question set: 107 questions, 6 to 28 per category, so intervals are wide.
- The questions were drafted by an AI assistant from the passage text, then reviewed by
  the owner. They may share more words with their answers than real questions do, which
  can favour BM25.
- 12 questions carry a `CHECK` note: their labels need a second look.
- Cross-lingual questions search only passages in the answer's language, which is easier
  than searching everything
  ([decision 020](docs/decisions/020-cross-lingual-search-corpus.md)).
- One annotator; no inter-annotator agreement yet.
- Ten public documents; real internal documents (emails, tickets, spreadsheets) are
  not covered.
- No Arabic stemming: BM25 misses الإجازة vs إجازة (the article prefix). An article
  prefix rule exists but is off by default: alone it changed recall@5 by +0.012
  [-0.034, 0.053], no difference shown.
- Document licenses are not verified yet ([SOURCES.md](data/raw/SOURCES.md)); the PDFs
  are downloaded from their publishers, not redistributed.

## Roadmap

The benchmark is growing into a research platform for Arabic RAG: an Experiment Lab,
dataset management, a retrieval playground, answer generation with citations, and
research reports. See [docs/roadmap.md](docs/roadmap.md) and the
[GitHub issues](https://github.com/MohamedLamineTbal/arabic-rag-benchmark/issues).

Next: settle the 12 `CHECK` notes, grow the question set, measure the LLM judge against
human labels (#14) and add documents (#23).
