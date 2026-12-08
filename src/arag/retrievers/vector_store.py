"""Vector indexes: rank stored vectors by inner product with a query vector.

Retrievers embed text; an index only ranks vectors: highest inner product first,
ties in corpus order (docs/decisions/003).
"""

from typing import Protocol

import numpy as np
import numpy.typing as npt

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
