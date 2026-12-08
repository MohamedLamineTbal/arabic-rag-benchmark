"""The interface every retriever implements."""

from dataclasses import dataclass
from typing import Protocol

import numpy as np
import numpy.typing as npt


@dataclass(frozen=True)
class Hit:
    """One retrieved passage: its id, score and 1-based rank."""

    passage_id: str
    score: float
    rank: int


class Retriever(Protocol):
    """Anything that returns the top passages for a query."""

    def search(self, query: str, k: int) -> list[Hit]:
        """Return up to `k` hits, best first."""
        ...


def top_k_hits(ids: list[str], scores: npt.NDArray[np.float64], k: int) -> list[Hit]:
    """Return the `k` best-scoring ids as hits; ties keep corpus order.

    Args:
        ids: passage ids, aligned with `scores`.
        scores: one score per passage.
        k: how many hits to return.

    Returns:
        Hits sorted by score, highest first.
    """
    order = np.argsort(-scores, kind="stable")[:k]
    return [Hit(ids[i], float(scores[i]), rank) for rank, i in enumerate(order, start=1)]
