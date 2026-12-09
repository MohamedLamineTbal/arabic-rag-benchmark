# 019: configs saved from the Experiment Lab

**Context.** The Experiment Lab (#18) lets a person configure and run an experiment
without the terminal. Every run must stay reproducible from a YAML config, and the
data a run is scored on (documents, questions, labels) must not change by accident.

**Options.** Run unsaved settings sent with the request (no file to reproduce the
run from); let the browser write any YAML (paths and question files could change);
save a copy of an existing config with a fixed set of changes (chosen).

**Decision.** `POST /configs` copies a base config next to the others and changes only
chunking, systems (retriever, embedding model, normalization overrides), baseline and
the reranker's first stage and candidates. Paths, documents, questions and labels come
from the base. The file is validated before it is written, starts with a comment
naming its base, and is never overwritten (409).

- A chunking that differs from the labels' maps labels by word overlap (decision 009).
  The overlap is a choice about evaluation validity, so the request must carry it;
  the API and the page never default it.
- An evaluation job writes missing passages files first (stage `ingesting`), then
  evaluates. It does not rewrite the committed ingestion report.

**Consequences.** Configs made in the browser are ordinary files: they can be
reviewed, committed and rerun from the CLI. The API can now write files in the
configs folder; it still never writes questions, labels or run folders by hand.
