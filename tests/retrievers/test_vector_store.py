import sys

import numpy as np
import pytest

from arag.config import QdrantConfig, VectorStoreConfig
from arag.retrievers.vector_store import NumpyIndex, build_index, top_k_from_backend


def _unit(rows: list[list[float]]) -> np.ndarray:
    vectors = np.array(rows, dtype=np.float32)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def test_numpy_index_ranks_by_inner_product() -> None:
    index = NumpyIndex(["a", "b", "c"], _unit([[1, 0], [0, 1], [1, 1]]))
    hits = index.search(_unit([[1, 0.1]])[0], k=2)
    assert [h.passage_id for h in hits] == ["a", "c"]
    assert [h.rank for h in hits] == [1, 2]
    assert hits[0].score == pytest.approx(float(_unit([[1, 0.1]])[0][0]))


def test_numpy_index_breaks_ties_by_corpus_order() -> None:
    index = NumpyIndex(["a", "b", "c"], _unit([[0, 1], [1, 0], [1, 0]]))
    hits = index.search(_unit([[1, 0]])[0], k=3)
    assert [h.passage_id for h in hits] == ["b", "c", "a"]


def test_numpy_index_rejects_misaligned_ids() -> None:
    with pytest.raises(ValueError, match="2 ids but 3 vectors"):
        NumpyIndex(["a", "b"], _unit([[1, 0], [0, 1], [1, 1]]))


def test_build_index_defaults_to_exact_numpy_search() -> None:
    store = VectorStoreConfig(backend="numpy")
    index = build_index(["a", "b"], _unit([[1, 0], [0, 1]]), store, "name")
    assert isinstance(index, NumpyIndex)


def test_build_index_rejects_qdrant_without_settings() -> None:
    store = VectorStoreConfig.model_construct(backend="qdrant", qdrant=None)
    with pytest.raises(ValueError, match="not configured"):
        build_index(["a"], _unit([[1, 0]]), store, "name")


def test_build_index_explains_a_missing_qdrant_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "arag.retrievers.qdrant_index", None)  # import fails
    qdrant = QdrantConfig(collection_prefix="t", upload_batch_size=1, timeout_s=1)
    store = VectorStoreConfig(backend="qdrant", qdrant=qdrant)
    with pytest.raises(ImportError, match="make install-qdrant"):
        build_index(["a"], _unit([[1, 0]]), store, "name")


class ReverseTieBackend:
    """A fake vector database: exact scores, but equal scores in reverse corpus order."""

    def __init__(self, vectors: np.ndarray, query: np.ndarray) -> None:
        self.scores = (vectors @ query).astype(np.float64)
        self.limits: list[int] = []

    def __call__(self, limit: int) -> list[tuple[int, float]]:
        self.limits.append(limit)
        order = sorted(range(len(self.scores)), key=lambda i: (-self.scores[i], -i))
        return [(i, float(self.scores[i])) for i in order[:limit]]


@pytest.mark.parametrize("seed", range(30))
def test_top_k_from_backend_matches_numpy_despite_backend_tie_order(seed: int) -> None:
    rng = np.random.default_rng(seed)
    vectors = rng.integers(0, 2, size=(25, 3)).astype(np.float32)  # many equal scores
    ids = [f"p{i}" for i in range(25)]
    query = rng.integers(0, 2, size=3).astype(np.float32)
    for k in (0, 1, 2, 5, 12, 25, 40):
        expected = NumpyIndex(ids, vectors).search(query, k)
        actual = top_k_from_backend(ids, k, ReverseTieBackend(vectors, query))
        assert actual == expected


def test_top_k_from_backend_widens_only_while_the_next_point_ties() -> None:
    vectors = np.array([[1.0], [0.5], [0.5], [0.5], [0.5], [0.1]], dtype=np.float32)
    backend = ReverseTieBackend(vectors, np.ones(1, dtype=np.float32))
    hits = top_k_from_backend([f"p{i}" for i in range(6)], 2, backend)
    assert [h.passage_id for h in hits] == ["p0", "p1"]
    assert backend.limits == [3, 6]  # 3rd point tied with the 2nd, so ask for more

    distinct = ReverseTieBackend(_unit([[1, 0], [1, 1], [0, 1]]), _unit([[1, 0]])[0])
    top_k_from_backend(["a", "b", "c"], 1, distinct)
    assert distinct.limits == [2]  # no tie: one query
