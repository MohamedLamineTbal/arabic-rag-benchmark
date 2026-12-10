# 014: cross-lingual gap measured on twin pairs

**Context.** Research question 3 asks how much worse cross-lingual retrieval is than
same-language retrieval (#10). Comparing the `ar_to_en` / `en_to_ar` category means
with the `simple_ar` mean would also compare different facts, passages and difficulty,
and the two groups could not be compared with a paired bootstrap.

**Options.** Compare category means with an unpaired interval (confounded by the
facts asked); have a person write a same-language twin for each cross-lingual
question and compare within pairs (chosen by the owner).

**Decision.** An optional `pair` field links an `ar_to_en` or `en_to_ar` question to a
`simple_ar` twin asking the same fact. Either side may carry it; if both do, they name
each other. A question is in at most one pair. The validator rejects pairs naming a
missing question, the question itself, two cross-lingual questions, or any other
category. For each system, direction and metric a run reports the twin mean, the
cross-lingual mean and the gap (cross-lingual minus twin), each with a seeded
percentile bootstrap interval; the gap uses the paired bootstrap of the comparisons
(`evaluation.bootstrap_samples`, `confidence`, `seed`). Pairs are taken in file order.
The verdict wording is the comparisons': better or worse only when the interval of the
gap excludes zero. Unpaired cross-lingual questions are counted and shown but left out
of the gap; they still count in their category.

**Consequences.** The gap holds the fact fixed and isolates the language change; its
size depends on the twins being honest equivalents, which only the writer can ensure.
`simple_ar` is the only twin category (the category list is fixed and has no
English-only category), so for `ar_to_en` the passage language changes and for
`en_to_ar` the question language changes. As elsewhere, there is no minimum number of
pairs: with very few pairs the percentile bootstrap gives narrow or zero-width
intervals, so the pair count is printed next to every gap and must be read with it.
