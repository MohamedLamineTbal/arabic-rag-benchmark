import numpy as np
import pytest

from arag.retrievers.vector_store import NumpyIndex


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
