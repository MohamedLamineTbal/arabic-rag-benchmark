# Changelog

All notable changes. Dates are when a step is merged into `main`.

## Unreleased: web platform

- Datasets: a question being written, with its ticked passages, stays when another tab is opened
  and closed again. Switching tabs cleared it before.
- Datasets: a benchmark config now shows its documents, their extracted pages with quality flags and
  their chunks, next to its questions; each page links to the same page of the PDF. Only uploaded
  collections could be browsed before. The page's address keeps the dataset, document and page.
- Reports and Playground: a passage's page number opens that page of the document in a new tab.
- API: `GET /configs/{name}/documents`, and `pages`, `passages` and `pdf` of one document, all
  read-only.
- Reports: the page's address keeps the runs, systems, metric and failure filters a person chose, so
  a reload or a shared link opens the same comparison. When the address names a system or metric the
  run does not have, the page says what it shows instead.
- Web app on a phone: the menu shows all five pages, the Reports charts keep readable text, each
  run on the Runs page is a block instead of a wide row, and score tables keep their first column
  in place while the others scroll. Wider screens look the same as before.
- Runs page: every method's main score is listed with its interval, in the run's own order, with the
  baseline marked. It showed only the metric's name before. `GET /runs` has a new field for this,
  `headline_scores`.
- Web app: a run's summary and a collection's ingestion report are shown with headings, tables and
  lists, with the original text one click away. Run start times read like "2026-12-11 19:41 UTC".
- Web app: each page has its own browser tab title, such as "Reports · Arabic RAG Benchmark"; a run's
  page shows the run id.
- Playground: the "Write an answer" tooltip no longer names Claude, because the config chooses the
  answer model.
- Playground: Enter in the question starts the search; Shift+Enter adds a new line.
- Experiment Lab: choosing another base config asks before discarding unsaved changes. It
  replaced the form at once before.
- Reports: the page opens with two systems of the same run, the baseline and the next one,
  and run B follows run A until a person chooses it. It compared the baselines of the two
  newest runs before, even when they came from different experiments.
- Reports: the failure list starts with its groups closed, one short row per failure, and
  a row opens its passages. While no cause is confirmed it groups by the automatic hint
  and says so. All failures were open at once before, on a very long page.
- Datasets: adding a PDF to a processed collection shows "new documents not processed
  yet" until the next ingest. The badge stayed "processed" before. The API's collection
  details have a new field for this, `outdated`.
- Experiment Lab: editing the form after saving turns off "Run" for the saved config until
  the changes are saved under a new name. It ran the saved file before, without the last
  edits, and nothing on the page said so.
- Datasets: filtering passages also searches the repaired text shown on screen, so typing
  `الإجازة` finds a passage extracted as `اإلجازة`. It searched only the extracted text
  before, in the chunk list and when choosing passages for a collection question.
- Playground: picking another benchmark question clears the results and the answer on
  screen, and a new search clears the answer. Old results were judged against the new
  question's labels before, so every method could wrongly say "Correct passage not found".
- Playground: a cross-lingual benchmark question (`ar_to_en`, `en_to_ar`) now searches
  only the passages in the answer's language, as the benchmark does (decision 020), and
  the page says so. It searched every passage before, so whether the labelled evidence
  was found often disagreed with the benchmark. `/search` and `/ask` take an optional
  `category` and return `searched_lang`.
- Usability: Playground and chunk passages start as a short preview that opens at the
  first word of the question, with those words highlighted (Arabic spelling variants
  included); pages fit a phone screen; required upload fields are marked and every
  disabled button says what it still needs; example values read as examples; labels
  use plain words ("server default", chunk sizes in words, method descriptions).
- The Lab's methods table shows "–" for a method that changes no normalization
  rule, instead of every rule as `null`, and saved configs keep only the rules
  that change.
- Answers and the LLM judge can use open models on Groq (`provider: groq`, key from
  `GROQ_API_KEY`); `configs/generation.yaml` now uses `openai/gpt-oss-120b` on Groq
  (decision 023).
- A failed Lab run says where it stopped and shows the error with paths relative
  to the project; API error replies no longer name the server's folders either.
- The API loads the served config's search models when it starts, in the
  background, so the first search no longer takes about a minute; `/health` says
  whether they are loaded and the Playground shows a notice while they load.
  `api.warm_up: false` turns this off.
- Playground answer box: with a config that has a `generation` section, "Write an
  answer" calls `/ask` and shows the claims with the passages they cite, abstentions,
  and problems in the reply as written. `GET /configs` says which configs can answer.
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
  (decision 010).
- `POST /ask`: a cited answer or an abstention from one system's passages, through the
  same answer code as `arag ask`, returned as the model wrote it with the passages it
  read (#15).

## Unreleased: judge agreement tooling

- `arag judge-sample`: a seeded, blind sheet of judge decisions for a person to label,
  balanced across metric and language. Labels go in `data/qrels/judge_labels.jsonl`
  (written by a person, checked by `validate-questions`, protected by the guard hook).
- Percent agreement and Cohen's kappa with bootstrap intervals, per metric and
  language, in every judged run; `arag judge-agreement` for earlier runs (#14).

## Unreleased: generation metrics

- Answer quality next to retrieval in every run with a `generation` section:
  abstention accuracy, citation precision and recall (no model), and faithfulness and
  correctness by an LLM judge (`generation.judge`, `prompts/judge_v1.yaml`), with
  intervals per category and paired comparisons; `answer_scores.csv` and
  `judgments.jsonl` in the run folder (#13, decision 016).
- Optional `answer` field in questions: a reference answer written by a person,
  checked by `validate-questions`.
- Answer and judge replies are read strictly: `"true"` or `"yes"` is not a boolean.

## Unreleased: answer generation

- Claude through the Anthropic API writes answers (decision 015): optional `llm` extra
  (`make install-llm`), key from `ANTHROPIC_API_KEY`, model and effort in the config, no
  temperature (the API rejects it). Every reply is cached on disk by model and request
  hash (#11).
- `src/arag/generate/`: a `Generator` interface, answers as claims citing passage ids, or
  an abstention; reply problems are listed, never repaired. Versioned prompt in
  `prompts/answer_v1.yaml`; answers in the question's language (decision 016).
- `arag ask`, `answers.jsonl` and an "Answers" table in each run with a `generation`
  section, and a cited answer above the passages in the app's search page.
  `configs/generation.yaml` answers from bm25 and hybrid_rerank passages (#12).

## Unreleased: lam-alef repair and article prefix rules

- Two normalization rules, each its own config switch and off in every shipped config:
  `lam_alef` repairs the lam-alef order swapped by PDF extraction (األجر → الأجر,
  ال → لا) and `prefixes` strips the article and its light proclitics (الإجازة →
  إجازة). Same rule for queries and passages; passages keep their text (decision 013).
- `configs/normalization_ablation.yaml`: `bm25_only_lam_alef` and `bm25_only_prefixes`
  against `bm25_none`. Their results wait for the human-written questions (#5).

## Unreleased: cross-lingual gap

- Optional `pair` field in the questions file: an `ar_to_en` or `en_to_ar` question
  names a `simple_ar` twin asking the same fact; `validate-questions` checks the pairs.
- Every run reports, per system and direction, cross-lingual minus same-language on
  twin pairs with seeded paired bootstrap intervals, in `metrics.json`
  (`cross_lingual_gap`) and `summary.md` (decision 014). The measurement waits for the
  human-written pairs (#10).

## Unreleased: Qdrant vector store

- `retrieval.vector_store`: dense search in numpy (default, unchanged) or in Qdrant
  (in memory, on disk or a server), with exact search and ties in corpus order so
  rankings are identical (decision 011, #21). Every config states its backend.
- qdrant-client is the optional `qdrant` extra (`make install-qdrant`).
- `configs/vector_store_qdrant.yaml`: the default experiment on Qdrant, to check that a
  run on the real corpus gives the same numbers.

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
