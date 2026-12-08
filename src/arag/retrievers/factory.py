"""Build the retriever a system config asks for."""

from arag.config import Config, SystemConfig
from arag.passages import Passage
from arag.retrievers.base import Retriever
from arag.retrievers.bm25 import BM25Retriever
from arag.retrievers.dense import DenseRetriever, Encoder, SentenceTransformerEncoder
from arag.retrievers.hybrid import HybridRetriever
from arag.retrievers.rerank import CrossEncoderScorer, RerankRetriever, Scorer


def _kind_uses_dense(kind: str, cfg: Config) -> bool:
    if kind == "hybrid":
        return "dense" in cfg.retrieval.hybrid.members
    if kind == "rerank":
        rerank = cfg.retrieval.rerank
        return rerank is not None and _kind_uses_dense(rerank.first_stage, cfg)
    return kind == "dense"


def uses_dense(system: SystemConfig, cfg: Config) -> bool:
    """True when the system needs the embedding model."""
    return _kind_uses_dense(system.retriever, cfg)


def uses_rerank(system: SystemConfig) -> bool:
    """True when the system needs the cross-encoder."""
    return system.retriever == "rerank"


def needs_model_extra(system: SystemConfig, cfg: Config) -> bool:
    """True when the system needs the optional `dense` extra (sentence-transformers)."""
    return uses_dense(system, cfg) or uses_rerank(system)


def shared_encoder(systems: list[SystemConfig], cfg: Config) -> Encoder | None:
    """Load the configured embedding model once if any system needs it, else return None."""
    if not any(uses_dense(s, cfg) for s in systems):
        return None
    dense = cfg.retrieval.dense
    return SentenceTransformerEncoder(dense.model, dense.revision, dense.device)


def shared_scorer(systems: list[SystemConfig], cfg: Config) -> Scorer | None:
    """Load the configured cross-encoder once if any system needs it, else return None."""
    if cfg.retrieval.rerank is None or not any(uses_rerank(s) for s in systems):
        return None
    return CrossEncoderScorer(cfg.retrieval.rerank)


def build_retriever(
    system: SystemConfig,
    passages: list[Passage],
    cfg: Config,
    encoder: Encoder | None = None,
    scorer: Scorer | None = None,
) -> Retriever:
    """Return the retriever for `system`, indexed on `passages`.

    Args:
        system: which retriever and normalization to use.
        passages: the corpus.
        cfg: the experiment config.
        encoder: the embedding model, loaded once and shared between systems (see
            `shared_encoder`); tests pass a small fake. Loaded here if not given.
        scorer: the cross-encoder, likewise shared (see `shared_scorer`).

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

    def make_stage(kind: str) -> Retriever:
        if kind == "hybrid":
            members = [make(member) for member in retrieval.hybrid.members]
            return HybridRetriever(members, retrieval.hybrid.rrf_k, retrieval.top_k)
        return make(kind)

    if system.retriever == "rerank":
        params = retrieval.rerank
        if params is None:
            raise ValueError("retrieval.rerank is not configured")
        first_stage = make_stage(params.first_stage)
        model = scorer or CrossEncoderScorer(params)
        return RerankRetriever(first_stage, passages, model, params, norm, cfg.paths.cache_dir)
    return make_stage(system.retriever)
