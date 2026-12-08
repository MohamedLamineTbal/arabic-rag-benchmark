# 004: multilingual-e5-small as the first dense model

**Context.** Dense retrieval must handle Arabic, English and cross-lingual questions
and run on a CPU.

**Options.** multilingual-e5 (small/base/large), paraphrase-multilingual-MiniLM,
BGE-M3, Arabic-only models.

**Decision.** Start with `intfloat/multilingual-e5-small` (118M parameters, with the
`query: ` and `passage: ` prefixes it was trained with), set in the config.

**Consequences.** Fast enough on CPU for the whole corpus in about a minute. Larger
models are a config change and a separate experiment.

The model is pinned to a hub commit (`retrieval.dense.revision`), which is also part
of the embedding cache key, so a model update on the hub cannot change results silently.

Other models are compared as experiments (`retrieval.dense_variants`): BGE-M3 (568M
parameters, 1024 dimensions, MIT) in `configs/embedding_models.yaml`. The default stays
e5-small until the comparison shows a difference with confidence intervals.
