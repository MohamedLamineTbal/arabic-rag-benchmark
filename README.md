# Arabic RAG Benchmark

Tests how well search methods find answers in Arabic and English business documents,
and shows where they fail.

[![CI](https://github.com/MohamedLamineTbal/arabic-rag-benchmark/actions/workflows/ci.yml/badge.svg)](https://github.com/MohamedLamineTbal/arabic-rag-benchmark/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)

## What this is

Retrieval-augmented generation (RAG) systems answer a question by first searching
documents for the right passage. If the search fails, the answer usually fails too. Most
of these systems are built and tested in English.

This project tests the search step on ten real Saudi documents, with 107 questions in
Arabic, English or a mix of both. It compares four search methods, and includes a web
app to try them side by side.

Arabic adds problems that English tests never see:

- PDFs that extract with letters in the wrong order
- Spelling variants (أ/إ/ا, ة/ه, ى/ي), diacritics and Arabic-Indic digits
- Questions in one language about documents written in the other

The benchmark asks four questions:

1. Which search method works best on Arabic and bilingual documents?
2. How much does each Arabic normalization rule help, measured one at a time?
3. How much worse is search when the question and the answer are in different languages?
4. What causes most failures: extraction, normalization, chunking, numbers and dates, or
   meaning?

## Results

**Keyword search (BM25) puts a correct passage in the top 5 for 57% of answerable
questions. Hybrid search with a reranker does it for 87%.**

| Method | How it searches | recall@5 [95% CI] | Compared with BM25 [95% CI] |
|---|---|---|---|
| BM25 | matches words | 0.461 [0.370, 0.546] | baseline |
| Dense | matches meaning | 0.536 [0.441, 0.625] | +0.075 [-0.028, 0.175], no difference shown |
| Hybrid | combines BM25 and dense | 0.577 [0.485, 0.665] | +0.116 [0.029, 0.207], better |
| Hybrid + rerank | reorders hybrid results with a second model | 0.748 [0.672, 0.815] | +0.287 [0.187, 0.381], better |

recall@5 is the share of a question's correct passages found in the top 5, averaged
over the 97 questions that have an answer. A method is called better only when the whole
interval of the difference is above zero.

- Reranking is slow: about 650 ms per question, against under 10 ms for the others.
- BM25 found nothing in the top 5 when the question and the answer were in different
  languages (0 of 24 questions).
- Of the eight Arabic normalization rules tested one at a time, only removing tatweel
  is shown to help BM25.

This is a small first set: see [Limitations](#limitations). Every experiment, including
what did not work, is in [docs/experiments.md](docs/experiments.md).

## Main finding: extraction breaks before search starts

In 6 of the 7 Arabic PDFs, the lam-alef letter pair comes out in the wrong order:
**الأجر** is extracted as **األجر**, **عملائنا** as **عمالئنا**. A user searching for the
correct word cannot match it exactly.

| Language | Documents | Pages | Passages | Pages with swapped letters |
|---|---:|---:|---:|---:|
| Arabic | 7 | 275 | 363 | 142 |
| English | 3 | 170 | 234 | 0 |

These pages are flagged, not silently repaired, so the evaluation can measure the cost.
Details are in the [ingestion report](docs/ingestion_report.md).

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
  the same way to questions and passages. Two more rules are off by default: repair of
  the lam-alef swap, and stripping the article (ال and its light proclitics).
- **Retrievers:** BM25 (`rank_bm25`), dense (`intfloat/multilingual-e5-small`), hybrid
  with reciprocal rank fusion, and a multilingual cross-encoder that reranks the top 50
  hybrid results. Models are pinned to exact versions.
- **Vector store:** exact cosine search in numpy by default, or Qdrant with the same
  rankings ([decision 011](docs/decisions/011-qdrant-vector-store.md)).
- **Evaluation:** recall, hit, MRR and nDCG at 1/5/10, overall and per question
  category, with seeded bootstrap 95% intervals and paired comparisons.

## Quick start

Requires [uv](https://docs.astral.sh/uv/); it installs Python 3.12 itself.

```bash
make install-dense                                   # dependencies incl. torch (several GB)
uv run arag download -c configs/default.yaml         # ten PDFs, about 17 MB
uv run arag ingest -c configs/default.yaml           # about 2 s -> 597 passages + report
uv run arag search -c configs/default.yaml --system hybrid "ما مدة فترة التجربة؟"
uv run arag evaluate -c configs/default.yaml --name default
```

The first dense run embeds all passages (about 75 s on a 4-core CPU); later runs reuse
the cached embeddings. Without `make install-dense`, BM25 works on its own.

Each evaluation writes a new folder in `results/` with its config, git commit, metrics,
per-question scores and failures. It never overwrites an earlier run. Other experiments
and every output file are in [docs/usage.md](docs/usage.md).

## Web app, API and Docker

- **Web app:** compare methods on one question, run experiments, upload PDFs and read
  reports. Run `make install-api && make serve`, then in a second terminal
  `make web-install && make web`, and open `http://localhost:3000`.
- **HTTP API:** the same engine over FastAPI, with interactive docs at
  `http://127.0.0.1:8000/docs` once `make serve` is running.
- **Answers with citations:** a language model answers from the top passages and cites
  them, or says they do not hold the answer. Needs `make install-llm` and an API key.
- **Docker:** `docker compose up --build` starts the API, the web app and Qdrant.

Setup, options and API routes are in [docs/usage.md](docs/usage.md).

## Project structure

```text
configs/               experiment configs (default, normalization ablation, generation)
prompts/               versioned prompts for answer generation
data/documents.csv     the ten source documents
data/raw/              downloaded PDFs (not committed) and SOURCES.md
data/qrels/            questions and relevance labels
data/collections/      uploaded document collections (not committed)
src/arag/              ingest/, normalize/, retrievers/, eval/, generate/, app/, api/, cli.py
web/                   Next.js web platform over the API (playground, lab, datasets, reports)
docker/, compose.yaml  Docker images and the full stack
tests/                 unit tests, fixture PDFs, end-to-end test
docs/                  usage, ingestion report, dataset card, experiment log, decisions/
```

## Development

```bash
make check      # ruff, strict mypy, fast tests
make test-all   # also slow tests that download the embedding model
make hooks      # install pre-commit hooks
make web-check  # web app: ESLint, tsc, Vitest
```

Design choices are recorded in [docs/decisions](docs/decisions).

The first 107 questions and their labels were drafted by an AI assistant, then reviewed
and accepted by the owner ([dataset card](docs/dataset_card.md)). To add more, follow
[data/qrels/README.md](data/qrels/README.md).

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

Next: settle the 12 `CHECK` notes, grow the question set, measure the LLM judge against
human labels (#14) and add documents (#23). The full plan is in
[docs/roadmap.md](docs/roadmap.md) and the
[GitHub issues](https://github.com/MohamedLamineTbal/arabic-rag-benchmark/issues).
