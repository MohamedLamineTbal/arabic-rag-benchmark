# 003: Exact cosine search in numpy instead of FAISS

**Context.** The corpus has about 600 passages. FAISS was in the planned stack.

**Options.** FAISS exact index (`IndexFlatIP`); FAISS approximate index; numpy dot product.

**Decision.** Exact cosine similarity with numpy on normalized embeddings.

**Consequences.** Same ranking as an exact FAISS index, no extra dependency, and
the dense search logic is tested in CI without installing torch. Revisit if the
corpus grows past tens of thousands of passages.
