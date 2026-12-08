"""Where dense search runs: exact numpy search, or a Qdrant collection.

Both backends return the same ranking: highest inner product first, ties in corpus
order (docs/decisions/003 and 011). Retrievers embed text; an index only ranks vectors.
"""

from collections.abc import Callable
from typing import Protocol

import numpy as np
import numpy.typing as npt

from arag.config import VectorStoreConfig
from arag.retrievers.base import Hit, top_k_hits

Vectors = npt.NDArray[np.float32]


class VectorIndex(Protocol):
    """Ranks indexed vectors by inner product with a query vector."""

    def search(self, vector: Vectors, k: int) -> list[Hit]:
        """Return up to `k` hits, best first; ties keep corpus order."""
        ...


class NumpyIndex:
    """Exact inner-product search with one matrix product (docs/decisions/003)."""

    def __init__(self, ids: list[str], vectors: Vectors) -> None:
        """Index `vectors`, one row per id."""
        if len(ids) != len(vectors):
            raise ValueError(f"{len(ids)} ids but {len(vectors)} vectors")
        self._ids = ids
        self._vectors = vectors

    def search(self, vector: Vectors, k: int) -> list[Hit]:
        """Return the `k` rows with the highest inner product, best first."""
        scores = (self._vectors @ vector).astype(np.float64)
        return top_k_hits(self._ids, scores, k)


def top_k_from_backend(
    ids: list[str], k: int, query: Callable[[int], list[tuple[int, float]]]
) -> list[Hit]:
    """Return the `k` best hits from a backend, with ties broken in corpus order.

    A vector database returns its best `limit` points, but breaks equal scores in
    its own order. To match `top_k_hits`, this asks for one point more than `k`;
    while that extra point ties with the k-th, it asks for twice as many, so every
    point tied with the k-th is in hand. Then it sorts by score and corpus position.

    Args:
        ids: passage ids; position i is point i in the backend.
        k: how many hits to return.
        query: returns the backend's best `limit` (position, score) pairs, best first.

    Returns:
        Hits sorted by score, highest first; equal scores in corpus order.
    """
    total = len(ids)
    k = min(k, total)
    if k <= 0:
        return []
    limit = min(k + 1, total)
    points = query(limit)
    while len(points) == limit < total and points[-1][1] == points[k - 1][1]:
        limit = min(2 * limit, total)
        points = query(limit)
    ranked = sorted(points, key=lambda point: (-point[1], point[0]))[:k]
    return [Hit(ids[i], score, rank) for rank, (i, score) in enumerate(ranked, start=1)]


def build_index(
    ids: list[str], vectors: Vectors, store: VectorStoreConfig, name: str
) -> VectorIndex:
    """Return the index the config asks for, filled with `vectors`.

    Args:
        ids: passage ids, aligned with `vectors`.
        vectors: L2-normalized embeddings, one row per passage.
        store: which backend to use and where.
        name: identifies the vectors (model and texts); names the Qdrant collection.

    Returns:
        A ready-to-search index.
    """
    if store.backend == "numpy":
        return NumpyIndex(ids, vectors)
    if store.qdrant is None:  # the config validator already rejects this
        raise ValueError("vector_store.qdrant is not configured")
    try:
        from arag.retrievers.qdrant_index import QdrantIndex, open_client
    except ImportError as exc:
        raise ImportError(
            "vector_store.backend qdrant needs the 'qdrant' extra: run `make install-qdrant`"
        ) from exc

    params = store.qdrant
    collection = f"{params.collection_prefix}_{name}"
    return QdrantIndex(open_client(params), collection, ids, vectors, params.upload_batch_size)
