"""Build the retriever a system config asks for."""

from collections.abc import Mapping

from arag.config import Config, DenseConfig, SystemConfig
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


def model_key(params: DenseConfig) -> str:
    """Return the name that identifies an embedding model version."""
    return f"{params.model}@{params.revision}"


def load_encoder(params: DenseConfig) -> Encoder:
    """Load one embedding model at its pinned revision."""
    return SentenceTransformerEncoder(params.model, params.revision, params.device)


def shared_encoders(systems: list[SystemConfig], cfg: Config) -> dict[str, Encoder]:
    """Load each embedding model the systems need once, keyed by `model_key`."""
    encoders: dict[str, Encoder] = {}
    for system in systems:
        if uses_dense(system, cfg):
            params = cfg.dense_for(system)
            key = model_key(params)
            if key not in encoders:
                encoders[key] = load_encoder(params)
    return encoders


def shared_scorer(systems: list[SystemConfig], cfg: Config) -> Scorer | None:
    """Load the configured cross-encoder once if any system needs it, else return None."""
    if cfg.retrieval.rerank is None or not any(uses_rerank(s) for s in systems):
        return None
    return CrossEncoderScorer(cfg.retrieval.rerank)


def build_retriever(
    system: SystemConfig,
    passages: list[Passage],
    cfg: Config,
    encoder: Encoder | Mapping[str, Encoder] | None = None,
    scorer: Scorer | None = None,
) -> Retriever:
    """Return the retriever for `system`, indexed on `passages`.

    Args:
        system: which retriever and normalization to use.
        passages: the corpus.
        cfg: the experiment config.
        encoder: embedding models loaded once and shared between systems, keyed by
            `model_key` (see `shared_encoders`), or one model for every dense system
            (tests pass a small fake). Loaded here when missing.
        scorer: the cross-encoder, likewise shared (see `shared_scorer`).

    Returns:
        A ready-to-search retriever.
    """
    norm = cfg.normalization_for(system)
    retrieval = cfg.retrieval

    def make(kind: str) -> Retriever:
        if kind == "bm25":
            return BM25Retriever(passages, retrieval.bm25, norm)
        params = cfg.dense_for(system)
        if encoder is None or isinstance(encoder, Mapping):
            model = (encoder or {}).get(model_key(params)) or load_encoder(params)
        else:
            model = encoder
        return DenseRetriever(
            passages, model, params, norm, cfg.paths.cache_dir, retrieval.vector_store
        )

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
