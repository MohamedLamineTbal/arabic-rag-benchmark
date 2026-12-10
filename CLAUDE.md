# Arabic RAG Benchmark

An evaluation benchmark that measures how well retrieval methods find answers in
Arabic, English and mixed Arabic–English enterprise documents, and explains where
and why they fail.

The deliverable is **trustworthy, reproducible numbers plus a clear failure
analysis**. Correctness of the evaluation matters more than speed or features.

It is growing into a research platform (Experiment Lab, Datasets, Retrieval
Playground, Reports) with a RAG engine that generates cited answers: see
`docs/roadmap.md` and decision 007. Work follows the GitHub issues and milestones.

## Authorship (strict)

- The repository owner is the **only** author. Never add Claude, Anthropic or any AI
  as author, co-author or contributor anywhere: no `Co-Authored-By` lines, no
  "Generated with" lines, no session links, in commits, PRs, issues, comments,
  release notes or docs.
- Commit with the owner's git identity (their GitHub no-reply address).

## Research questions

1. How do BM25, dense, hybrid (RRF) and reranked retrieval compare on Arabic and
   bilingual enterprise documents?
2. How much does each Arabic normalization rule help, measured one rule at a time?
3. How much worse is cross-lingual retrieval (Arabic question → English answer,
   and the reverse) than same-language retrieval?
4. Which failure causes dominate: extraction, normalization, chunking, numbers
   and dates, or semantics?

## Tech stack

- Python 3.12, managed with **uv** (`uv add`, `uv run`). Never use pip directly.
- PDF extraction: PyMuPDF (pdfplumber or OCR only if needed later)
- Retrieval: rank_bm25; sentence-transformers in the optional `dense` extra
  (`make install-dense`); exact cosine search in numpy (see docs/decisions/003), or
  exact search in Qdrant from the optional `qdrant` extra (docs/decisions/011)
- Data validation: pydantic v2. CLI: typer. Config: YAML loaded into pydantic models.
- HTTP API: FastAPI in the optional `api` extra (`src/arag/api/`, decision 010).
- Tests: pytest. Lint and format: ruff. Types: mypy (strict, on `src/`).
- `make check` = ruff + mypy + fast tests; CI and pre-commit run the same commands.
- Local interface: Gradio in the optional `app` extra (`make install-app`, `make app`).
- Planned (see docs/roadmap.md): cross-encoder reranker, an LLM for generation,
  FastAPI backend, Next.js frontend in `web/`, Qdrant, Docker. Add each only in the
  issue that introduces it.

## Commands

```
make install            # core dependencies
make install-dense      # + torch and sentence-transformers (several GB)
make install-api        # + FastAPI and uvicorn; `make serve` starts the API
make install-qdrant     # dense extra + qdrant-client (optional vector store backend)
uv run arag download -c configs/default.yaml
uv run arag ingest -c configs/default.yaml
uv run arag search -c configs/default.yaml --system bm25 "question"
uv run arag show -c configs/default.yaml PASSAGE_ID
uv run arag validate-questions -c configs/default.yaml
uv run arag evaluate -c configs/default.yaml --name default
uv run arag ask -c configs/generation.yaml "question"   # needs make install-llm + key
make check
make web-check          # web app: ESLint, tsc, Vitest (npm, in web/)
docker compose up --build   # API + web + Qdrant (make up); decision 018
```

## Repository layout

```
data/raw/          # original PDFs. READ-ONLY: never modify, rename or delete
data/documents.csv # the document list the download command reads
data/processed/    # generated passages and caches (reproducible, not committed)
data/qrels/        # questions.jsonl: hand-written questions + relevant passage ids
src/arag/
  ingest/          # download, PDF -> pages -> quality flags -> clean -> passages
  normalize/       # Arabic normalization rules and the tokenizer
  retrievers/      # bm25, dense, hybrid (one shared interface)
  generate/        # LLM interface with disk cache, cited answers and abstention
  eval/            # questions validator, metrics, bootstrap, runner, summary
  cli.py           # single entry point: `uv run arag ...`
web/               # Next.js + TypeScript app over the HTTP API (npm, not uv)
configs/           # one YAML file per experiment
prompts/           # versioned LLM prompts; change wording only in a new version
results/<run_id>/  # run.json, config.yaml, metrics.json, per_query.csv, summary.md
docs/              # ingestion_report.md, dataset_card.md, experiments.md, decisions/
tests/             # mirrors src/; fixture PDFs in tests/fixtures/pdfs/
```

## Rules for code

- Type hints on every function. Small, pure functions where possible.
- Every module in `src/` has tests. Write or update tests in the same change.
- No hardcoded paths, model names or hyperparameters: everything comes from `configs/`.
- Seed all randomness (Python, numpy, torch) from the config's `seed`.
- No notebooks in `src/`.
- Cache expensive work (embeddings, extraction) on disk, keyed by a hash of the
  inputs and the model name. Never recompute silently if the cache is valid.
- Log with `logging`, not `print`, except in CLI output.
- Before finishing any task: `uv run ruff format . && make check`.

## Rules for evaluation (most important)

- `data/qrels/questions.jsonl` is written **by a human**. Never generate, edit or
  "fix" questions or relevance labels automatically. Tools may help the human
  write them (`arag search`, `arag show`) and validate them.
- Every run writes to `results/<run_id>/` with the exact config and git commit.
  Results are never overwritten.
- Report metrics overall **and per question category**.
- Compare systems with paired bootstrap confidence intervals (seeded, 1,000 samples).
  Never claim one system beats another unless the 95% CI of the difference excludes 0.
- When an LLM judge is used, measure and report its agreement with human labels.
- Never round, hide or drop failing queries. Surprising or bad results are findings.

## Arabic text handling

- Normalization rules are separate functions, each switchable in the config:
  alef variants, ta marbuta, alef maqsura, diacritics, tatweel, Arabic-Indic digits.
- Apply the **same** normalization to queries and passages; passages keep the text
  users saw, retrievers normalize a copy.
- Extraction problems are **flagged, not silently repaired**: `empty`, `reversed`,
  `broken`, `swapped_lam_alef`. Passages carry the flags of their pages.
- Every passage stores `lang`: `ar`, `en` or `mixed`.

## Question categories (fixed list)

`simple_ar`, `ar_to_en`, `en_to_ar`, `mixed_lang`, `spelling_variant`,
`paraphrase`, `numbers_dates`, `multi_passage`, `no_answer`

## Git workflow

- Never commit directly to `main`. Branch per step: `feat/<step>`, `fix/<topic>`.
- Small commits, one concern each, Conventional Commits:
  `feat(scope): ...`, `fix(scope): ...`, `test(scope): ...`, `docs: ...`,
  `refactor(scope): ...`, `chore: ...`, `ci: ...`. The body explains why.
- Commit only after `make check` passes.
- Never commit secrets, `.env`, caches, `data/processed/`, `results/` or large files.
- When a step is done, draft a PR description: what changed, why, how it was
  tested, results, related issue.
- Don't push, open PRs or merge unless the owner asks.
- Every bug fix adds a test that fails without the fix.
- Snapshot tests (`tests/snapshots/`) hold the expected ingestion and retrieval output
  on the fixture PDFs. Update them only on purpose (`UPDATE_SNAPSHOTS=1 uv run pytest
  tests/test_snapshots.py`) and explain the diff in the PR.
- Coverage must stay above `fail_under` in `pyproject.toml`; raise it, never lower it.

## Automation layers

- **Claude Code hooks** (`.claude/settings.json`): agent guardrails only.
  `guard.py` blocks writes to `data/raw/`, `questions.jsonl`, `failure_causes.jsonl`,
  `judge_labels.jsonl`, `results/` and secrets,
  pushes to `main`, force-pushes, `--no-verify` and AI attribution in commits;
  `format.py` runs ruff on each edited Python file; `stop_check.py` runs
  `make check` before handing work back when code changed.
- **Git hooks** (pre-commit): the same cheap checks at commit time, for everyone.
- **GitHub Actions**: the authority; required checks block merging into `main`.

## How to work in this repo

- For any new module or pipeline stage, propose a plan first and wait for approval.
- If a decision affects evaluation validity (metrics, splits, labels,
  normalization, extraction repair), stop and ask instead of choosing.
- When unsure whether Arabic text was extracted correctly, show a sample.
- Keep `docs/experiments.md` and `docs/decisions/` up to date; update
  `CHANGELOG.md` when a step is merged; remind the owner about README and
  dataset card updates.
