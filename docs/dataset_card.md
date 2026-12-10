# Dataset card

Status: **documents collected, questions not written yet.** This card is updated as
the question set grows.

## Purpose

Measure where retrieval breaks on Arabic, English and mixed enterprise documents:
lexical vs dense vs hybrid methods, the effect of each Arabic normalization rule,
cross-lingual questions, and the causes of failure.

## Documents

Ten public Saudi documents (see `data/raw/SOURCES.md` and `data/documents.csv`):
a listed company's board report (Arabic and English editions), the Labor Law
implementing regulations (Arabic and English), a summary of Labor Law amendments, the
Personal Data Protection Law (English) and an Arabic handbook on it, a worker rights
guide, and two non-profit HR policy manuals. 7 Arabic, 3 English; 445 pages, 597
passages with the default settings.

Licenses are **not verified yet**. The PDFs are not redistributed: a download
command fetches them from the publishers.

## Questions

To be written by hand by the project owner; see `data/qrels/README.md`.
Planned: about 150 questions across nine fixed categories (`simple_ar`, `ar_to_en`,
`en_to_ar`, `mixed_lang`, `spelling_variant`, `paraphrase`, `numbers_dates`,
`multi_passage`, `no_answer`).

Each question may carry a short reference answer (`answer`), also written by hand, used
to judge answer correctness (decision 016). `no_answer` questions have none: the
expected behaviour is to abstain.

## Known issues and biases

- 6 of 7 Arabic PDFs have the lam-alef ligature extracted in the wrong order on
  most pages (see `docs/ingestion_report.md`).
- The Arabic and English labor regulations may be different editions (2025 vs 2023
  uploads); check article alignment before writing cross-lingual pairs.
- One annotator; no agreement measure yet.
- LLM-judged answer metrics (faithfulness, correctness) depend on the judge. A person
  labels a sample of judge decisions (`data/qrels/judge_labels.jsonl`, sampled blind by
  `arag judge-sample`); agreement (percent and Cohen's kappa, per language) is reported
  with every judged run. **Agreement numbers: not measured yet** (no labels written).
- Public documents only; real internal enterprise documents (emails, tickets,
  spreadsheets) are not represented.

## Intended use

Research and comparison of retrieval methods. Not for legal advice.
