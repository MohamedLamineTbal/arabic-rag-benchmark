"""Ranking metrics with binary relevance.

Every function takes the ranked passage ids a system returned and the relevant
passages, and scores the top `k`. Relevance is either a set of ids, or a list of
groups: one group per labelled passage, holding every retrieved-unit id that counts
as finding it (used when labels written on one chunking are scored on another). A
group is found when any of its ids is retrieved; a set of ids is the special case of
one id per group.
"""

import math

Relevant = set[str] | list[set[str]]


def as_groups(relevant: Relevant) -> list[set[str]]:
    """Return relevance as one group per labelled passage."""
    if isinstance(relevant, set):
        return [{pid} for pid in sorted(relevant)]
    return relevant


def _found_at_ranks(ranked: list[str], groups: list[set[str]], k: int) -> list[int]:
    """Return, for each rank in the top k that finds a not-yet-found group, that rank."""
    found = [False] * len(groups)
    ranks = []
    for rank, pid in enumerate(ranked[:k], start=1):
        new = [i for i, g in enumerate(groups) if not found[i] and pid in g]
        for i in new:
            found[i] = True
        if new:
            ranks.append(rank)
    return ranks


def recall_at_k(ranked: list[str], relevant: Relevant, k: int) -> float:
    """Share of the relevant passages found in the top k."""
    groups = as_groups(relevant)
    if not groups:
        raise ValueError("recall is undefined without relevant passages")
    top = set(ranked[:k])
    return sum(1 for g in groups if g & top) / len(groups)


def hit_at_k(ranked: list[str], relevant: Relevant, k: int) -> float:
    """1.0 if any relevant passage is in the top k, else 0.0."""
    top = set(ranked[:k])
    return 1.0 if any(g & top for g in as_groups(relevant)) else 0.0


def reciprocal_rank_at_k(ranked: list[str], relevant: Relevant, k: int) -> float:
    """1 / rank of the first relevant passage in the top k, or 0.0 if there is none."""
    rank = first_relevant_rank(ranked[:k], relevant)
    return 0.0 if rank is None else 1.0 / rank


def ndcg_at_k(ranked: list[str], relevant: Relevant, k: int) -> float:
    """Normalized discounted cumulative gain with gain 1 per relevant passage.

    DCG sums 1 / log2(rank + 1) over the ranks in the top k that find a relevant
    passage not found higher up; it is divided by the DCG of a perfect ranking, which
    finds one relevant passage at each of the first ranks.
    """
    groups = as_groups(relevant)
    if not groups:
        raise ValueError("nDCG is undefined without relevant passages")
    dcg = sum(1.0 / math.log2(rank + 1) for rank in _found_at_ranks(ranked, groups, k))
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, min(len(groups), k) + 1))
    return dcg / ideal


def first_relevant_rank(ranked: list[str], relevant: Relevant) -> int | None:
    """Return the 1-based rank of the first relevant passage, or None if none was found."""
    wanted = set().union(*as_groups(relevant))
    for rank, pid in enumerate(ranked, start=1):
        if pid in wanted:
            return rank
    return None


def query_metrics(ranked: list[str], relevant: Relevant, ks: list[int]) -> dict[str, float]:
    """Return every metric at every k for one query, keyed like `recall@5`."""
    scores: dict[str, float] = {}
    for k in ks:
        scores[f"recall@{k}"] = recall_at_k(ranked, relevant, k)
        scores[f"hit@{k}"] = hit_at_k(ranked, relevant, k)
        scores[f"mrr@{k}"] = reciprocal_rank_at_k(ranked, relevant, k)
        scores[f"ndcg@{k}"] = ndcg_at_k(ranked, relevant, k)
    return scores
