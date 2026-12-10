"""Regression net: ingestion and retrieval output on the fixture PDFs must not change silently."""

from pathlib import Path

import pytest

from arag.config import Config, load_config
from arag.ingest.pipeline import ingest_all
from arag.passages import Passage
from arag.retrievers.factory import build_retriever
from tests.conftest import default_config_dict, write_config
from tests.ingest.test_pipeline import install_fixture_documents
from tests.retrievers.helpers import FakeEncoder, FakeScorer
from tests.snapshot import assert_snapshot

QUERIES = [
    "كم مدة الإجازة السنوية؟",
    "مدة الاجازة السنويه",
    "فترة التجربة",
    "ساعات العمل في رمضان",
    "حماية البيانات الشخصية",
    "annual leave",
    "probation period extension",
    "net profit",
    "working hours per week",
    "personal data copy",
    "How long is the probation period?",
    "ما هي أرباح الشركة؟",
]
TOP_K = 5


@pytest.fixture(scope="module")
def ingested(tmp_path_factory: pytest.TempPathFactory) -> tuple[Config, list[Passage]]:
    folder: Path = tmp_path_factory.mktemp("snap")
    data = default_config_dict()
    data["chunking"].update({"target_words": 14, "overlap_words": 0})
    data["language"]["min_words"] = 3
    data["quality"]["reversed_min_matches"] = 2
    cfg = load_config(write_config(folder, data))
    install_fixture_documents(cfg)
    passages, _ = ingest_all(cfg)
    return cfg, passages


def test_ingestion_snapshot(ingested: tuple[Config, list[Passage]]) -> None:
    _, passages = ingested
    assert_snapshot("ingest_fixtures.json", [p.model_dump() for p in passages])


@pytest.mark.parametrize("system", ["bm25", "dense", "hybrid", "hybrid_rerank"])
def test_retrieval_snapshot(ingested: tuple[Config, list[Passage]], system: str) -> None:
    cfg, passages = ingested
    config = next(s for s in cfg.evaluation.systems if s.name == system)
    retriever = build_retriever(config, passages, cfg, FakeEncoder(), FakeScorer())
    ranked = {q: [h.passage_id for h in retriever.search(q, TOP_K)] for q in QUERIES}
    assert_snapshot(f"retrieval_{system}_fixtures.json", ranked)
