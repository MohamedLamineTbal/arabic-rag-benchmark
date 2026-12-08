"""Build the retriever a system config asks for."""

from arag.config import Config, SystemConfig
from arag.passages import Passage
from arag.retrievers.base import Retriever
from arag.retrievers.bm25 import BM25Retriever
from arag.retrievers.dense import DenseRetriever, Encoder, SentenceTransformerEncoder
from arag.retrievers.hybrid import HybridRetriever


def build_retriever(
    system: SystemConfig,
    passages: list[Passage],
    cfg: Config,
    encoder: Encoder | None = None,
) -> Retriever:
    """Return the retriever for `system`, indexed on `passages`.

    Args:
        system: which retriever and normalization to use.
        passages: the corpus.
        cfg: the experiment config.
        encoder: embedding model to use instead of the configured one (tests pass a
            small fake here).

    Returns:
        A ready-to-search retriever.
    """
    norm = cfg.normalization_for(system)
    retrieval = cfg.retrieval

    def make(kind: str) -> Retriever:
        if kind == "bm25":
            return BM25Retriever(passages, retrieval.bm25, norm)
        model = encoder or SentenceTransformerEncoder(retrieval.dense.model, retrieval.dense.device)
        return DenseRetriever(passages, model, retrieval.dense, norm, cfg.paths.cache_dir)

    if system.retriever == "hybrid":
        members = [make(kind) for kind in retrieval.hybrid.members]
        return HybridRetriever(members, retrieval.hybrid.rrf_k, retrieval.top_k)
    return make(system.retriever)
