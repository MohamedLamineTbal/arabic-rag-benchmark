# Writing the benchmark questions

`questions.jsonl` in this folder is written **by a person**. Tools only help you
find passages and check the file; they never write questions or labels.

## Format

One JSON object per line:

```json
{"qid": "q001", "question": "ما مدة فترة التجربة؟", "category": "simple_ar", "relevant": ["labor_regulations_ar-0040"], "notes": "Article 53"}
```

| Field | Meaning |
|---|---|
| `qid` | Unique id: letters, digits, `_` or `-` |
| `question` | The question as a user would type it |
| `category` | One of the fixed categories below |
| `relevant` | Ids of every passage that answers it; `[]` only for `no_answer`. Ids come from the default chunking (`configs/default.yaml`) |
| `notes` | Optional: article number, why it is hard, the expected answer |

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
