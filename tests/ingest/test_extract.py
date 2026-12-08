from pathlib import Path

from arag.ingest.extract import apply_nfkc, extract_pages, file_sha256
from tests.conftest import FIXTURES

PDF = FIXTURES / "pdfs" / "fixture_ar.pdf"


def test_extracts_one_text_per_page(tmp_path: Path) -> None:
    pages = extract_pages(PDF, tmp_path, nfkc=True)
    assert len(pages) == 4
    assert "إجازة سنوية" in pages[0]


def test_extraction_is_cached(tmp_path: Path) -> None:
    extract_pages(PDF, tmp_path, nfkc=True)
    cached = list((tmp_path / "extract").iterdir())
    assert len(cached) == 1
    assert file_sha256(PDF)[:20] in cached[0].name
    extract_pages(PDF, tmp_path, nfkc=False)
    assert len(list((tmp_path / "extract").iterdir())) == 2


def test_cache_is_reused(tmp_path: Path) -> None:
    first = extract_pages(PDF, tmp_path, nfkc=True)
    cache_file = next((tmp_path / "extract").iterdir())
    cache_file.write_text('["from cache"]', encoding="utf-8")
    assert extract_pages(PDF, tmp_path, nfkc=True) == ["from cache"]
    assert first != ["from cache"]


def test_nfkc_folds_presentation_forms() -> None:
    assert apply_nfkc(["ﻳﺤﻖ"]) == ["يحق"]
