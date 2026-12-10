# Writing the benchmark questions

`questions.jsonl` in this folder is written **by a person**. Tools only help you
find passages and check the file; they never write questions or labels.

## Format

One JSON object per line:

```json
{"qid": "q001", "question": "ما مدة فترة التجربة؟", "category": "simple_ar", "relevant": ["labor_regulations_ar-0040"], "notes": "Article 53", "answer": "لا تزيد على تسعين يوما"}
```

| Field | Meaning |
|---|---|
| `qid` | Unique id: letters, digits, `_` or `-` |
| `question` | The question as a user would type it |
| `category` | One of the fixed categories below |
| `relevant` | Ids of every passage that answers it; `[]` only for `no_answer`. Ids come from the default chunking (`configs/default.yaml`) |
| `notes` | Optional: article number, why it is hard |
| `answer` | Optional: a short reference answer, written by you, used to judge answer correctness. Leave it out for `no_answer` questions |
| `pair` | Optional: the `qid` of the question's twin (see [Cross-lingual twins](#cross-lingual-twins)) |

Categories: `simple_ar`, `ar_to_en`, `en_to_ar`, `mixed_lang`, `spelling_variant`,
`paraphrase`, `numbers_dates`, `multi_passage`, `no_answer`.

## Workflow

1. Read a document and pick a fact a real employee or analyst would ask about.
2. Write the question **before** searching, so the wording is not biased by the
   retrievers.
3. Find every passage that answers it. Use several systems so you do not only
   label what one method finds:

   ```
   uv run arag search -c configs/default.yaml --system bm25 "your question" --k 10
   uv run arag search -c configs/default.yaml --system dense "your question" --k 10
   uv run arag show -c configs/default.yaml labor_regulations_ar-0040
   ```

4. Add the line, then check the file:

   ```
   uv run arag validate-questions -c configs/default.yaml
   ```

   The app's Admin tab and the API (`POST /configs/{name}/questions`) can append the
   line for you: they save exactly what you submitted, and only if the same validator
   accepts it.

## Cross-lingual twins

Research question 3 asks how much worse retrieval is when the question and the
answer are in different languages. Comparing all `ar_to_en` questions with all
`simple_ar` questions would also compare different facts, so each cross-lingual
question gets a **twin**: a `simple_ar` question about the same fact, answered by
the Arabic version of the passage. The run then compares each question with its
own twin.

```json
{"qid": "q101", "question": "ما مدة فترة التجربة؟", "category": "simple_ar", "relevant": ["labor_regulations_ar-0040"]}
{"qid": "q102", "question": "ما مدة فترة التجربة؟", "category": "ar_to_en", "relevant": ["labor_regulations_en-0035"], "pair": "q101"}
{"qid": "q103", "question": "How long is the probation period?", "category": "en_to_ar", "relevant": ["labor_regulations_ar-0040"], "pair": "q104"}
{"qid": "q104", "question": "ما مدة فترة التجربة؟", "category": "simple_ar", "relevant": ["labor_regulations_ar-0040"]}
```

(Ids above are made up; look up real ones with `arag search` and `arag show`.)

- A pair is one `ar_to_en` or `en_to_ar` question and one `simple_ar` question.
- Put `pair` on either question, or on both; if both, they must name each other.
- A question is in at most one pair, so an `ar_to_en` and an `en_to_ar` question
  each need their own `simple_ar` twin.
- For `ar_to_en` the twin can repeat the Arabic question: only the answer's
  language changes. For `en_to_ar` the twin is the Arabic question a user would
  ask for the same Arabic passage.
- Write the twin first: `validate-questions` and the Admin tab reject a `pair`
  that names a question not yet in the file.
- Ask exactly the same fact in both questions; label every passage that answers
  each one, as usual.
- Unpaired cross-lingual questions are still scored in their category; they are
  only left out of the twin comparison.

## Important

- Passage ids come from chunking. If chunking settings change, ids change and
  `validate-questions` will report labels that point to passages that no longer exist.
  Settle the chunking settings before writing many questions.
- Passages flagged `swapped_lam_alef`, `reversed` or `broken` are still valid
  answers: a failure there is an extraction finding, which is part of the benchmark.

## Confirming failure causes

Each run writes `results/<run_id>/failures.md`: every answerable question a system
missed (no labelled passage in the top 10), with the expected and retrieved passages
and automatic hints. Hints only suggest a cause. A person confirms it in
`failure_causes.jsonl`, one line per question and system:

```json
{"qid": "q001", "system": "bm25", "cause": "normalization", "note": "ال not stripped"}
```

Causes: `extraction`, `chunking`, `normalization`, `numbers_dates`, `semantics`.
`validate-questions` checks this file too. The next run reports confirmed causes
next to the suggestions, and lists confirmed causes for misses it no longer has.

## Labelling judge decisions

Runs with an LLM judge (`configs/generation.yaml`) save every judge decision in
`results/<run_id>/judgments.jsonl`. To check the judge, label a sample by hand:

1. `uv run arag judge-sample -c configs/generation.yaml --run RUN_ID` writes a sheet to
   `data/processed/judge_samples/RUN_ID.jsonl`. Each row shows what the judge saw (the
   question, a claim and the passages it cites, or an answer and your reference
   answer) and an empty `"label": null`. The judge's verdict is hidden on purpose.
2. For each row, decide yourself and set `"label": true` or `false` (add a `note` if
   useful). Faithfulness: true if the passages support every fact in the claim.
   Correctness: true if the answer gives the facts of the reference answer.
3. Copy the filled rows into `judge_labels.jsonl` in this folder (extra fields are
   ignored), then run `uv run arag validate-questions -c configs/generation.yaml`.
4. `uv run arag judge-agreement -c configs/generation.yaml --run RUN_ID` prints the
   agreement; every later judged run reports it too.
