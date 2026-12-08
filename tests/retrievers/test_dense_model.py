from pathlib import Path

import pytest

from arag.config import load_config
from arag.retrievers.dense import DenseRetriever, SentenceTransformerEncoder
from tests.conftest import DEFAULT_CONFIG
from tests.retrievers.helpers import corpus


@pytest.mark.slow
def test_real_model_matches_across_languages(tmp_path: Path) -> None:
    """The configured multilingual model links an English question to Arabic text."""
    pytest.importorskip("sentence_transformers")
    cfg = load_config(DEFAULT_CONFIG)
    dense = cfg.retrieval.dense
    encoder = SentenceTransformerEncoder(dense.model, dense.revision, dense.device)
    retriever = DenseRetriever(corpus(), encoder, cfg.retrieval.dense, cfg.normalization, tmp_path)
    arabic_only = [p.passage_id for p in corpus() if p.lang == "ar"]
    top = retriever.search("When must the employer pay wages?", 4)
    assert next(h.passage_id for h in top if h.passage_id in arabic_only) == "p2"
