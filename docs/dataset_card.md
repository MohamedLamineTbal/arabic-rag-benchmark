# Dataset card

Status: **documents collected, first question set (107 questions) in place.** This
card is updated as the question set grows.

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

107 questions in `data/qrels/questions.jsonl`, across the nine fixed categories:

| Category | Questions |
|---|---|
| `simple_ar` | 28 |
| `ar_to_en` | 12 |
| `en_to_ar` | 12 |
| `numbers_dates` | 12 |
| `paraphrase` | 11 |
| `no_answer` | 10 |
| `mixed_lang` | 8 |
| `spelling_variant` | 8 |
| `multi_passage` | 6 |

Every `ar_to_en` and `en_to_ar` question has a `simple_ar` twin about the same fact
(12 + 12 pairs), used for the cross-lingual gap.

**Provenance.** This first set was drafted by an AI assistant at the owner's request,
then reviewed and accepted by the owner. Each label was checked by a script that the
passage contains the answering phrase, and the corpus was searched for other passages
with the same phrase. Labelling conventions:

- Arabic questions label Arabic passages, English questions English passages;
  `ar_to_en` labels English passages only, `en_to_ar` Arabic passages only;
  `mixed_lang` labels both.
- A question that names a source labels only that source; an unscoped question also
  labels company policies that give the same answer.
- Facts whose Arabic and English versions disagree are not used for twins.

See `data/qrels/README.md` for the format and how to add questions.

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
- The first question set was drafted from the passage text, and labels were found by
  phrase search. Questions may therefore share more words with their answers than
  real user questions do, which can favour keyword search (BM25). The `paraphrase`
  category is the check on this.
- 12 questions carry a `CHECK` note: a passage that may also answer them was not
  labelled, or the label rests on a reading that a second look could change. Recall
  on those questions may be slightly underestimated.
- Public documents only; real internal enterprise documents (emails, tickets,
  spreadsheets) are not represented.

## Intended use

Research and comparison of retrieval methods. Not for legal advice.
