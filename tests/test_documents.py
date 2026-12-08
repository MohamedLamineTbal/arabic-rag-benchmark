from pathlib import Path

import pytest
from pydantic import ValidationError

from arag.documents import Document, load_documents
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
