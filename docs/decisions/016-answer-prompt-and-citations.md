# 016: answer prompt, citations to passage ids, and abstention

**Context.** Issue #12 turns retrieval into question answering. Answers must be checkable:
which passage supports which statement, and whether the model admits when the passages
do not answer the question (`no_answer` questions, decision 005).

**Options for citations.** Free text with document and page names (hard to check
automatically); the API's document citations feature (character ranges, but it cannot be
combined with structured outputs); claims that list passage ids (chosen).

**Decision.**

- **Format.** The model returns JSON: `{"abstain": bool, "claims": [{"text", "citations"}]}`.
  Each claim is one sentence stating one fact and lists the ids of the passages that state
  it. Passages are shown to the model as `[passage_id] (document doc_id, pages)` followed by
  their text, best first. Document and page of a citation come from the passage record, so
  they are never invented by the model.
- **Abstention.** When the passages do not contain the answer, the model sets `abstain`
  to true and makes no claims. It answers every question, including `no_answer` ones:
  abstaining there is the behaviour being measured.
- **Language.** The answer is written in the question's language: Arabic unless the
  question has more Latin-script than Arabic-script words. Numbers, dates and article
  numbers are copied as the passages give them.
- **Prompts are versioned files.** The wording lives in `prompts/answer_v1.yaml` (system
  rules, templates, the abstention message in Arabic and English). The file's `version`
  is stored with every answer. Wording changes go into a new file (`answer_v2.yaml`),
  never into an existing version.
- **Context.** Each system listed in `generation.systems` gives its top `generation.k`
  (5) passages; the first system is the baseline for comparisons.
- **Nothing is repaired.** Citations to ids that were not given, claims without a
  citation, an abstention that still makes claims, unparseable or cut-off replies are
  kept as returned and listed in the answer's `problems`, so metrics count them.

**Consequences.** Claim-level citations make faithfulness checkable claim by claim (#13).
The answer is only as good as the top five passages: a retrieval miss leads to a wrong
answer or an abstention, which is reported, not hidden.

## Generation metrics (#13)

**Context.** `arag evaluate` must report answer quality next to retrieval, per category,
with intervals. Some judgments need a model; those must stay checkable against people.

**Options.** Ragas (ready-made faithfulness and correctness, but its prompts and claim
splitting are English-oriented, it adds an LLM framework and its own provider
settings, and its calls bypass our cache and decision ids); custom metrics on our
claim-and-citation format (chosen).

**Decision.**

- **Without a model** (`src/arag/eval/answer_metrics.py`, checked by hand in tests):
  - *abstention accuracy*: 1 when the answer abstains on a `no_answer` question or
    answers any other question; a broken reply is wrong either way. Its `no_answer` row
    is the abstention rate, the other rows the answer rate.
  - *citation precision*: share of cited passages that are labelled relevant, on
    answerable questions answered with at least one citation. Labels can miss
    passages that also hold the answer, so this is a lower bound.
  - *citation recall*: share of labelled passages cited, on every answerable question
    (0 when it did not answer). It is capped by retrieval: only the top k can be cited.
- **With the LLM judge** (`src/arag/eval/judge.py`, `prompts/judge_v1.yaml`, through the
  same cached `Generator`; `generation.judge` in the config):
  - *faithfulness*: each claim is judged against the text of the given passages it
    cites; an answer scores the share of supported claims. A claim citing no given
    passage is unsupported by rule, without a call.
  - *correctness*: the answer is judged against the person's reference answer, when the
    question has one (optional `answer` field; reference answers are written by a person,
    like the questions). Not answering an answerable question is incorrect by rule.
  - Verdicts are strict booleans; an unreadable or cut-off judge reply gives no
    verdict, is counted as unreadable and is left out of the mean.
  - Every decision is saved in `judgments.jsonl` with a `decision_id` that depends only
    on what was judged, so human labels stay valid when the judge changes (#14). The
    judge is the same model family as the answer writer by default; self-preference
    is one reason its agreement with people is measured.
- **Aggregation like retrieval.** Seeded bootstrap intervals overall and per category; a
  metric that does not apply to a question is left out and `n` says how many questions
  each number covers. Systems are compared with the first generation system by a
  paired bootstrap over the questions where the metric applies to both. Every answer and
  its values are in `answer_scores.csv`.

**Consequences.** Faithfulness and correctness are only as trustworthy as the judge's
agreement with human labels, which is reported with every judged run (#14).

## Judge agreement with human labels (#14)

**Decision.**

- **Labels.** A person labels a sample of judge decisions in
  `data/qrels/judge_labels.jsonl` (`generation.judge.labels_path`): one line per
  decision with its `decision_id`, `metric` and a true/false `label`. The file is
  written by a person only, checked by `validate-questions`, and protected by the guard
  hook like `questions.jsonl`.
- **Blind, balanced sample.** `arag judge-sample --run RUN_ID` writes a sheet of
  `generation.judge.sample_size` decisions to `data/processed/judge_samples/`, seeded,
  taking turns across metric and question language, skipping decisions already
  labelled and decisions made by rule. The sheet shows what the judge saw (question,
  claim and cited passages, or answer and reference) but **not** the judge's verdict.
  Filled rows can be copied into the labels file as they are; extra fields are ignored.
- **Agreement.** Percent agreement and Cohen's kappa between judge and human, per
  metric, overall and per question language (`ar`, `en`), with seeded bootstrap
  intervals (pairs resampled; resamples where kappa is undefined are skipped). A
  decision that appears under two systems counts once. Kappa is shown as undefined
  when every verdict is the same. Every judged run reports it in `metrics.json` and
  `summary.md`, with `n = 0` before anyone has labelled; `arag judge-agreement --run
  RUN_ID` recomputes it for an earlier run after new labels, printing it without
  touching the run folder.

**Consequences.** Labelling is the owner's task. Until labels exist, judged metrics are
reported with an explicit "0 labelled" agreement row and should not be relied on.
