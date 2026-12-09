# Changelog

All notable changes. Dates are when a step is merged into `main`.

## Unreleased: web platform

- `web/`: a Next.js + TypeScript app over the HTTP API, with light and dark mode
  and Arabic shown right to left in an Arabic font (#17).
- Retrieval Playground: one question, methods side by side, scores, rank changes
  against a reference method, extraction flags, and whether the labelled evidence
  was retrieved (#17).
- Experiment Lab: copy a config, change chunking, methods, embedding models,
  baseline and reranker, save it as a new config file, run it, watch its stage and
  open the results; run list and run pages (#18).
- Datasets page: create collections, upload PDFs with source, license and date,
  ingest them, inspect pages with quality flags and chunks, and write questions by
  ticking the passages that answer them, for a collection or the benchmark (#19).
  It replaces the Gradio question tab. The playground can pick a labelled question.
- Reports page: overview of runs, systems, query types and answer languages; two
  systems from one run or two compared per category with interval charts and a
  table; every failure grouped by cause; Markdown and CSV exports (#20).
- Runs write `failures.jsonl` next to `failures.md`; `GET /compare` returns the
  paired bootstrap difference of two systems across runs, and claims none when they
  scored different questions; `GET /runs/{id}/failures` includes the records.
- API: `GET /configs/{name}` and `POST /configs` save a config from a base, never
  overwriting and never changing paths, questions or labels; a new chunking needs a
  label overlap chosen by the person (decision 019). Evaluation jobs ingest missing
  passages first and report their stage.
- Docker: images for the API and the web app, and `docker compose up --build`
  (`make up`) runs the API, the web app and Qdrant, with ports on 127.0.0.1 only,
  `data/raw` read-only and the host checkout mounted so runs keep their git commit;
  `arag serve --host`; CI builds the images (#22, decision 018).
- The browser calls `/api/*`, which the Next.js server forwards to `ARAG_API_URL`;
  `make web-install`, `make web` and `make web-check`; a CI job lints, type-checks,
  tests and builds the app.

## Unreleased: dataset management API

- Document collections in `paths.collections_dir` (`data/collections/`): create,
  upload PDFs with required source, license and date (stored outside the read-only
  `data/raw`), ingest with any config's settings, and inspect pages, quality flags and
  chunks through the API (#16, decision 017).
- Read questions and save the ones a person writes, for a collection or a config,
  through the app's validator. `documents.csv` gains optional `license` and `date`.

## Unreleased: HTTP API

- `arag serve` (`make serve`): a FastAPI service over the engine, with interactive
  docs at `/docs`: health, configs, search, runs (read as written), per-query rows,
  failure reports and background evaluations, one at a time (#15).
- FastAPI, uvicorn and httpx2 are an optional `api` extra (`make install-api`); the
  config's new `api` section sets host, port, CORS origins and default results
  (decision 010). `/ask` follows with cited answers (#12).

## Unreleased: failure analysis

- Every run writes `failures.md`: each answerable question a system missed in the top
  10, with expected and retrieved passages and automatic cause hints, plus counts per
  cause, system and category (#9).
- Causes are confirmed by a person in `data/qrels/failure_causes.jsonl`; checked by
  `validate-questions` and protected by the guard hook (decision 012).

## Unreleased: chunking strategies

- `chunking.strategy`: `sentences` (as before) or `articles` (never cross a legal
  article; table-of-contents lines and references such as "Article (10) of this Law"
  are not article starts).
- One passages file per chunking: `data/processed/passages_<tag>.jsonl`.
- `evaluation.labels`: score the human labels on another chunking by text overlap,
  without editing them (decision 009). Metrics accept groups of passages.
- `configs/chunking_small.yaml` (150 words) and `configs/chunking_articles.yaml` (#8).

## Unreleased: embedding models

- Several embedding models in one config (`retrieval.dense_variants`, per-system
  `dense_model`), each pinned, cached and loaded once per run.
- `configs/embedding_models.yaml`: multilingual-e5-small vs BGE-M3, dense and hybrid (#7).

## Unreleased: reranking

- `rerank` retriever: a multilingual cross-encoder rescores the top 50 candidates of
  a first-stage system (hybrid by default); new `hybrid_rerank` system in the default
  config (#6).

## Unreleased: local interface

- `arag app` (`make app`): a Gradio interface. A plain Search page for end users,
  and an Admin tab to compare methods, write questions and browse results. Gradio is an optional `app` extra, so CI does not install it.

## Unreleased: MVP

- `arag download`: fetches the ten source PDFs; never overwrites a file.
- `arag ingest`: PyMuPDF extraction with cached results, page quality flags
  (empty, reversed, broken, swapped lam-alef), header/footer removal, sentence-aware
  300-word passages tagged ar/en/mixed, and an ingestion report.
- Six switchable Arabic normalization rules.
- BM25, dense (multilingual-e5-small) and hybrid RRF retrievers behind one interface.
- Evaluation: question validator, recall/hit/MRR/nDCG, seeded bootstrap intervals,
  paired comparisons, per-category results, run folders that are never overwritten.
- Configs: default and normalization ablation.
- CI, pre-commit hooks, 130 fast tests including an end-to-end test on fixture PDFs.
