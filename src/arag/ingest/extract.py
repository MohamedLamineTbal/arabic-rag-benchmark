"""Page-by-page text extraction with an on-disk cache."""

import hashlib
import json
import logging
import unicodedata
from pathlib import Path

import pymupdf

logger = logging.getLogger(__name__)


def file_sha256(path: Path) -> str:
    """Return the SHA-256 hex digest of a file's bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def extract_pages_pymupdf(pdf: Path) -> list[str]:
    """Return the text of every page, in page order, using PyMuPDF."""
    # PyMuPDF's constructor has no type hints.
    with pymupdf.open(pdf) as doc:  # type: ignore[no-untyped-call]
        return [str(page.get_text()) for page in doc]


def apply_nfkc(pages: list[str]) -> list[str]:
    """Fold compatibility characters, such as Arabic presentation forms, to base letters."""
    return [unicodedata.normalize("NFKC", page) for page in pages]


def extract_pages(pdf: Path, cache_dir: Path, nfkc: bool) -> list[str]:
    """Extract page texts, reusing a cached result when the PDF and settings match.

    The cache key covers the file's hash, the extractor and its version, and the
    NFKC setting, so a changed input never reuses a stale result.

    Args:
        pdf: the PDF file.
        cache_dir: folder for cached extractions.
        nfkc: whether to apply NFKC folding.

    Returns:
        One string per page.
    """
    key = f"{file_sha256(pdf)[:20]}-pymupdf-{pymupdf.VersionBind}-nfkc{int(nfkc)}"
    cache_file = cache_dir / "extract" / f"{key}.json"
    if cache_file.is_file():
        cached: list[str] = json.loads(cache_file.read_text(encoding="utf-8"))
        logger.info("Using cached extraction for %s", pdf.name)
        return cached
    pages = extract_pages_pymupdf(pdf)
    if nfkc:
        pages = apply_nfkc(pages)
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
    return pages
