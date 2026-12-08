import shutil
from pathlib import Path

import pytest

from arag.config import Config, load_config
from arag.ingest.pipeline import ingest_all, passages_path
from arag.ingest.quality import FLAG_REVERSED
from arag.ingest.report import render_report
from arag.passages import read_passages
from tests.conftest import FIXTURES, default_config_dict, write_config

DOCS_CSV = """doc_id,file,type,lang,pair_id,publisher,title,url,notes
fix_ar,fixture_ar.pdf,guide,ar,fix,Test,Arabic fixture,https://example.com/ar.pdf,
fix_en,fixture_en.pdf,guide,en,fix,Test,English fixture,https://example.com/en.pdf,
fix_rev,fixture_reversed_ar.pdf,guide,ar,,Test,Reversed fixture,https://example.com/r.pdf,
"""


def install_fixture_documents(cfg: Config) -> None:
    """Copy the fixture PDFs and a documents CSV into a temporary project."""
    cfg.paths.raw_dir.mkdir(parents=True, exist_ok=True)
    for pdf in (FIXTURES / "pdfs").glob("*.pdf"):
        shutil.copy(pdf, cfg.paths.raw_dir / pdf.name)
    cfg.paths.documents_csv.parent.mkdir(parents=True, exist_ok=True)
    cfg.paths.documents_csv.write_text(DOCS_CSV, encoding="utf-8")


def test_ingest_fixture_documents(tmp_path: Path) -> None:
    data = default_config_dict()
    data["quality"]["reversed_min_matches"] = 2  # fixture pages are a few lines long
    cfg = load_config(write_config(tmp_path, data))
    install_fixture_documents(cfg)
    passages, reports = ingest_all(cfg)

    assert read_passages(passages_path(cfg)) == passages
    by_doc = {r.doc.doc_id: r for r in reports}
    assert set(by_doc) == {"fix_ar", "fix_en", "fix_rev"}

    arabic = " ".join(p.text for p in passages if p.doc_id == "fix_ar")
    assert "إجازة سنوية" in arabic
    assert "شركة المثال" not in arabic  # the repeated header is removed
    english = " ".join(p.text for p in passages if p.doc_id == "fix_en")
    assert "evaluation" in english  # hyphenated word rejoined
    assert {p.lang for p in passages if p.doc_id == "fix_en"} == {"en"}

    assert by_doc["fix_rev"].flag_counts[FLAG_REVERSED] == 2
    assert all(FLAG_REVERSED in p.flags for p in passages if p.doc_id == "fix_rev")
    assert len({p.passage_id for p in passages}) == len(passages)


def test_report_lists_every_document(tmp_config: Config) -> None:
    install_fixture_documents(tmp_config)
    _, reports = ingest_all(tmp_config)
    report = render_report(reports)
    assert "`fix_rev`" in report
    assert "reversed" in report


def test_missing_pdf_is_an_error(tmp_config: Config, tmp_path: Path) -> None:
    install_fixture_documents(tmp_config)
    (tmp_config.paths.raw_dir / "fixture_en.pdf").unlink()
    with pytest.raises(FileNotFoundError, match=r"fixture_en\.pdf"):
        ingest_all(tmp_config)
