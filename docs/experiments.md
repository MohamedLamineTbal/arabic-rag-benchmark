# Experiment log

Newest first. Every entry: date, hypothesis, change, result, conclusion.
Experiments that did not work stay in the log.

## 2026-12-08: First ingestion of the ten documents

- **Hypothesis.** PyMuPDF extracts the Arabic PDFs well enough to search them.
- **Change.** First run of `arag ingest` with `configs/default.yaml`.
- **Result.** 445 pages, 597 passages. 42 pages are almost empty (covers,
  charts, scanned images). No page is reversed or broken, but **142 pages in 6 of the
  7 Arabic documents have the lam-alef ligature extracted in the wrong order**
  (الأجر → األجر, عملائنا → عمالئنا, لا يتعارض → ال يتعارض). Only
  `labor_regulations_ar` is clean. On flagged pages roughly 4–8% of words are
  affected. Letters joined by other ligatures are sometimes swapped too
  (التي → اليت, مبرم بين → مربم بني); these are not detected yet.
- **Conclusion.** The hypothesis is only partly true. Extraction is a major failure
  cause candidate for research question 4. Flagged, not repaired
  (docs/decisions/001). A repair experiment is a decision for the owner.

## 2026-12-08: Sanity check of the three retrievers on the real corpus

- **Hypothesis.** BM25, dense (multilingual-e5-small) and hybrid return on-topic
  passages for simple questions.
- **Change.** `arag search` with three hand-typed questions (Arabic annual leave,
  English probation period, Arabic Jarir net profit). Not an evaluation: no
  labels, no metrics.
- **Result.** All three return passages from the right document and article area.
  Dense similarity scores are bunched (top three within 0.001 for one query), so
  small score differences decide its ranking.
- **Conclusion.** The pipeline works end to end on real data. Real numbers need the
  hand-written questions in `data/qrels/questions.jsonl`.
