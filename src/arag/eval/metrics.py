"""Ranking metrics with binary relevance.

Every function takes the ranked passage ids a system returned and the set of
relevant ids, and scores the top `k`.
"""

import math


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    """Share of the relevant passages found in the top k."""
    if not relevant:
        raise ValueError("recall is undefined without relevant passages")
    return len(set(ranked[:k]) & relevant) / len(relevant)


def hit_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    """1.0 if any relevant passage is in the top k, else 0.0."""
    return 1.0 if set(ranked[:k]) & relevant else 0.0


def reciprocal_rank_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    """1 / rank of the first relevant passage in the top k, or 0.0 if there is none."""
    for rank, pid in enumerate(ranked[:k], start=1):
        if pid in relevant:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    """Normalized discounted cumulative gain with gain 1 per relevant passage.

    DCG sums 1 / log2(rank + 1) over relevant passages in the top k; it is divided
    by the DCG of a perfect ranking, which puts all relevant passages first.
    """
    if not relevant:
        raise ValueError("nDCG is undefined without relevant passages")
    dcg = sum(
        1.0 / math.log2(rank + 1) for rank, pid in enumerate(ranked[:k], start=1) if pid in relevant
    )
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, min(len(relevant), k) + 1))
    return dcg / ideal


def first_relevant_rank(ranked: list[str], relevant: set[str]) -> int | None:
    """Return the 1-based rank of the first relevant passage, or None if none was found."""
    for rank, pid in enumerate(ranked, start=1):
        if pid in relevant:
            return rank
    return None


def query_metrics(ranked: list[str], relevant: set[str], ks: list[int]) -> dict[str, float]:
    """Return every metric at every k for one query, keyed like `recall@5`."""
    scores: dict[str, float] = {}
    for k in ks:
        scores[f"recall@{k}"] = recall_at_k(ranked, relevant, k)
        scores[f"hit@{k}"] = hit_at_k(ranked, relevant, k)
        scores[f"mrr@{k}"] = reciprocal_rank_at_k(ranked, relevant, k)
        scores[f"ndcg@{k}"] = ndcg_at_k(ranked, relevant, k)
    return scores
