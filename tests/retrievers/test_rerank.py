from pathlib import Path

import pytest

from arag.config import Config, NormalizationConfig, RerankConfig, SystemConfig, load_config
from arag.retrievers.base import Hit
from arag.retrievers.factory import (
    build_retriever,
    needs_model_extra,
    uses_dense,
    uses_rerank,
)
from arag.retrievers.rerank import RerankRetriever, cached_scores, score_cache_key
from tests.conftest import default_config_dict, write_config
from tests.retrievers.helpers import FakeEncoder, FakeScorer, corpus

ON = NormalizationConfig(
    alef=True,
    ta_marbuta=True,
    alef_maqsura=True,
    diacritics=True,
    tatweel=True,
    digits=True,
    lam_alef=False,
    prefixes=False,
)
PARAMS = RerankConfig(
    model="fake",
    revision="0" * 40,
    first_stage="bm25",
    candidates=3,
    max_length=128,
    batch_size=4,
    device="cpu",
)


class FixedRanking:
    """A first stage that always returns the same ranking."""

    def __init__(self, ids: list[str]) -> None:
        self.ids = ids
        self.asked: list[int] = []

    def search(self, query: str, k: int) -> list[Hit]:
        self.asked.append(k)
        return [Hit(pid, 1.0 / rank, rank) for rank, pid in enumerate(self.ids[:k], start=1)]


def test_reranks_only_first_stage_candidates(tmp_path: Path) -> None:
    first = FixedRanking(["p4", "p2", "p1", "p3"])
    retriever = RerankRetriever(first, corpus(), FakeScorer(), PARAMS, ON, tmp_path)
    hits = retriever.search("annual leave twenty one days", 10)
    assert first.asked == [3]  # asks for `candidates`, not k
    assert [h.passage_id for h in hits] == ["p4", "p2", "p1"]  # p3 matches best but was cut
    assert [h.rank for h in hits] == [1, 2, 3]


def test_reorders_by_score_and_keeps_first_stage_order_on_ties(tmp_path: Path) -> None:
    first = FixedRanking(["p4", "p2", "p3", "p1"])
    params = PARAMS.model_copy(update={"candidates": 4})
    retriever = RerankRetriever(first, corpus(), FakeScorer(), params, ON, tmp_path)
    hits = retriever.search("annual leave twenty one days", 2)
    assert [h.passage_id for h in hits] == ["p3", "p4"]  # p3 scores highest; p4 before p2 (tie)


def test_empty_first_stage_returns_nothing(tmp_path: Path) -> None:
    retriever = RerankRetriever(FixedRanking([]), corpus(), FakeScorer(), PARAMS, ON, tmp_path)
    assert retriever.search("anything", 5) == []


def test_scores_are_cached_on_disk(tmp_path: Path) -> None:
    scorer = FakeScorer()
    first = cached_scores(scorer, "q", ["a q", "b"], 4, tmp_path)
    second = cached_scores(scorer, "q", ["a q", "b"], 4, tmp_path)
    assert scorer.calls == 1
    assert list(first) == list(second) == [1.0, 0.0]


def test_cache_key_changes_with_model_query_and_texts() -> None:
    base = score_cache_key("m@1", "q", ["a", "b"])
    assert base != score_cache_key("m@2", "q", ["a", "b"])
    assert base != score_cache_key("m@1", "q2", ["a", "b"])
    assert base != score_cache_key("m@1", "q", ["a", "c"])
    assert base != score_cache_key("m@1", "q", ["b", "a"])


def test_factory_builds_reranker_over_hybrid(tmp_config: Config) -> None:
    system = SystemConfig(name="r", retriever="rerank")
    retriever = build_retriever(system, corpus(), tmp_config, FakeEncoder(), FakeScorer())
    hits = retriever.search("annual leave twenty one days", 2)
    assert hits[0].passage_id == "p3"
    assert uses_dense(system, tmp_config)
    assert uses_rerank(system)
    assert needs_model_extra(system, tmp_config)


def test_bm25_first_stage_needs_no_embeddings(tmp_path: Path) -> None:
    data = default_config_dict()
    data["retrieval"]["rerank"]["first_stage"] = "bm25"
    cfg = load_config(write_config(tmp_path, data))
    system = SystemConfig(name="r", retriever="rerank")
    assert not uses_dense(system, cfg)
    assert needs_model_extra(system, cfg)


def test_rerank_system_needs_rerank_settings(tmp_path: Path) -> None:
    data = default_config_dict()
    del data["retrieval"]["rerank"]
    with pytest.raises(ValueError, match="rerank is missing"):
        load_config(write_config(tmp_path, data))


def test_candidates_must_cover_the_largest_k(tmp_path: Path) -> None:
    data = default_config_dict()
    data["retrieval"]["rerank"]["candidates"] = 5
    with pytest.raises(ValueError, match="candidates"):
        load_config(write_config(tmp_path, data))
