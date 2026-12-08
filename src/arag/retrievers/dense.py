"""Dense retrieval: multilingual sentence embeddings with exact cosine search.

The corpus has hundreds of passages, so exact search with numpy is instant and
gives the same ranking an exact FAISS index would (see docs/decisions/003).
"""

import hashlib
import logging
from pathlib import Path
from typing import Protocol

import numpy as np

from arag.config import DenseConfig, NormalizationConfig, VectorStoreConfig
from arag.normalize.rules import normalize
from arag.passages import Passage
from arag.retrievers.base import Hit
from arag.retrievers.vector_store import NumpyIndex, VectorIndex, Vectors, build_index

logger = logging.getLogger(__name__)


class Encoder(Protocol):
    """Turns texts into unit-length vectors."""

    name: str

    def encode(self, texts: list[str], batch_size: int) -> Vectors:
        """Return one L2-normalized row per text."""
        ...


class SentenceTransformerEncoder:
    """A sentence-transformers model, loaded when the encoder is created.

    Loading up front keeps model loading out of measured query latency. A copy
    already on disk is used without contacting the model hub.
    """

    def __init__(self, model: str, revision: str, device: str) -> None:
        """Load the model at a pinned revision, from the local cache when possible.

        Args:
            model: the model name on the Hugging Face hub.
            revision: the hub commit to load.
            device: e.g. "cpu".
        """
        from sentence_transformers import SentenceTransformer

        self.name = f"{model}@{revision}"  # part of the embedding cache key
        try:
            self._model = SentenceTransformer(
                model, revision=revision, device=device, local_files_only=True
            )
        except OSError:
            logger.info("Model %s is not cached; downloading it", self.name)
            self._model = SentenceTransformer(model, revision=revision, device=device)

    def encode(self, texts: list[str], batch_size: int) -> Vectors:
        """Embed texts with the model, normalized for cosine similarity."""
        vectors = self._model.encode(
            texts, batch_size=batch_size, normalize_embeddings=True, show_progress_bar=False
        )
        return np.asarray(vectors, dtype=np.float32)


def embedding_cache_key(model: str, texts: list[str]) -> str:
    """Return a key that changes whenever the model or any input text changes."""
    digest = hashlib.sha256(model.encode("utf-8"))
    for text in texts:
        digest.update(b"\x00" + text.encode("utf-8"))
    return digest.hexdigest()[:24]


def cached_encode(encoder: Encoder, texts: list[str], batch_size: int, cache_dir: Path) -> Vectors:
    """Encode texts, reusing vectors saved on disk for the same model and texts.

    Args:
        encoder: the embedding model.
        texts: the exact strings to embed (prefixes included).
        batch_size: encoding batch size.
        cache_dir: folder for cached embeddings.

    Returns:
        One vector per text.
    """
    path = cache_dir / "embeddings" / f"{embedding_cache_key(encoder.name, texts)}.npy"
    if path.is_file():
        logger.info("Using cached embeddings %s", path.name)
        cached: Vectors = np.load(path)
        return cached
    vectors = encoder.encode(texts, batch_size)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, vectors)
    return vectors


class DenseRetriever:
    """Exact inner-product search over normalized embeddings (cosine similarity).

    Ranking runs in numpy unless `store` selects another backend (docs/decisions/011).
    """

    def __init__(
        self,
        passages: list[Passage],
        encoder: Encoder,
        params: DenseConfig,
        norm: NormalizationConfig,
        cache_dir: Path,
        store: VectorStoreConfig | None = None,
    ) -> None:
        """Embed the passages, or load them from the cache, and index them.

        Args:
            passages: the corpus.
            encoder: the embedding model.
            params: prefixes and batch size.
            norm: normalization applied to passages and queries.
            cache_dir: folder for cached embeddings.
            store: where to index the vectors; None is exact numpy search.
        """
        self._encoder = encoder
        self._params = params
        self._norm = norm
        texts = [params.passage_prefix + normalize(p.text, norm) for p in passages]
        vectors = cached_encode(encoder, texts, params.batch_size, cache_dir)
        ids = [p.passage_id for p in passages]
        self._index: VectorIndex = (
            NumpyIndex(ids, vectors)
            if store is None
            else build_index(ids, vectors, store, embedding_cache_key(encoder.name, texts))
        )

    def search(self, query: str, k: int) -> list[Hit]:
        """Return the `k` passages closest to the query, best first."""
        text = self._params.query_prefix + normalize(query, self._norm)
        vector = self._encoder.encode([text], self._params.batch_size)[0]
        return self._index.search(vector, k)
