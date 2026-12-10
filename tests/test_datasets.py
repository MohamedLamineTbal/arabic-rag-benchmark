"""Document collections: create, upload, ingest and inspect, on the fixture PDFs."""

from datetime import date, datetime
from pathlib import Path

import pytest

from arag.config import Config, load_config
from arag.datasets import (
    DocumentUpload,
    add_document,
    collection_config,
    collection_dir,
    collection_documents,
    collection_passages,
    create_collection,
    ingest_collection,
    inspect_pages,
    list_collections,
    load_collection,
    report_text,
)
from arag.ingest.quality import FLAG_REVERSED
from tests.conftest import FIXTURES, default_config_dict, write_config

NOW = datetime(2026, 12, 9, 10, 0, 0)
PDFS = FIXTURES / "pdfs"


def upload(doc_id: str = "fix_ar", lang: str = "ar") -> DocumentUpload:
    return DocumentUpload(
        doc_id=doc_id,
        title="Fixture",
        lang=lang,  # type: ignore[arg-type]
        type="guide",
        publisher="Test",
        source="https://example.com/fixture.pdf",
        license="CC BY 4.0",
        date=date(2026, 1, 31),
    )


def pdf_bytes(name: str = "fixture_ar.pdf") -> bytes:
    return (PDFS / name).read_bytes()


@pytest.fixture
def filled(tmp_path: Path) -> Config:
    """A config with a collection holding the Arabic and the reversed fixture PDFs."""
    data = default_config_dict()
    data["quality"]["reversed_min_matches"] = 2  # fixture pages are a few lines long
    cfg = load_config(write_config(tmp_path, data))
    create_collection(cfg, "hr", "HR policies", "test", NOW)
    add_document(cfg, "hr", upload(), pdf_bytes())
    add_document(cfg, "hr", upload("fix_rev"), pdf_bytes("fixture_reversed_ar.pdf"))
    return cfg


def test_create_and_list(tmp_config: Config) -> None:
    assert list_collections(tmp_config) == []
    made = create_collection(tmp_config, "hr", "HR policies", "", NOW)
    assert made.created_at == "2026-12-09T10:00:00"
    assert list_collections(tmp_config) == [made]
    assert load_collection(tmp_config, "hr") == made
    with pytest.raises(FileExistsError):
        create_collection(tmp_config, "hr", "Again", "", NOW)


@pytest.mark.parametrize("bad", ["../raw", "HR", "a/b", "", "x" * 65])
def test_collection_ids_are_plain_names(tmp_config: Config, bad: str) -> None:
    with pytest.raises(ValueError):
        collection_dir(tmp_config, bad)


def test_unknown_collection(tmp_config: Config) -> None:
    with pytest.raises(FileNotFoundError):
        load_collection(tmp_config, "nope")
    with pytest.raises(FileNotFoundError):
        add_document(tmp_config, "nope", upload(), pdf_bytes())
    with pytest.raises(FileNotFoundError):  # the collection is checked before the bytes
        add_document(tmp_config, "nope", upload(), b"not a pdf")


def test_upload_is_stored_outside_raw_with_its_provenance(filled: Config) -> None:
    docs = collection_documents(filled, "hr")
    assert [d.doc_id for d in docs] == ["fix_ar", "fix_rev"]
    first = docs[0]
    assert (first.file, first.url, first.license, first.date) == (
        "fix_ar.pdf",
        "https://example.com/fixture.pdf",
        "CC BY 4.0",
        "2026-01-31",
    )
    stored = collection_config(filled, "hr").paths.raw_dir / "fix_ar.pdf"
    assert stored.read_bytes() == pdf_bytes()
    assert not stored.is_relative_to(filled.paths.raw_dir)
    assert not filled.paths.raw_dir.exists()  # the benchmark's raw folder is never touched


def test_upload_requires_source_license_and_date() -> None:
    fields = upload().model_dump()
    for name in ("source", "license", "date"):
        with pytest.raises(ValueError):
            DocumentUpload.model_validate({**fields, name: ""})


def test_upload_refuses_non_pdf_too_large_and_duplicates(filled: Config) -> None:
    with pytest.raises(ValueError, match="not a PDF"):
        add_document(filled, "hr", upload("other"), b"hello")
    with pytest.raises(FileExistsError, match="already"):
        add_document(filled, "hr", upload(), pdf_bytes("fixture_en.pdf"))
    with pytest.raises(FileExistsError, match="same PDF"):
        add_document(filled, "hr", upload("copy"), pdf_bytes())
    assert not (collection_config(filled, "hr").paths.raw_dir / "copy.pdf").exists()
    small = filled.model_copy(
        update={"download": filled.download.model_copy(update={"max_size_mb": 0.001})}
    )
    with pytest.raises(ValueError, match="MB limit"):
        add_document(small, "hr", upload("big"), pdf_bytes("fixture_en.pdf"))
    assert [d.doc_id for d in collection_documents(filled, "hr")] == ["fix_ar", "fix_rev"]


def test_ingest_and_inspect(filled: Config) -> None:
    with pytest.raises(FileNotFoundError, match="not ingested"):
        collection_passages(filled, "hr")
    assert report_text(filled, "hr") is None
    passages, reports, report = ingest_collection(filled, "hr")
    assert [r.doc.doc_id for r in reports] == ["fix_ar", "fix_rev"]
    assert collection_passages(filled, "hr") == passages
    assert {p.doc_id for p in passages} == {"fix_ar", "fix_rev"}
    assert report_text(filled, "hr") == report
    reversed_pages = inspect_pages(filled, "hr", "fix_rev")
    assert any(FLAG_REVERSED in page.flags for page in reversed_pages)
    assert all(p.flags == () for p in inspect_pages(filled, "hr", "fix_ar"))
    rev_passages = [p for p in passages if p.doc_id == "fix_rev"]
    assert all(FLAG_REVERSED in p.flags for p in rev_passages)  # flagged, not repaired
    with pytest.raises(FileNotFoundError):
        inspect_pages(filled, "hr", "nope")


def test_ingest_needs_documents(tmp_config: Config) -> None:
    create_collection(tmp_config, "empty", "Empty", "", NOW)
    with pytest.raises(ValueError, match="no documents"):
        ingest_collection(tmp_config, "empty")


def test_collection_config_refuses_raw(tmp_config: Config) -> None:
    paths = tmp_config.paths.model_copy(
        update={"collections_dir": tmp_config.paths.raw_dir / "uploads"}
    )
    cfg = tmp_config.model_copy(update={"paths": paths})
    with pytest.raises(ValueError, match="raw_dir"):
        collection_config(cfg, "hr")
