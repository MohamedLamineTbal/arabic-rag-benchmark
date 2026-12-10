from pathlib import Path

import numpy as np
import pytest

from arag.config import BM25Config, Config, DenseConfig, NormalizationConfig, SystemConfig
from arag.retrievers.base import Hit, top_k_hits
from arag.retrievers.bm25 import BM25Retriever
from arag.retrievers.dense import DenseRetriever, cached_encode, embedding_cache_key
from arag.retrievers.factory import build_retriever, shared_encoders, uses_dense
from arag.retrievers.hybrid import HybridRetriever, reciprocal_rank_fusion
from tests.retrievers.helpers import FakeEncoder, corpus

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
OFF = NormalizationConfig(
    alef=False,
    ta_marbuta=False,
    alef_maqsura=False,
    diacritics=False,
    tatweel=False,
    digits=False,
    lam_alef=False,
    prefixes=False,
)
BM25 = BM25Config(k1=1.5, b=0.75)
DENSE = DenseConfig(
    model="fake",
    revision="0" * 40,
    query_prefix="query: ",
    passage_prefix="passage: ",
    batch_size=8,
    device="cpu",
)


def _ids(hits: list[Hit]) -> list[str]:
    return [h.passage_id for h in hits]


def test_top_k_hits_breaks_ties_by_corpus_order() -> None:
    hits = top_k_hits(["a", "b", "c"], np.array([1.0, 2.0, 1.0]), k=3)
    assert _ids(hits) == ["b", "a", "c"]
    assert [h.rank for h in hits] == [1, 2, 3]


def test_bm25_finds_the_matching_passage() -> None:
    retriever = BM25Retriever(corpus(), BM25, ON)
    assert _ids(retriever.search("annual leave", 2))[0] == "p3"
    assert _ids(retriever.search("دفع الأجر", 2))[0] == "p2"


def test_bm25_returns_nothing_without_shared_terms() -> None:
    retriever = BM25Retriever(corpus(), BM25, ON)
    assert retriever.search("xyzzy", 5) == []
    assert retriever.search("؟!", 5) == []


def test_normalization_lets_spelling_variants_match() -> None:
    # The query writes the word without hamza: اجازة instead of إجازة.
    assert "p1" in _ids(BM25Retriever(corpus(), BM25, ON).search("اجازة", 4))
    assert "p1" not in _ids(BM25Retriever(corpus(), BM25, OFF).search("اجازة", 4))


def test_rrf_hand_calculated() -> None:
    first = [Hit("a", 9, 1), Hit("b", 8, 2)]
    second = [Hit("b", 0.9, 1), Hit("c", 0.8, 2)]
    fused = dict(reciprocal_rank_fusion([first, second], rrf_k=60))
    assert fused["a"] == pytest.approx(1 / 61)
    assert fused["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert fused["c"] == pytest.approx(1 / 62)
    assert [pid for pid, _ in reciprocal_rank_fusion([first, second], 60)] == ["b", "a", "c"]


def test_rrf_ties_are_sorted_by_id() -> None:
    fused = reciprocal_rank_fusion([[Hit("z", 1, 1)], [Hit("a", 1, 1)]], rrf_k=60)
    assert [pid for pid, _ in fused] == ["a", "z"]


def test_dense_ranks_by_similarity(tmp_path: Path) -> None:
    retriever = DenseRetriever(corpus(), FakeEncoder(), DENSE, ON, tmp_path)
    hits = retriever.search("customer personal data", 4)
    assert hits[0].passage_id == "p4"
    assert len(hits) == 4
    assert hits[0].score >= hits[1].score


def test_embeddings_are_cached(tmp_path: Path) -> None:
    encoder = FakeEncoder()
    first = cached_encode(encoder, ["a b", "c"], 8, tmp_path)
    second = cached_encode(encoder, ["a b", "c"], 8, tmp_path)
    assert encoder.calls == 1
    np.testing.assert_array_equal(first, second)
    cached_encode(encoder, ["a b", "changed"], 8, tmp_path)
    assert encoder.calls == 2


def test_cache_key_depends_on_model_and_every_text() -> None:
    base = embedding_cache_key("m", ["a", "b"])
    assert base != embedding_cache_key("other", ["a", "b"])
    assert base != embedding_cache_key("m", ["a", "c"])
    assert base != embedding_cache_key("m", ["ab"])


def test_hybrid_combines_members(tmp_path: Path) -> None:
    members = [
        BM25Retriever(corpus(), BM25, ON),
        DenseRetriever(corpus(), FakeEncoder(), DENSE, ON, tmp_path),
    ]
    hits = HybridRetriever(members, rrf_k=60, depth=10).search("annual leave", 3)
    assert hits[0].passage_id == "p3"
    assert [h.rank for h in hits] == [1, 2, 3]


@pytest.mark.parametrize("kind", ["bm25", "dense", "hybrid"])
def test_factory_builds_every_kind(tmp_config: Config, kind: str) -> None:
    system = SystemConfig.model_validate({"name": kind, "retriever": kind})
    retriever = build_retriever(system, corpus(), tmp_config, encoder=FakeEncoder())
    assert _ids(retriever.search("annual leave", 1)) == ["p3"]


@pytest.mark.parametrize(("kind", "dense"), [("bm25", False), ("dense", True), ("hybrid", True)])
def test_uses_dense(tmp_config: Config, kind: str, dense: bool) -> None:
    system = SystemConfig.model_validate({"name": kind, "retriever": kind})
    assert uses_dense(system, tmp_config) is dense


def test_no_encoder_is_loaded_for_bm25_only(tmp_config: Config) -> None:
    system = SystemConfig.model_validate({"name": "bm25", "retriever": "bm25"})
    assert shared_encoders([system], tmp_config) == {}
