"""Hybrid retrieval: reciprocal rank fusion (RRF) of several retrievers."""

from collections import defaultdict

from arag.retrievers.base import Hit, Retriever


def reciprocal_rank_fusion(rankings: list[list[Hit]], rrf_k: int) -> list[tuple[str, float]]:
    """Fuse rankings: each passage scores the sum of 1 / (rrf_k + rank) over the lists.

    Args:
        rankings: one ranked hit list per retriever.
        rrf_k: the RRF constant; larger values flatten the weight of top ranks.

    Returns:
        (passage_id, fused score) pairs, best first; ties sorted by passage id.
    """
    fused: dict[str, float] = defaultdict(float)
    for hits in rankings:
        for hit in hits:
            fused[hit.passage_id] += 1.0 / (rrf_k + hit.rank)
    return sorted(fused.items(), key=lambda item: (-item[1], item[0]))


class HybridRetriever:
    """Runs member retrievers to a fixed depth and fuses their rankings with RRF."""

    def __init__(self, members: list[Retriever], rrf_k: int, depth: int) -> None:
        """Remember the members.

        Args:
            members: the retrievers to fuse.
            rrf_k: the RRF constant.
            depth: how many hits to take from each member before fusing.
        """
        self._members = members
        self._rrf_k = rrf_k
        self._depth = depth

    def search(self, query: str, k: int) -> list[Hit]:
        """Return up to `k` fused hits, best first."""
        rankings = [m.search(query, self._depth) for m in self._members]
        fused = reciprocal_rank_fusion(rankings, self._rrf_k)[:k]
        return [Hit(pid, score, rank) for rank, (pid, score) in enumerate(fused, start=1)]
