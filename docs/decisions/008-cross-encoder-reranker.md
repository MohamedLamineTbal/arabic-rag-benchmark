# 008: cross-encoder reranker over hybrid retrieval

**Context.** Research question 1 compares BM25, dense, hybrid and reranked retrieval.
A reranker must read Arabic and English and run on a laptop CPU.

**Options.** `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (118M parameters, trained on
mMARCO including Arabic, Apache-2.0); `BAAI/bge-reranker-v2-m3` (568M, stronger,
several times slower on CPU); an LLM as reranker (cost, nondeterminism).

**Decision.** The mMiniLM cross-encoder rescores the top 50 hybrid candidates, pinned to
a hub revision. Model, first stage and candidate count are config settings, so BGE can
be compared as its own experiment. Scores are cached per query and candidate texts.

**Consequences.** Reranking can only reorder what the first stage found: recall at the
candidate depth caps it. It costs roughly a second per query on CPU.
