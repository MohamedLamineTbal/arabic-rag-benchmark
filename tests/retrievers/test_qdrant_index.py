"""The Qdrant backend must rank exactly as the numpy exact search does."""

import logging
import os
from pathlib import Path

import numpy as np
import pytest

from arag.config import Config, QdrantConfig, VectorStoreConfig
from arag.passages import Passage
from arag.retrievers.dense import DenseRetriever
from arag.retrievers.factory import build_retriever
from arag.retrievers.vector_store import NumpyIndex, Vectors, build_index
from tests.retrievers.helpers import FakeEncoder, FakeScorer, corpus
from tests.retrievers.test_retrievers import DENSE, ON
from tests.test_snapshots import QUERIES as FIXTURE_QUERIES
from tests.test_snapshots import ingested  # noqa: F401  (pytest fixture)

pytest.importorskip("qdrant_client")

from qdrant_client import QdrantClient

from arag.retrievers.qdrant_index import QdrantIndex, open_client

QUERIES = [
    "كم مدة الإجازة السنوية؟",
    "مدة الاجازة السنويه",
    "دفع الأجر",
    "annual leave",
    "customer personal data",
    "xyzzy",
]


def _qdrant(**changes: object) -> QdrantConfig:
    values: dict[str, object] = {
        "collection_prefix": "test",
        "upload_batch_size": 3,
        "timeout_s": 10,
    }
    values.update(changes)
    return QdrantConfig.model_validate(values)


def _store(**changes: object) -> VectorStoreConfig:
    return VectorStoreConfig(backend="qdrant", qdrant=_qdrant(**changes))


def _same_hits(numpy_index: NumpyIndex, qdrant_index: QdrantIndex, query: Vectors, k: int) -> None:
    expected = numpy_index.search(query, k)
    actual = qdrant_index.search(query, k)
    assert [(h.passage_id, h.rank) for h in actual] == [(h.passage_id, h.rank) for h in expected]
    assert [h.score for h in actual] == pytest.approx([h.score for h in expected], abs=1e-5)


def _memory_index(name: str, ids: list[str], vectors: Vectors) -> QdrantIndex:
    return QdrantIndex(QdrantClient(location=":memory:"), name, ids, vectors, 4)


@pytest.mark.parametrize("seed", range(20))
def test_matches_numpy_on_random_unit_vectors(seed: int) -> None:
    rng = np.random.default_rng(seed)
    vectors = rng.normal(size=(40, 8)).astype(np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    ids = [f"p{i}" for i in range(40)]
    qdrant_index = _memory_index("random", ids, vectors)
    numpy_index = NumpyIndex(ids, vectors)
    for query in vectors[:5]:
        for k in (1, 5, 10, 40, 100):
            _same_hits(numpy_index, qdrant_index, query, k)


@pytest.mark.parametrize("seed", range(20))
def test_breaks_ties_in_corpus_order_like_numpy(seed: int) -> None:
    # Small integer vectors: many exactly equal scores, also across the k-th place.
    rng = np.random.default_rng(seed)
    vectors = rng.integers(0, 2, size=(30, 3)).astype(np.float32)
    ids = [f"p{i}" for i in range(30)]
    qdrant_index = _memory_index("ties", ids, vectors)
    numpy_index = NumpyIndex(ids, vectors)
    for query in rng.integers(0, 2, size=(4, 3)).astype(np.float32):
        for k in (1, 2, 3, 7, 15, 30):
            _same_hits(numpy_index, qdrant_index, query, k)


def test_all_points_tied_returns_corpus_order() -> None:
    vectors = np.ones((9, 2), dtype=np.float32)
    ids = [f"p{i}" for i in range(9)]
    hits = _memory_index("flat", ids, vectors).search(np.ones(2, dtype=np.float32), 4)
    assert [h.passage_id for h in hits] == ["p0", "p1", "p2", "p3"]


def test_empty_result_for_k_zero() -> None:
    vectors = np.eye(2, dtype=np.float32)
    assert _memory_index("zero", ["a", "b"], vectors).search(vectors[0], 0) == []


def test_rejects_misaligned_ids() -> None:
    with pytest.raises(ValueError, match="1 ids but 2 vectors"):
        _memory_index("bad", ["a"], np.eye(2, dtype=np.float32))


def test_dense_retriever_rankings_match_numpy(tmp_path: Path) -> None:
    exact = DenseRetriever(corpus(), FakeEncoder(), DENSE, ON, tmp_path)
    qdrant = DenseRetriever(corpus(), FakeEncoder(), DENSE, ON, tmp_path, _store())
    for query in QUERIES:
        for k in (1, 2, 4, 10):
            expected = exact.search(query, k)
            actual = qdrant.search(query, k)
            assert [h.passage_id for h in actual] == [h.passage_id for h in expected]
            assert [h.score for h in actual] == pytest.approx([h.score for h in expected])


def test_dense_retriever_reuses_the_embedding_cache(tmp_path: Path) -> None:
    encoder = FakeEncoder()
    DenseRetriever(corpus(), encoder, DENSE, ON, tmp_path)
    calls = encoder.calls
    DenseRetriever(corpus(), encoder, DENSE, ON, tmp_path, _store())
    assert encoder.calls == calls  # passages came from the cache, not the model


def test_on_disk_collection_is_reused_and_rebuilt_when_vectors_change(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    store = _store(path=tmp_path / "qdrant")
    vectors = np.eye(3, dtype=np.float32)
    caplog.set_level(logging.INFO, logger="arag.retrievers.qdrant_index")
    build_index(["a", "b", "c"], vectors, store, "k1")
    build_index(["a", "b", "c"], vectors, store, "k1")
    assert sum("Creating" in m for m in caplog.messages) == 1
    assert sum("Reusing" in m for m in caplog.messages) == 1
    # A collection with the right name but the wrong size is rebuilt, not trusted.
    caplog.clear()
    index = build_index(["a", "b"], vectors[:2, :2], store, "k1")
    assert any("Creating" in m for m in caplog.messages)
    assert [h.passage_id for h in index.search(vectors[1, :2], 1)] == ["b"]


def test_open_client_is_shared_per_location(tmp_path: Path) -> None:
    on_disk = _qdrant(path=tmp_path / "q")
    assert open_client(on_disk) is open_client(on_disk)
    assert open_client(_qdrant()) is not open_client(on_disk)


def test_factory_selects_qdrant_from_the_config(tmp_config: Config) -> None:
    retrieval = tmp_config.retrieval.model_copy(update={"vector_store": _store()})
    cfg = tmp_config.model_copy(update={"retrieval": retrieval})
    passages: list[Passage] = corpus()
    for system in cfg.evaluation.systems:
        if system.retriever not in {"dense", "hybrid"}:
            continue
        numpy_retriever = build_retriever(system, passages, tmp_config, FakeEncoder())
        qdrant_retriever = build_retriever(system, passages, cfg, FakeEncoder())
        for query in QUERIES:
            expected = [h.passage_id for h in numpy_retriever.search(query, 4)]
            assert [h.passage_id for h in qdrant_retriever.search(query, 4)] == expected


@pytest.mark.parametrize("system", ["dense", "hybrid", "hybrid_rerank"])
def test_fixture_pdf_rankings_match_numpy(
    ingested: tuple[Config, list[Passage]],  # noqa: F811
    system: str,
) -> None:
    cfg, passages = ingested
    retrieval = cfg.retrieval.model_copy(update={"vector_store": _store()})
    qdrant_cfg = cfg.model_copy(update={"retrieval": retrieval})
    config = next(s for s in cfg.evaluation.systems if s.name == system)
    exact = build_retriever(config, passages, cfg, FakeEncoder(), FakeScorer())
    qdrant = build_retriever(config, passages, qdrant_cfg, FakeEncoder(), FakeScorer())
    for query in FIXTURE_QUERIES:
        expected = exact.search(query, cfg.retrieval.top_k)
        actual = qdrant.search(query, cfg.retrieval.top_k)
        assert [h.passage_id for h in actual] == [h.passage_id for h in expected]
        assert [h.score for h in actual] == pytest.approx([h.score for h in expected])


@pytest.mark.slow
def test_matches_numpy_on_a_qdrant_server(tmp_path: Path) -> None:
    """Needs a running server: ARAG_QDRANT_URL=http://localhost:6333 uv run pytest -m slow."""
    url = os.environ.get("ARAG_QDRANT_URL")
    if not url:
        pytest.skip("ARAG_QDRANT_URL is not set")
    store = _store(url=url)
    exact = DenseRetriever(corpus(), FakeEncoder(), DENSE, ON, tmp_path)
    server = DenseRetriever(corpus(), FakeEncoder(), DENSE, ON, tmp_path, store)
    for query in QUERIES:
        expected = [h.passage_id for h in exact.search(query, 4)]
        assert [h.passage_id for h in server.search(query, 4)] == expected
