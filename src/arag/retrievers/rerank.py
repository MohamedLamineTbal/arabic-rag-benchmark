"""Reranking: a cross-encoder rescores the top candidates of a first-stage retriever."""

import hashlib
import logging
from pathlib import Path
from typing import Protocol

import numpy as np
import numpy.typing as npt

from arag.config import NormalizationConfig, RerankConfig
from arag.normalize.rules import normalize
from arag.passages import Passage
from arag.retrievers.base import Hit, Retriever

logger = logging.getLogger(__name__)

Scores = npt.NDArray[np.float64]


class Scorer(Protocol):
    """Scores how well each passage answers a query; higher is better."""

    name: str

    def score(self, query: str, texts: list[str], batch_size: int) -> Scores:
        """Return one score per text."""
        ...


class CrossEncoderScorer:
    """A sentence-transformers cross-encoder, loaded when the scorer is created."""

    def __init__(self, params: RerankConfig) -> None:
        """Load the model at its pinned revision, from the local cache when possible.

        Args:
            params: model, revision, max length and device.
        """
        from sentence_transformers import CrossEncoder

        self.name = f"{params.model}@{params.revision}"  # part of the score cache key
        kwargs = {
            "revision": params.revision,
            "device": params.device,
            "max_length": params.max_length,
        }
        try:
            self._model = CrossEncoder(params.model, local_files_only=True, **kwargs)
        except OSError:
            logger.info("Model %s is not cached; downloading it", self.name)
            self._model = CrossEncoder(params.model, **kwargs)

    def score(self, query: str, texts: list[str], batch_size: int) -> Scores:
        """Score each (query, text) pair with the cross-encoder."""
        pairs = [(query, text) for text in texts]
        scores = self._model.predict(pairs, batch_size=batch_size, show_progress_bar=False)
        return np.asarray(scores, dtype=np.float64)


def score_cache_key(model: str, query: str, texts: list[str]) -> str:
    """Return a key that changes whenever the model, the query or any text changes."""
    digest = hashlib.sha256(model.encode("utf-8") + b"\x01" + query.encode("utf-8"))
    for text in texts:
        digest.update(b"\x00" + text.encode("utf-8"))
    return digest.hexdigest()[:24]


def cached_scores(
    scorer: Scorer, query: str, texts: list[str], batch_size: int, cache_dir: Path
) -> Scores:
    """Score texts for a query, reusing scores saved on disk for the same inputs.

    Args:
        scorer: the cross-encoder.
        query: the (normalized) query.
        texts: the (normalized) candidate passages.
        batch_size: scoring batch size.
        cache_dir: folder for cached scores.

    Returns:
        One score per text.
    """
    path = cache_dir / "rerank" / f"{score_cache_key(scorer.name, query, texts)}.npy"
    if path.is_file():
        cached: Scores = np.load(path)
        return cached
    scores = scorer.score(query, texts, batch_size)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, scores)
    return scores


class RerankRetriever:
    """Takes the first stage's top candidates and reorders them by cross-encoder score."""

    def __init__(
        self,
        first_stage: Retriever,
        passages: list[Passage],
        scorer: Scorer,
        params: RerankConfig,
        norm: NormalizationConfig,
        cache_dir: Path,
    ) -> None:
        """Remember the first stage and the passage texts.

        Args:
            first_stage: the retriever that proposes candidates.
            passages: the corpus.
            scorer: the cross-encoder.
            params: candidate count and batch size.
            norm: normalization applied to the query and passages, as in the first stage.
            cache_dir: folder for cached scores.
        """
        self._first_stage = first_stage
        self._texts = {p.passage_id: p.text for p in passages}
        self._scorer = scorer
        self._params = params
        self._norm = norm
        self._cache_dir = cache_dir

    def search(self, query: str, k: int) -> list[Hit]:
        """Return up to `k` reranked hits, best first; ties keep first-stage order."""
        candidates = self._first_stage.search(query, self._params.candidates)
        if not candidates:
            return []
        texts = [normalize(self._texts[h.passage_id], self._norm) for h in candidates]
        scores = cached_scores(
            self._scorer,
            normalize(query, self._norm),
            texts,
            self._params.batch_size,
            self._cache_dir,
        )
        order = np.argsort(-scores, kind="stable")[:k]
        return [
            Hit(candidates[i].passage_id, float(scores[i]), rank)
            for rank, i in enumerate(order, start=1)
        ]
