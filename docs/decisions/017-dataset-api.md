# 017: document collections and questions through the API

**Context.** The platform's Datasets section (#16, #19) lets a person upload PDFs,
inspect what extraction and chunking made of them, and write questions. `data/raw`
holds the pinned benchmark sources and is read-only; questions and labels are written
by a person only.

**Options.** Upload into `data/raw` and the benchmark's documents CSV (breaks the
read-only rule and the pinned corpus); a separate store with its own pipeline
(duplicated logic); collections that reuse the pipeline through a config whose paths
point into the collection (chosen).

**Decision.** `paths.collections_dir` (default `data/collections/`, git-ignored; the
config refuses a folder inside `raw_dir`) holds one folder per collection:
`collection.json`, `documents.csv` (the benchmark's format; `url` holds the source,
plus `license` and `date`), `raw/<doc_id>.pdf`, `processed/`, `ingestion_report.md`
and `questions.jsonl`.

- Uploads need source, license and an ISO date. The file is named after the document
  id, written once, and refused when it is not a complete PDF, larger than
  `download.max_size_mb`, or already in the collection (same id or same bytes).
- Ingestion is `ingest_all` on a copy of the config with the collection's paths, so
  flags, cleaning and chunking are those of the benchmark; another config can lend its
  settings, and its passages go to their own file. The extraction cache is shared
  (keyed by file hash and settings).
- Pages are shown as extracted, with their quality flags; flagged text is never repaired.
- Questions, for a collection or a config, are appended only when a person submits
  them, through the app's `save_question`, so the same validator applies and nothing is
  written on any problem. The API has no PUT, PATCH or DELETE route: questions are never
  edited or removed through it, and it never generates questions or labels.
- The benchmark's documents are read through `/configs/{name}/documents`: pages, passages
  and the PDF. Nothing there writes to `data/raw`. Pages and the PDF are refused when the
  file is not the one pinned in the documents CSV, since the passages came from that one.

**Consequences.** Collections are separate from the benchmark: their passages and
questions never enter benchmark runs. Evaluating a collection is a later step.
Ingestion runs inside the request; large collections will need a background job.
The API serves the benchmark PDFs to whoever can reach it. It listens on this computer
only by default; check the licenses (`data/raw/SOURCES.md`) before exposing it.
