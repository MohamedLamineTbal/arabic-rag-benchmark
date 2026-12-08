"""BM25 lexical retrieval over normalized tokens."""

import numpy as np
from rank_bm25 import BM25Okapi

from arag.config import BM25Config, NormalizationConfig
from arag.normalize.rules import normalize
from arag.normalize.tokenize import tokenize
from arag.passages import Passage
from arag.retrievers.base import Hit, top_k_hits


class BM25Retriever:
    """Okapi BM25. Queries and passages get the same normalization."""

    def __init__(
        self, passages: list[Passage], params: BM25Config, norm: NormalizationConfig
    ) -> None:
        """Index the passages.

        Args:
            passages: the corpus.
            params: k1 and b.
            norm: normalization applied to passages and queries.
        """
        self._ids = [p.passage_id for p in passages]
        self._norm = norm
        corpus = [tokenize(normalize(p.text, norm)) for p in passages]
        self._index = BM25Okapi(corpus, k1=params.k1, b=params.b)

    def search(self, query: str, k: int) -> list[Hit]:
        """Return up to `k` passages sharing at least one term with the query, best first."""
        tokens = tokenize(normalize(query, self._norm))
        if not tokens:
            return []
        scores = np.asarray(self._index.get_scores(tokens), dtype=np.float64)
        hits = top_k_hits(self._ids, scores, k)
        return [h for h in hits if h.score > 0]
