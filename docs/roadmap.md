# Roadmap

The project grows from a retrieval benchmark into a research platform for Arabic RAG,
in two parts that work together:

1. **A research and experimentation platform** to evaluate, compare and improve
   Arabic and bilingual RAG systems.
2. **A working document search and answer system** that uses the best configurations
   the research finds.

The deliverable stays the same: trustworthy, reproducible numbers and a clear failure
analysis. A chat interface is optional and secondary.

## Platform sections

| Section | What it does |
|---|---|
| Experiment Lab | Configure and run experiments: embedding models, chunking, dense/hybrid retrieval, rerankers |
| Datasets | Upload PDFs, inspect extracted text and chunks, write questions and link them to passages |
| Retrieval Playground | Ask a question; inspect retrieved passages, scores, rank changes and whether the right evidence was found |
| Reports | Recall@k, MRR, nDCG, faithfulness, answer correctness, abstention; comparisons and failure examples |

## Architecture

| Layer | Technology |
|---|---|
| Frontend | Next.js |
| Backend | Python + FastAPI |
| Orchestration | Custom pipeline (this package) |
| Vector store | numpy exact search now; Qdrant when the data grows |
| Sparse retrieval | BM25 |
| Embeddings | multilingual-e5, BGE-M3 |
| Reranking | Cross-encoder |
| Evaluation | Custom metrics + Ragas where it fits |
| Infrastructure | Docker + GitHub Actions |

## Milestones

Tracked as GitHub issues, one milestone per phase.

1. **Evaluation engine:** question set (#3), baseline (#4), normalization ablation
   (#5), reranking (#6), embedding models (#7), chunking (#8), failure analysis (#9),
   cross-lingual gap (#10).
2. **RAG engine:** LLM choice (#11), answers with citations and abstention (#12),
   generation metrics (#13), judge–human agreement (#14).
3. **Backend API:** FastAPI service (#15), dataset management (#16).
4. **Web platform:** scaffold and playground (#17), Experiment Lab (#18), Datasets
   (#19), Reports (#20).
5. **Scale and infrastructure:** Qdrant (#21), Docker (#22), more documents (#23).
6. **Research report** (#24).

The question set (#3) blocks every result: it is written by a person.
