"""Collections and questions through the API's service layer (no `api` extra needed)."""

import io
import json
import os
from pathlib import Path

import pytest
import yaml

from arag.api.schemas import QuestionCreate
from arag.api.service import (
    ConfigRegistry,
    ConflictError,
    DatasetService,
    NotFoundError,
    QuestionProblemsError,
    add_question,
    config_documents,
    config_pages,
    config_passages,
    config_pdf,
    config_question_target,
    read_questions,
)
from arag.config import load_config
from arag.datasets import collection_config
from arag.ingest.pipeline import ingest_all, passages_path
from tests.api.helpers import add_benchmark_documents, make_project
from tests.test_datasets import pdf_bytes, upload


@pytest.fixture
def served(tmp_path: Path) -> Path:
    path = make_project(tmp_path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["quality"]["reversed_min_matches"] = 2  # fixture pages are a few lines long
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


@pytest.fixture
def service(served: Path) -> DatasetService:
    registry = ConfigRegistry(served)
    return DatasetService(registry, registry.load(None))


@pytest.fixture
def ingested(service: DatasetService) -> DatasetService:
    service.create("hr", "HR", "")
    service.upload("hr", upload(), io.BytesIO(pdf_bytes()))
    service.upload("hr", upload("fix_rev"), io.BytesIO(pdf_bytes("fixture_reversed_ar.pdf")))
    service.ingest("hr", None)
    return service


def _question(relevant: list[str], qid: str | None = None) -> QuestionCreate:
    return QuestionCreate(
        qid=qid, question="كم مدة الإجازة؟", category="simple_ar", relevant=relevant
    )


def test_create_list_and_describe(service: DatasetService) -> None:
    made = service.create("hr", "HR", "policies")
    assert service.list_all() == [made]
    with pytest.raises(ConflictError):
        service.create("hr", "HR", "")
    detail = service.get("hr")
    assert detail.documents == [] and not detail.ingested and detail.report_md is None
    assert not detail.outdated
    with pytest.raises(NotFoundError):
        service.get("nope")


def test_upload_reads_at_most_the_limit(served: Path) -> None:
    registry = ConfigRegistry(served)
    cfg = registry.load(None)
    small = cfg.model_copy(update={"download": cfg.download.model_copy(update={"max_size_mb": 1})})
    service = DatasetService(registry, small)
    service.create("hr", "HR", "")
    stream = io.BytesIO(b"%PDF-" + b"x" * (3 * 1024 * 1024))
    with pytest.raises(ValueError, match="MB limit"):
        service.upload("hr", upload(), stream)
    assert stream.tell() == 1024 * 1024 + 1  # download.max_size_mb + 1 byte
    with pytest.raises(NotFoundError):
        service.upload("nope", upload(), io.BytesIO(pdf_bytes()))
    service.upload("hr", upload(), io.BytesIO(pdf_bytes()))
    with pytest.raises(ConflictError):
        service.upload("hr", upload(), io.BytesIO(pdf_bytes()))


def test_ingest_and_inspect(ingested: DatasetService) -> None:
    detail = ingested.get("hr")
    assert detail.ingested and detail.report_md and "fix_rev" in detail.report_md
    pages = ingested.pages("hr", "fix_rev", None)
    assert any("reversed" in p.flags for p in pages.pages)
    every = ingested.passages("hr", None)
    assert every.total == len(every.passages) > 0
    some = ingested.passages("hr", None, doc_id="fix_ar", offset=0, limit=1)
    assert len(some.passages) == 1 and some.passages[0].doc_id == "fix_ar"
    with pytest.raises(NotFoundError):
        ingested.pages("hr", "nope", None)


def test_outdated_from_a_new_document_until_the_next_ingest(ingested: DatasetService) -> None:
    assert not ingested.get("hr").outdated
    # as if ingested an hour ago: file clocks can be too coarse to order two quick writes
    path = passages_path(collection_config(ingested.served, "hr"))
    hour_ago = path.stat().st_mtime - 3600
    os.utime(path, (hour_ago, hour_ago))
    ingested.upload("hr", upload("fix_en", "en"), io.BytesIO(pdf_bytes("fixture_en.pdf")))
    detail = ingested.get("hr")
    assert detail.ingested and detail.outdated  # the old passages stay readable
    ingested.ingest("hr", None)
    assert not ingested.get("hr").outdated


def test_ingest_result_counts(service: DatasetService) -> None:
    service.create("hr", "HR", "")
    service.upload("hr", upload("fix_rev"), io.BytesIO(pdf_bytes("fixture_reversed_ar.pdf")))
    result = service.ingest("hr", None)
    (doc,) = result.documents
    assert result.config == "test" and doc.doc_id == "fix_rev"
    assert doc.flag_counts == {"reversed": 2}
    assert result.passages == doc.passages


def test_ingest_errors(service: DatasetService) -> None:
    with pytest.raises(NotFoundError):
        service.ingest("nope", None)
    service.create("hr", "HR", "")
    with pytest.raises(ValueError, match="no documents"):
        service.ingest("hr", None)
    with pytest.raises(ConflictError, match="not ingested"):
        service.passages("hr", None)
    with pytest.raises(NotFoundError):
        service.passages("nope", None)


def test_ingest_with_another_config_keeps_collections_in_place(
    served: Path, service: DatasetService
) -> None:
    data = yaml.safe_load(served.read_text(encoding="utf-8"))
    data["chunking"].update({"target_words": 20, "overlap_words": 0})
    data["paths"]["collections_dir"] = "elsewhere"
    (served.parent / "small.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    service.create("hr", "HR", "")
    service.upload("hr", upload(), io.BytesIO(pdf_bytes()))
    result = service.ingest("hr", "small")
    assert result.chunking.startswith("sentences-20-0")
    assert service.get("hr", "small").ingested and not service.get("hr").ingested
    assert not (served.parents[1] / "elsewhere").exists()


def test_collection_questions_go_through_the_validator(ingested: DatasetService) -> None:
    empty = ingested.questions("hr", None)
    assert empty.questions == [] and empty.next_qid == "q001"
    pid = ingested.passages("hr", None).passages[0].passage_id
    saved = ingested.add_question("hr", None, _question([pid]))
    assert saved.qid == "q001" and saved.relevant == [pid]
    with pytest.raises(QuestionProblemsError) as caught:
        ingested.add_question("hr", None, _question(["not-a-passage"]))
    assert any("unknown passage ids" in p for p in caught.value.problems)
    with pytest.raises(QuestionProblemsError, match="repeated qid"):
        ingested.add_question("hr", None, _question([pid], qid="q001"))
    after = ingested.questions("hr", None)
    assert [q.qid for q in after.questions] == ["q001"] and after.next_qid == "q002"
    assert after.category_counts["simple_ar"] == 1


def test_questions_need_ingestion(service: DatasetService) -> None:
    service.create("hr", "HR", "")
    with pytest.raises(ConflictError):
        service.questions("hr", None)


def test_config_questions(served: Path) -> None:
    registry = ConfigRegistry(served)
    path, ids = config_question_target(registry, "test")
    assert ids == {"p1", "p2", "p3", "p4"}
    before = read_questions(path, ids)
    assert [q.qid for q in before.questions] == ["t1", "t2", "t3"] and before.problems == []
    saved = add_question(path, ids, _question(["p1"]))
    assert saved.qid == "q001"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[-1])["question"] == "كم مدة الإجازة؟"
    with pytest.raises(NotFoundError):
        config_question_target(registry, "missing")


def test_config_questions_report_file_problems(served: Path) -> None:
    registry = ConfigRegistry(served)
    path, ids = config_question_target(registry, "test")
    path.write_text(path.read_text(encoding="utf-8") + "not json\n", encoding="utf-8")
    assert read_questions(path, ids).problems
    with pytest.raises(QuestionProblemsError, match="fix the questions file first"):
        add_question(path, ids, _question(["p1"]))


def test_config_questions_need_ingestion(tmp_path: Path) -> None:
    registry = ConfigRegistry(make_project(tmp_path, ingest=False))
    with pytest.raises(ConflictError):
        config_question_target(registry, "test")


def test_read_missing_questions_file(tmp_path: Path) -> None:
    result = read_questions(tmp_path / "none.jsonl", set())
    assert result.questions == [] and result.next_qid == "q001"


def test_served_collections_dir_is_used(served: Path) -> None:
    cfg = load_config(served)
    registry = ConfigRegistry(served)
    DatasetService(registry, cfg).create("hr", "HR", "")
    assert (cfg.paths.collections_dir / "hr" / "collection.json").is_file()


def test_benchmark_documents_pages_and_passages(served: Path) -> None:
    add_benchmark_documents(served, "fixture_ar", "fixture_reversed_ar")
    cfg = load_config(served)
    ingest_all(cfg)
    registry = ConfigRegistry(served)
    assert [d.doc_id for d in config_documents(registry, "test")] == [
        "fixture_ar",
        "fixture_reversed_ar",
    ]
    pages = config_pages(registry, "test", "fixture_reversed_ar").pages
    assert [p.number for p in pages] == list(range(1, len(pages) + 1))
    assert all("reversed" in p.flags for p in pages if p.text.strip())
    chunks = config_passages(registry, "test", "fixture_ar")
    assert chunks.total == len(chunks.passages) > 0
    assert {p.doc_id for p in chunks.passages} == {"fixture_ar"}
    assert config_pdf(registry, "test", "fixture_ar") == cfg.paths.raw_dir / "fixture_ar.pdf"


def test_benchmark_documents_errors(served: Path) -> None:
    registry = ConfigRegistry(served)
    assert config_documents(registry, "test") == []  # no documents CSV yet
    with pytest.raises(NotFoundError):
        config_documents(registry, "missing")
    add_benchmark_documents(served, "fixture_ar")
    for read in (config_pages, config_passages, config_pdf):
        with pytest.raises(NotFoundError, match="no document 'nope'"):
            read(registry, "test", "nope")


def test_pages_need_the_pinned_pdf(served: Path) -> None:
    add_benchmark_documents(served, "fixture_ar")
    registry = ConfigRegistry(served)
    pdf = config_pdf(registry, "test", "fixture_ar")
    pdf.write_bytes(pdf_bytes("fixture_en.pdf"))
    for read in (config_pages, config_pdf):
        with pytest.raises(ConflictError, match="differs from the sha256"):
            read(registry, "test", "fixture_ar")
    pdf.unlink()
    for read in (config_pages, config_pdf):
        with pytest.raises(ConflictError, match="arag download"):
            read(registry, "test", "fixture_ar")


def test_pages_do_not_need_ingestion_but_passages_do(tmp_path: Path) -> None:
    served = make_project(tmp_path, ingest=False)
    add_benchmark_documents(served, "fixture_ar")
    registry = ConfigRegistry(served)
    assert config_pages(registry, "test", "fixture_ar").pages
    with pytest.raises(ConflictError, match="not ingested"):
        config_passages(registry, "test", "fixture_ar")
