from pathlib import Path

import pytest
from pydantic import ValidationError

from arag.documents import Document, load_documents, write_documents
from tests.conftest import PROJECT_ROOT

HEADER = "doc_id,file,type,lang,pair_id,publisher,title,url,sha256,notes\n"
SHA = "0" * 64


def _row(doc_id: str = "a", file: str = "a.pdf") -> str:
    return f"{doc_id},{file},guide,ar,,Pub,Title,https://example.com/a.pdf,{SHA},\n"


def test_project_documents_csv_is_valid() -> None:
    docs = load_documents(PROJECT_ROOT / "data" / "documents.csv")
    assert len(docs) == 10
    assert {d.lang for d in docs} <= {"ar", "en"}


def test_empty_pair_id_becomes_none(tmp_path: Path) -> None:
    path = tmp_path / "docs.csv"
    path.write_text(HEADER + _row(), encoding="utf-8")
    assert load_documents(path)[0].pair_id is None


def test_repeated_doc_id_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "docs.csv"
    path.write_text(HEADER + _row("a", "a.pdf") + _row("a", "b.pdf"), encoding="utf-8")
    with pytest.raises(ValueError, match="doc_id"):
        load_documents(path)


@pytest.mark.parametrize("name", ["../evil.pdf", "sub/a.pdf", "a.txt", ".hidden.pdf"])
def test_unsafe_file_names_are_rejected(name: str) -> None:
    with pytest.raises(ValidationError):
        Document.model_validate(
            {
                "doc_id": "a",
                "file": name,
                "type": "t",
                "lang": "ar",
                "pair_id": "",
                "publisher": "p",
                "title": "t",
                "url": "https://x",
                "sha256": SHA,
                "notes": "",
            }
        )


def test_sha256_must_be_a_hex_digest(tmp_path: Path) -> None:
    path = tmp_path / "docs.csv"
    path.write_text(HEADER + _row().replace(SHA, "not-a-hash"), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_documents(path)


def test_license_and_date_are_optional_columns(tmp_path: Path) -> None:
    path = tmp_path / "docs.csv"
    path.write_text(HEADER + _row(), encoding="utf-8")
    doc = load_documents(path)[0]
    assert (doc.license, doc.date) == ("", "")


def test_date_must_be_iso() -> None:
    row = load_row()
    with pytest.raises(ValidationError):
        Document.model_validate({**row, "date": "09/12/2026"})


def test_write_documents_round_trips(tmp_path: Path) -> None:
    docs = [
        Document.model_validate({**load_row(), "license": "CC BY 4.0", "date": "2026-12-09"}),
        Document.model_validate({**load_row(), "doc_id": "b", "file": "b.pdf", "pair_id": "p"}),
    ]
    path = tmp_path / "out" / "docs.csv"
    write_documents(docs, path)
    assert load_documents(path) == docs


def load_row() -> dict[str, str]:
    """Return one valid document row as a dict."""
    values = _row().strip().split(",")
    return dict(zip(HEADER.strip().split(","), values, strict=True))
