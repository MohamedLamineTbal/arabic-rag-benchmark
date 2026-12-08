"""Download the source PDFs into the raw folder without ever overwriting a file."""

import logging
import os
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from arag.config import DownloadConfig
from arag.documents import Document
from arag.ingest.extract import file_sha256

logger = logging.getLogger(__name__)

TEMP_PREFIX = ".arag-download-"
CHUNK_BYTES = 1 << 16

Status = Literal["downloaded", "exists", "failed"]


@dataclass(frozen=True)
class DownloadResult:
    file: str
    status: Status
    detail: str = ""


def check_pdf_bytes(head: bytes, tail: bytes) -> str | None:
    """Return why the bytes are not a complete PDF, or None if they look like one.

    Args:
        head: the first bytes of the file.
        tail: the last bytes of the file.
    """
    if not head.startswith(b"%PDF-"):
        return "not a PDF (missing %PDF- header)"
    if b"%%EOF" not in tail:
        return "incomplete PDF (no %%EOF near the end)"
    return None


def _fetch_to_temp(url: str, folder: Path, cfg: DownloadConfig) -> Path:
    if not url.startswith(("https://", "http://")):
        raise ValueError(f"only http(s) URLs are allowed, got {url!r}")
    limit = int(cfg.max_size_mb * 1024 * 1024)
    request = urllib.request.Request(url, headers={"User-Agent": cfg.user_agent})
    fd, name = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=".part", dir=folder)
    temp = Path(name)
    try:
        with (
            os.fdopen(fd, "wb") as out,
            urllib.request.urlopen(request, timeout=cfg.timeout_s) as response,
        ):
            size = 0
            head = b""
            tail = b""
            while chunk := response.read(CHUNK_BYTES):
                size += len(chunk)
                if size > limit:
                    raise ValueError(f"larger than the {cfg.max_size_mb} MB limit")
                if len(head) < 8:
                    head += chunk[:8]
                tail = (tail + chunk)[-2048:]
                out.write(chunk)
        problem = check_pdf_bytes(head, tail)
        if problem:
            raise ValueError(problem)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return temp


def download_document(doc: Document, raw_dir: Path, cfg: DownloadConfig) -> DownloadResult:
    """Download one document unless its file already exists.

    The file is written to a temporary name, checked against the pinned SHA-256,
    and hard-linked into place, which fails rather than overwrites if the name was
    taken meanwhile. An existing file is never replaced, but a changed one is reported.

    Args:
        doc: the document to fetch.
        raw_dir: the read-only raw data folder.
        cfg: download limits and User-Agent.

    Returns:
        What happened, with a reason on failure.
    """
    dest = raw_dir / doc.file
    if dest.exists():
        if file_sha256(dest) != doc.sha256:
            return DownloadResult(
                doc.file, "failed", "existing file differs from the pinned sha256; kept it"
            )
        return DownloadResult(doc.file, "exists")
    try:
        temp = _fetch_to_temp(doc.url, raw_dir, cfg)
    except (OSError, ValueError, urllib.error.URLError) as exc:
        return DownloadResult(doc.file, "failed", str(exc))
    got = file_sha256(temp)
    if got != doc.sha256:
        temp.unlink(missing_ok=True)
        return DownloadResult(
            doc.file, "failed", f"sha256 mismatch: the publisher's file changed (got {got[:12]}…)"
        )
    try:
        os.link(temp, dest)
    except FileExistsError:
        return DownloadResult(doc.file, "exists", "appeared during download; kept the old file")
    finally:
        temp.unlink(missing_ok=True)
    return DownloadResult(doc.file, "downloaded")


def download_all(docs: list[Document], raw_dir: Path, cfg: DownloadConfig) -> list[DownloadResult]:
    """Download every document; one failure never stops the others.

    Args:
        docs: the documents to fetch.
        raw_dir: the raw data folder, created if missing.
        cfg: download settings.

    Returns:
        One result per document, in order.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for doc in docs:
        result = download_document(doc, raw_dir, cfg)
        logger.info("%s %s %s", result.status, result.file, result.detail)
        results.append(result)
    return results
