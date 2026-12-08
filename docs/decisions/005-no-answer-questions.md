# 005: no_answer questions have no ranking metrics

**Context.** Recall, MRR and nDCG are undefined when nothing is relevant.

**Options.** Score them as 0 or 1; drop them; keep them out of ranking metrics but
in the results.

**Decision.** Ranking metrics use answerable questions only. `no_answer` questions
are still searched and kept in `per_query.csv` with what was retrieved.

**Consequences.** Averages are not distorted, and nothing is hidden. Measuring
whether a system correctly finds nothing needs a score threshold or a reader model,
which is future work and an evaluation decision for the owner.
