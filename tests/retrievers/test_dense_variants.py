from pathlib import Path

import pytest

from arag.config import Config, DenseConfig, SystemConfig, load_config
from arag.retrievers import factory
from arag.retrievers.dense import Encoder
from arag.retrievers.factory import build_retriever, model_key, shared_encoders
from tests.conftest import PROJECT_ROOT, default_config_dict, write_config
from tests.retrievers.helpers import FakeEncoder, corpus

BGE = {
    "model": "BAAI/bge-m3",
    "revision": "1" * 40,
    "query_prefix": "",
    "passage_prefix": "",
    "batch_size": 8,
    "device": "cpu",
}


def config_with_variant(tmp_path: Path) -> Config:
    data = default_config_dict()
    data["retrieval"]["dense_variants"] = {"bge": BGE}
    data["evaluation"]["systems"] += [
        {"name": "dense_bge", "retriever": "dense", "dense_model": "bge"},
        {"name": "hybrid_bge", "retriever": "hybrid", "dense_model": "bge"},
    ]
    return load_config(write_config(tmp_path, data))


class NamedFake(FakeEncoder):
    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name


def test_dense_for_picks_the_system_model(tmp_path: Path) -> None:
    cfg = config_with_variant(tmp_path)
    by_name = {s.name: s for s in cfg.evaluation.systems}
    assert cfg.dense_for(by_name["dense"]).model == "intfloat/multilingual-e5-small"
    assert cfg.dense_for(by_name["dense_bge"]).model == "BAAI/bge-m3"
    assert cfg.dense_for(by_name["hybrid_bge"]).revision == "1" * 40


def test_unknown_dense_model_is_rejected(tmp_path: Path) -> None:
    data = default_config_dict()
    data["evaluation"]["systems"].append({"name": "x", "retriever": "dense", "dense_model": "nope"})
    with pytest.raises(ValueError, match="dense_variants"):
        load_config(write_config(tmp_path, data))


def test_each_model_is_loaded_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = config_with_variant(tmp_path)
    loaded: list[str] = []

    def fake_load(params: DenseConfig) -> Encoder:
        loaded.append(params.model)
        return NamedFake(model_key(params))

    monkeypatch.setattr(factory, "load_encoder", fake_load)
    encoders = shared_encoders(cfg.evaluation.systems, cfg)
    assert sorted(loaded) == ["BAAI/bge-m3", "intfloat/multilingual-e5-small"]
    assert set(encoders) == {model_key(cfg.retrieval.dense), model_key(BGE_CONFIG)}


BGE_CONFIG = DenseConfig.model_validate(BGE)


def test_systems_use_their_own_model(tmp_path: Path) -> None:
    cfg = config_with_variant(tmp_path)
    e5 = NamedFake(model_key(cfg.retrieval.dense))
    bge = NamedFake(model_key(BGE_CONFIG))
    encoders = {e5.name: e5, bge.name: bge}
    by_name = {s.name: s for s in cfg.evaluation.systems}
    build_retriever(by_name["dense"], corpus(), cfg, encoders)
    assert (e5.calls, bge.calls) == (1, 0)
    build_retriever(by_name["hybrid_bge"], corpus(), cfg, encoders)
    assert (e5.calls, bge.calls) == (1, 1)


def test_embedding_models_config_is_valid() -> None:
    cfg = load_config(PROJECT_ROOT / "configs" / "embedding_models.yaml")
    models = {cfg.dense_for(s).model for s in cfg.evaluation.systems if s.retriever != "bm25"}
    assert models == {"intfloat/multilingual-e5-small", "BAAI/bge-m3"}


def test_bm25_needs_no_encoder(tmp_config: Config) -> None:
    assert shared_encoders([SystemConfig(name="b", retriever="bm25")], tmp_config) == {}
