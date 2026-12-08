import hashlib
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from arag.config import DownloadConfig
from arag.documents import Document
from arag.ingest.download import TEMP_PREFIX, check_pdf_bytes, download_all, download_document

PDF = b"%PDF-1.7\nbody\n%%EOF\n"
ROUTES = {
    "/good.pdf": PDF,
    "/html.pdf": b"<html>not a pdf</html>",
    "/cut.pdf": b"%PDF-1.7\nbody without an end",
    "/big.pdf": b"%PDF-1.7\n" + b"x" * 3000 + b"\n%%EOF",
}
CFG = DownloadConfig(timeout_s=5, max_size_mb=0.002, user_agent="test")


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = ROUTES.get(self.path)
        if body is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture(scope="module")
def server() -> Iterator[str]:
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def _doc(url: str, file: str = "a.pdf", sha: str | None = None) -> Document:
    return Document(
        doc_id="a",
        file=file,
        type="t",
        lang="ar",
        pair_id=None,
        publisher="p",
        title="t",
        url=url,
        sha256=sha or hashlib.sha256(PDF).hexdigest(),
        notes="",
    )


def _no_temp_files(folder: Path) -> bool:
    return not any(p.name.startswith(TEMP_PREFIX) for p in folder.iterdir())


def test_check_pdf_bytes() -> None:
    assert check_pdf_bytes(b"%PDF-1.4", b"...%%EOF\n") is None
    assert "header" in (check_pdf_bytes(b"<html>", b"%%EOF") or "")
    assert "incomplete" in (check_pdf_bytes(b"%PDF-1.4", b"no end") or "")


def test_downloads_a_good_pdf(server: str, tmp_path: Path) -> None:
    result = download_document(_doc(f"{server}/good.pdf"), tmp_path, CFG)
    assert result.status == "downloaded"
    assert (tmp_path / "a.pdf").read_bytes() == PDF
    assert _no_temp_files(tmp_path)


def test_existing_pinned_file_is_kept(server: str, tmp_path: Path) -> None:
    (tmp_path / "a.pdf").write_bytes(PDF)
    result = download_document(_doc(f"{server}/good.pdf"), tmp_path, CFG)
    assert result.status == "exists"


def test_never_overwrites_a_changed_existing_file(server: str, tmp_path: Path) -> None:
    (tmp_path / "a.pdf").write_bytes(b"original")
    result = download_document(_doc(f"{server}/good.pdf"), tmp_path, CFG)
    assert result.status == "failed"
    assert "sha256" in result.detail
    assert (tmp_path / "a.pdf").read_bytes() == b"original"


def test_download_with_wrong_hash_fails_and_leaves_nothing(server: str, tmp_path: Path) -> None:
    result = download_document(_doc(f"{server}/good.pdf", sha="0" * 64), tmp_path, CFG)
    assert result.status == "failed"
    assert "sha256 mismatch" in result.detail
    assert not (tmp_path / "a.pdf").exists()
    assert _no_temp_files(tmp_path)


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("/html.pdf", "not a PDF"),
        ("/cut.pdf", "incomplete"),
        ("/big.pdf", "limit"),
        ("/missing.pdf", "404"),
    ],
)
def test_bad_responses_fail_without_leaving_files(
    server: str, tmp_path: Path, path: str, reason: str
) -> None:
    result = download_document(_doc(f"{server}{path}"), tmp_path, CFG)
    assert result.status == "failed"
    assert reason in result.detail
    assert not (tmp_path / "a.pdf").exists()
    assert _no_temp_files(tmp_path)


def test_non_http_url_fails(tmp_path: Path) -> None:
    result = download_document(_doc("file:///etc/passwd"), tmp_path, CFG)
    assert result.status == "failed"
    assert "http" in result.detail


def test_one_failure_does_not_stop_the_others(server: str, tmp_path: Path) -> None:
    docs = [_doc(f"{server}/missing.pdf", "a.pdf"), _doc(f"{server}/good.pdf", "b.pdf")]
    statuses = [r.status for r in download_all(docs, tmp_path / "raw", CFG)]
    assert statuses == ["failed", "downloaded"]
