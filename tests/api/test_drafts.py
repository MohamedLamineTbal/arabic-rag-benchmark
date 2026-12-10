"""Configs saved from the Experiment Lab: experiment settings change, data never does."""

from pathlib import Path
from typing import Any

import pytest
import yaml

from arag.api.drafts import apply_draft, describe_detail, labels_chunking, render_yaml
from arag.api.schemas import ConfigDraft
from arag.api.service import (
    ConfigRegistry,
    ConflictError,
    EvaluationJobs,
    NotFoundError,
    ingest_missing,
)
from arag.config import ChunkingConfig, Config, SystemConfig, load_config
from arag.ingest.pipeline import passages_path
from tests.api.helpers import fake_runner, make_project

SMALL = ChunkingConfig(
    strategy="sentences", target_words=50, overlap_words=10, max_sentence_words=400
)


@pytest.fixture
def served(tmp_path: Path) -> Path:
    return make_project(tmp_path)


def _raw(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data


def test_detail_lists_what_the_lab_can_change(served: Path) -> None:
    cfg = load_config(served)
    detail = describe_detail("test", served.read_text(encoding="utf-8"), cfg)
    assert detail.chunking == cfg.chunking and detail.labels.min_overlap is None
    assert detail.labels.chunking == cfg.chunking.tag()
    assert detail.dense_models[0].key == "default"
    assert detail.rerank is not None and detail.top_k == cfg.retrieval.top_k


def test_draft_keeps_paths_and_changes_only_the_chosen_settings(served: Path) -> None:
    base = load_config(served)
    draft = ConfigDraft(
        name="lab",
        systems=[SystemConfig(name="bm25", retriever="bm25")],
        baseline="bm25",
        rerank_candidates=50,
    )
    data = apply_draft(_raw(served), base, draft)
    assert data["paths"] == _raw(served)["paths"]
    assert list(data) == list(_raw(served))  # sections keep the base file's order
    assert data["evaluation"]["systems"] == [{"name": "bm25", "retriever": "bm25"}]
    assert data["app"]["search_system"] == "bm25"
    assert data["retrieval"]["rerank"]["candidates"] == 50
    Config.model_validate(data)


def test_new_chunking_maps_labels_with_the_overlap_the_person_chose(served: Path) -> None:
    base = load_config(served)
    with pytest.raises(ValueError, match="labels_min_overlap"):
        apply_draft(_raw(served), base, ConfigDraft(name="lab", chunking=SMALL))
    data = apply_draft(
        _raw(served), base, ConfigDraft(name="lab", chunking=SMALL, labels_min_overlap=0.6)
    )
    assert data["evaluation"]["labels"] == {
        "chunking": base.chunking.model_dump(),
        "min_overlap": 0.6,
    }
    mapped = Config.model_validate(data)
    assert labels_chunking(mapped) == base.chunking


def test_going_back_to_the_labels_chunking_drops_the_mapping(served: Path) -> None:
    base = load_config(served)
    mapped = apply_draft(
        _raw(served), base, ConfigDraft(name="a", chunking=SMALL, labels_min_overlap=0.5)
    )
    back = apply_draft(
        mapped, Config.model_validate(mapped), ConfigDraft(name="b", chunking=base.chunking)
    )
    assert "labels" not in back["evaluation"]


def test_render_yaml_says_where_the_config_came_from() -> None:
    text = render_yaml({"seed": 1}, "default", "smaller chunks\nfor #8")
    assert text.startswith(
        "# Saved from the Experiment Lab, based on default.yaml.\n# smaller chunks\n# for #8\n"
    )
    assert yaml.safe_load(text) == {"seed": 1}


def test_registry_saves_a_new_valid_config_and_never_overwrites(served: Path) -> None:
    registry = ConfigRegistry(served)
    before = served.read_text(encoding="utf-8")
    saved = registry.save(
        ConfigDraft(
            name="lab", systems=[SystemConfig(name="bm25", retriever="bm25")], baseline="bm25"
        )
    )
    assert saved.base == "test" and saved.info.valid
    assert registry.names() == ["lab", "test"]
    assert served.read_text(encoding="utf-8") == before
    with pytest.raises(ConflictError):
        registry.save(ConfigDraft(name="lab"))
    with pytest.raises(ConflictError):
        registry.save(ConfigDraft(name="test"))
    with pytest.raises(NotFoundError):
        registry.save(ConfigDraft(name="other", base="missing"))
    with pytest.raises(ValueError):
        registry.save(ConfigDraft(name="bad", baseline="missing"))
    assert registry.names() == ["lab", "test"]


def test_registry_detail(served: Path) -> None:
    assert ConfigRegistry(served).detail("test").name == "test"


def test_job_ingests_missing_passages_first(served: Path) -> None:
    registry = ConfigRegistry(served)
    registry.save(ConfigDraft(name="small", chunking=SMALL, labels_min_overlap=0.5))
    stages: list[str] = []
    jobs: EvaluationJobs

    def ingester(cfg: Config) -> None:
        stages.append(jobs.list_all()[0].stage)
        # the test corpus has no PDFs: reuse the labelled passages as this chunking's
        source = passages_path(cfg.model_copy(update={"chunking": labels_chunking(cfg)}))
        passages_path(cfg).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")

    jobs = EvaluationJobs(registry, fake_runner(), ingester)
    job = jobs.wait(jobs.start("small", "lab").job_id, timeout=60)
    assert stages == ["ingesting"]
    assert job.status == "succeeded" and job.stage == "finished", job.error


def test_job_skips_ingestion_when_passages_exist(served: Path) -> None:
    calls: list[Config] = []
    jobs = EvaluationJobs(ConfigRegistry(served), fake_runner(), calls.append)
    job = jobs.wait(jobs.start(None, "lab").job_id, timeout=60)
    assert job.status == "succeeded" and calls == []


def test_ingest_missing_reports_missing_pdfs(served: Path) -> None:
    cfg = load_config(served).model_copy(update={"chunking": SMALL})
    with pytest.raises(FileNotFoundError):
        ingest_missing(cfg)  # the documents CSV of the test project lists no PDFs here
