# 013: lam-alef repair and article prefix stripping as switchable rules

**Context.** Research question 2 measures each Arabic normalization rule alone (#5).
Two problems are not covered by the six character rules: PDF extraction swaps the
lam-alef ligature in 142 pages of six Arabic documents (الأجر → األجر, لا → ال;
decision 001 flags it), and BM25 does not match الإجازة with إجازة (the article).

**Options.** Repair the extracted text at ingestion (hides the defect and changes
what users see); repair a copy at retrieval time as a normalization rule (chosen);
leave it as a measured weakness only. For prefixes: a full light stemmer (Light10:
more prefixes and suffixes, more collisions); article prefixes only (chosen).

**Decision.** Two rules in `src/arag/normalize/rules.py`, each with its own switch,
applied to queries and passages alike on a copy of the text:

- `lam_alef` repairs only unambiguous forms: an alef + alef + lam at the start of a
  word, optionally after و ف ب ك ل (the pattern `ingest/quality.py` flags), becomes
  the article + alef (األجر → الأجر, باأللفاظ → بالألفاظ, االلتزام → الالتزام), and
  the stand-alone words ال and إال (also after و or ف) become لا and إلا. Swaps
  inside a word (خالل for خلال, عمالئنا for عملائنا) are left, because the same
  letters spell real words (العمال).
- `prefixes` removes ال وال فال بال كال لل ولل فلل (and a tatweel right after) from
  the start of a word when at least two letters remain. It runs after every other
  rule. Suffixes and other prefixes are kept.

Both are `false` in every shipped config and measured as `bm25_only_lam_alef` and
`bm25_only_prefixes` against `bm25_none` in `configs/normalization_ablation.yaml`.
The failure-cause hint (decision 012) keeps the six character rules as its reference.
The prefix list and the two-letter minimum are part of the rule's definition, like
the character sets of the other rules, not tuning knobs.

**Consequences.** On the ingested corpus, `lam_alef` changes 207 of 363 Arabic or
mixed passages, exactly the ones carrying `swapped_lam_alef`, and nothing in the
clean `labor_regulations_ar`. `prefixes` strips 29,924 of 92,077 Arabic tokens and
creates some collisions (التي → تي, الحق → حق, الله → له, والدة → دة). Neither
becomes a default until per-rule deltas with paired intervals exist on the
human-written questions; that change needs a new decision.

**Limit found later (2026-12-31).** The stand-alone ال is not always a swapped لا: when
extraction splits a word, its article stands alone (ال تعيين for التعيين, ال مؤسسي for
المؤسسي, ال.راتب for الراتب) and the rule turns "the" into "not". In the default
passages, the لا/إلا part of the rule changes 288 words. Read one by one in context, 18
are wrong (6%): 15 in `hr_policy_hayat_ar` and 3 in `hr_policy_jtaos_ar`. All 38 changes
to إلا are right. The rule is kept as it is: repairing only before ي or ت would still
break ال تعيين and would miss correct cases such as لا الحصر, and a new rule would no
longer match the measured `bm25_only_lam_alef` results.
