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
