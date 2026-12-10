# 011: Qdrant as an optional vector store, with exact search only

**Context.** Dense search keeps every embedding in a numpy matrix (decision 003). That
is right for the current 600 passages, but the roadmap adds more documents and a
backend service (#21, #23), where vectors should live in a vector database. Whatever
stores the vectors must not change the numbers the benchmark reports.

**Options.** Keep numpy only; FAISS; Qdrant (embedded local mode, on disk, or a
server); pgvector.

**Decision.** Qdrant behind the same retriever interface, selected per experiment with
`retrieval.vector_store.backend` (`numpy` or `qdrant`). numpy stays the default and the
backend of every reported result. qdrant-client is an optional extra
(`make install-qdrant`), so CI and the core install do not need it. Qdrant was chosen
because it runs embedded in the Python process (in memory or on disk) for tests and
small runs, and as a server for the platform, with the same client code.

Rankings must match exact numpy search, so:

- the collection uses the dot product on the already L2-normalized embeddings
  (`Distance.DOT`), not `COSINE`, which would normalize them again;
- every query asks for exact search (`SearchParams(exact=True)`). Approximate HNSW
  search is not offered in the config: it would change the rankings, and using it
  for reported numbers is a decision about evaluation validity, to be taken
  separately;
- ties are broken in corpus order, as `top_k_hits` does: the backend is asked for one
  point more than `k`, and for twice as many while that point ties with the k-th;
- embeddings still come from the on-disk embedding cache. The collection is named
  after the same cache key (model and exact texts), and is reused only if it holds
  the same number of points of the same size.

**Consequences.** Tests compare Qdrant (in-memory local mode) with numpy search on
random vectors, vectors with many tied scores, the fixture PDFs and every dense-based
system: rankings are identical and scores agree to float precision. Qdrant may compute
scores in a different floating-point order, so two passages whose scores differ by
about 1e-7 could swap; a run with `configs/vector_store_qdrant.yaml` next to
`configs/default.yaml` checks this on the real corpus. A test against a Qdrant server
is marked `slow` and runs when `ARAG_QDRANT_URL` is set.
