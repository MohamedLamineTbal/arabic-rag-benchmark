"""Small corpus and a fake embedding model for retriever tests."""

import hashlib

import numpy as np
import numpy.typing as npt

from arag.normalize.tokenize import tokenize
from arag.passages import Passage
from arag.retrievers.dense import Vectors

TEXTS = {
    "p1": "يحق للعامل الحصول على إجازة سنوية مدتها واحد وعشرون يوما",
    "p2": "يجب على صاحب العمل دفع الأجر في موعده",
    "p3": "Employees are entitled to annual leave of twenty one days",
    "p4": "The company protects customer personal data",
}


def corpus() -> list[Passage]:
    """Return four passages: two Arabic, two English."""
    return [
        Passage(
            passage_id=pid,
            doc_id="d",
            lang="en" if text.isascii() else "ar",
            page_start=1,
            page_end=1,
            text=text,
            flags=[],
        )
        for pid, text in TEXTS.items()
    ]


class FakeEncoder:
    """Hashes tokens into a small bag-of-words vector: similar words, similar vectors."""

    name = "fake-encoder"

    def __init__(self) -> None:
        self.calls = 0

    def encode(self, texts: list[str], batch_size: int) -> Vectors:
        self.calls += 1
        out = np.zeros((len(texts), 64), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in tokenize(text):
                bucket = int(hashlib.md5(token.encode()).hexdigest(), 16) % 64
                out[row, bucket] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms == 0, 1.0, norms)


class FakeScorer:
    """Scores a passage by how many query tokens it contains: a stand-in cross-encoder."""

    name = "fake-scorer"

    def __init__(self) -> None:
        self.calls = 0

    def score(self, query: str, texts: list[str], batch_size: int) -> npt.NDArray[np.float64]:
        self.calls += 1
        words = set(tokenize(query))
        return np.array([len(words & set(tokenize(t))) for t in texts], dtype=np.float64)
