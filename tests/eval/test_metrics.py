"""Metrics checked against small examples worked out by hand."""

import math

import pytest

from arag.eval.metrics import (
    first_relevant_rank,
    hit_at_k,
    ndcg_at_k,
    query_metrics,
    recall_at_k,
    reciprocal_rank_at_k,
)

# Ranking used below: relevant passages are "b" (rank 2) and "e" (rank 5).
RANKED = ["a", "b", "c", "d", "e", "f"]
RELEVANT = {"b", "e"}


def test_recall_by_hand() -> None:
    assert recall_at_k(RANKED, RELEVANT, 1) == 0.0  # nothing in top 1
    assert recall_at_k(RANKED, RELEVANT, 2) == 0.5  # b found: 1 of 2
    assert recall_at_k(RANKED, RELEVANT, 5) == 1.0  # b and e found


def test_recall_counts_relevant_never_retrieved() -> None:
    assert recall_at_k(["a"], {"a", "z"}, 10) == 0.5


def test_hit_by_hand() -> None:
    assert hit_at_k(RANKED, RELEVANT, 1) == 0.0
    assert hit_at_k(RANKED, RELEVANT, 2) == 1.0


def test_reciprocal_rank_by_hand() -> None:
    assert reciprocal_rank_at_k(RANKED, RELEVANT, 10) == 0.5  # first relevant at rank 2
    assert reciprocal_rank_at_k(RANKED, RELEVANT, 1) == 0.0  # cut off before rank 2
    assert reciprocal_rank_at_k(["x", "y", "b"], RELEVANT, 3) == pytest.approx(1 / 3)


def test_ndcg_by_hand() -> None:
    # DCG@5 = 1/log2(3) + 1/log2(6)   (relevant at ranks 2 and 5)
    # IDCG@5 = 1/log2(2) + 1/log2(3)  (both relevant at ranks 1 and 2)
    dcg = 1 / math.log2(3) + 1 / math.log2(6)
    idcg = 1 + 1 / math.log2(3)
    assert ndcg_at_k(RANKED, RELEVANT, 5) == pytest.approx(dcg / idcg)  # 1.01778 / 1.63093
    assert ndcg_at_k(RANKED, RELEVANT, 5) == pytest.approx(0.62405, abs=1e-5)


def test_ndcg_perfect_and_empty() -> None:
    assert ndcg_at_k(["b", "e", "a"], RELEVANT, 3) == pytest.approx(1.0)
    assert ndcg_at_k(["x", "y"], RELEVANT, 2) == 0.0


def test_ndcg_ideal_is_capped_at_k() -> None:
    # Three relevant passages but k=1: a relevant passage at rank 1 is perfect.
    assert ndcg_at_k(["a"], {"a", "b", "c"}, 1) == pytest.approx(1.0)


def test_empty_ranking_scores_zero() -> None:
    assert recall_at_k([], RELEVANT, 5) == 0.0
    assert reciprocal_rank_at_k([], RELEVANT, 5) == 0.0


@pytest.mark.parametrize("metric", [recall_at_k, ndcg_at_k])
def test_undefined_without_relevant(metric: object) -> None:
    assert callable(metric)
    with pytest.raises(ValueError, match="undefined"):
        metric(RANKED, set(), 5)


def test_first_relevant_rank() -> None:
    assert first_relevant_rank(RANKED, RELEVANT) == 2
    assert first_relevant_rank(RANKED, {"z"}) is None


def test_query_metrics_keys() -> None:
    scores = query_metrics(RANKED, RELEVANT, [1, 5])
    assert set(scores) == {f"{m}@{k}" for m in ("recall", "hit", "mrr", "ndcg") for k in (1, 5)}
    assert scores["mrr@5"] == 0.5


def test_grouped_relevance_hand_calculated() -> None:
    # Labelled passage 1 is found by b or x, passage 2 by d, passage 3 by nothing.
    ranked = ["a", "b", "c", "d"]
    groups = [{"b", "x"}, {"d"}, {"y"}]
    assert recall_at_k(ranked, groups, 4) == pytest.approx(2 / 3)
    assert hit_at_k(ranked, groups, 1) == 0.0
    assert reciprocal_rank_at_k(ranked, groups, 4) == pytest.approx(0.5)
    # DCG = 1/log2(3) + 1/log2(5) = 0.63093 + 0.43068 = 1.06161
    # ideal = 1 + 1/log2(3) + 1/log2(4) = 1 + 0.63093 + 0.5 = 2.13093
    assert ndcg_at_k(ranked, groups, 4) == pytest.approx(1.06161 / 2.13093, abs=1e-5)
    assert first_relevant_rank(ranked, groups) == 2


def test_one_passage_finding_two_labels_counts_once_per_rank() -> None:
    groups = [{"a"}, {"a", "b"}]
    assert recall_at_k(["a"], groups, 1) == 1.0
    assert ndcg_at_k(["a", "b"], groups, 2) == pytest.approx(1 / (1 + 1 / math.log2(3)))


def test_sets_and_singleton_groups_score_the_same() -> None:
    ranked = ["c", "a", "z", "b"]
    assert query_metrics(ranked, {"a", "b"}, [1, 3]) == query_metrics(
        ranked, [{"a"}, {"b"}], [1, 3]
    )
