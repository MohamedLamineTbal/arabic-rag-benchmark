# 020: cross-lingual questions search only the answer's language

**Context.** Most documents exist in Arabic and English. The first baseline scored 0.000
on all 24 `ar_to_en` and `en_to_ar` questions for every system: an Arabic question found
the Arabic version of its answer (10–11 of 12 in the top 5), which is not labelled for
an `ar_to_en` question. As labelled, the category could only measure "does search leave
its own language when a same-language answer exists", never research question 3.

**Options.** Search the whole corpus and count either language as correct (needs new
labels); keep the whole corpus and report 0 (measures nothing about cross-lingual
matching); search only passages in the answer's language (chosen by the owner).

**Decision.** `ar_to_en` questions are searched in `en` passages only, `en_to_ar` in
`ar` passages only. Each system is built once per target language on that subset.
`mixed` passages are left out: in a first try that kept them, BM25 matched them on the
question's own language and they took the top rank for all 24 questions, which also
dragged hybrid down. No cross-lingual label is a mixed passage. A cross-lingual label outside its question's search corpus stops the run.
Every other category still searches the whole corpus.

**Consequences.** Cross-lingual scores measure matching across languages on a smaller
corpus (fewer distractors), so they are not directly comparable with whole-corpus
categories; the twin gap compares them anyway and should be read with that in mind.
