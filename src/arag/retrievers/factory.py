"""Build the retriever a system config asks for."""

from arag.config import Config, SystemConfig
from arag.passages import Passage
from arag.retrievers.base import Retriever
from arag.retrievers.bm25 import BM25Retriever
from arag.retrievers.dense import DenseRetriever, Encoder, SentenceTransformerEncoder
from arag.retrievers.hybrid import HybridRetriever


def uses_dense(system: SystemConfig, cfg: Config) -> bool:
    """True when the system needs the embedding model."""
    if system.retriever == "hybrid":
        return "dense" in cfg.retrieval.hybrid.members
    return system.retriever == "dense"


def shared_encoder(systems: list[SystemConfig], cfg: Config) -> Encoder | None:
    """Load the configured embedding model once if any system needs it, else return None."""
    if not any(uses_dense(s, cfg) for s in systems):
        return None
    dense = cfg.retrieval.dense
    return SentenceTransformerEncoder(dense.model, dense.revision, dense.device)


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
        encoder: the embedding model, loaded once and shared between systems (see
            `shared_encoder`); tests pass a small fake. Loaded here if not given.

    Returns:
        A ready-to-search retriever.
    """
    norm = cfg.normalization_for(system)
    retrieval = cfg.retrieval

    def make(kind: str) -> Retriever:
        if kind == "bm25":
            return BM25Retriever(passages, retrieval.bm25, norm)
        dense = retrieval.dense
        model = encoder or SentenceTransformerEncoder(dense.model, dense.revision, dense.device)
        return DenseRetriever(passages, model, retrieval.dense, norm, cfg.paths.cache_dir)

    if system.retriever == "hybrid":
        members = [make(kind) for kind in retrieval.hybrid.members]
        return HybridRetriever(members, retrieval.hybrid.rrf_k, retrieval.top_k)
    return make(system.retriever)
