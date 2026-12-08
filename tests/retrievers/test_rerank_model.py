from pathlib import Path

import pytest

from arag.config import load_config
from arag.retrievers.rerank import CrossEncoderScorer, RerankRetriever
from tests.conftest import DEFAULT_CONFIG
from tests.retrievers.helpers import corpus
from tests.retrievers.test_rerank import FixedRanking


@pytest.mark.slow
def test_real_cross_encoder_puts_the_answer_first(tmp_path: Path) -> None:
    """The configured multilingual cross-encoder lifts the answering passage to rank 1."""
    pytest.importorskip("sentence_transformers")
    cfg = load_config(DEFAULT_CONFIG)
    assert cfg.retrieval.rerank is not None
    params = cfg.retrieval.rerank.model_copy(update={"candidates": 4})
    scorer = CrossEncoderScorer(params)
    first = FixedRanking(["p4", "p2", "p3", "p1"])  # the answer (p1) comes last
    retriever = RerankRetriever(first, corpus(), scorer, params, cfg.normalization, tmp_path)
    hits = retriever.search("كم مدة الإجازة السنوية للعامل؟", 4)
    assert hits[0].passage_id in {"p1", "p3"}  # Arabic answer, or its English translation
