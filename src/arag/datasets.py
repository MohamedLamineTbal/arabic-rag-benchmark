"""Document collections: PDFs a person uploads, kept apart from the benchmark's data/raw.

Each collection is a folder under `paths.collections_dir`:

    <collection_id>/
      collection.json       title, description, creation time
      documents.csv         the documents CSV format; `url` holds the source
      raw/<doc_id>.pdf      uploaded PDFs, written once and never replaced
      processed/            passages per chunking, written by ingestion
      ingestion_report.md
      questions.jsonl       written by a person, through the questions validator

A collection is ingested with the same pipeline as the benchmark, through a copy of
the config whose paths point into the collection. Nothing here writes to data/raw,
and nothing here writes questions by itself.
"""

import re
import threading
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from arag.config import Config
from arag.documents import Document, load_documents, write_documents
from arag.ingest.download import check_pdf_bytes
from arag.ingest.extract import extract_pages, file_sha256
from arag.ingest.pipeline import DocumentReport, ingest_all, passages_path
from arag.ingest.quality import assess_page
from arag.ingest.report import render_report
from arag.passages import Passage, read_passages

COLLECTION_ID = re.compile(r"^[a-z0-9_]{1,64}$")
_write_lock = threading.Lock()  # uploads and ingestion of one process never interleave


class Collection(BaseModel):
    """A named set of uploaded documents."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    collection_id: str = Field(pattern=COLLECTION_ID.pattern)
    title: str = Field(min_length=1)
    description: str = ""
    created_at: str


class DocumentUpload(BaseModel):
    """What a person states about a PDF they upload. Source, license and date are required."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    doc_id: str = Field(pattern=r"^[a-z0-9_]{1,64}$")
    title: str = Field(min_length=1)
    lang: Literal["ar", "en", "mixed"]
    type: str = Field(min_length=1)
    publisher: str = Field(min_length=1)
    source: str = Field(min_length=1, description="Where the PDF comes from: a URL or a note.")
    license: str = Field(min_length=1)
    date: date
    pair_id: str | None = None
    notes: str = ""


@dataclass(frozen=True)
class PageView:
    """One extracted page and its quality flags."""

    number: int
    text: str
    flags: tuple[str, ...]
    stats: dict[str, int]


def collection_dir(cfg: Config, collection_id: str) -> Path:
    """Return a collection's folder.

    Raises:
        ValueError: when the id is not a valid collection id.
    """
    if not COLLECTION_ID.match(collection_id):
        raise ValueError(f"collection id must match {COLLECTION_ID.pattern}")
    return cfg.paths.collections_dir / collection_id


def collection_config(cfg: Config, collection_id: str) -> Config:
    """Return `cfg` with the paths of one collection; the extraction cache stays shared.

    The cache is keyed by file hash and settings, so sharing it is safe.
    """
    folder = collection_dir(cfg, collection_id)
    if folder.resolve().is_relative_to(cfg.paths.raw_dir.resolve()):
        raise ValueError("collections must be outside raw_dir, which is read-only")
    paths = cfg.paths.model_copy(
        update={
            "raw_dir": folder / "raw",
            "processed_dir": folder / "processed",
            "documents_csv": folder / "documents.csv",
            "qrels_path": folder / "questions.jsonl",
            "failure_causes_path": folder / "failure_causes.jsonl",
            "results_dir": folder / "results",
            "report_path": folder / "ingestion_report.md",
        }
    )
    return cfg.model_copy(update={"paths": paths})


def create_collection(
    cfg: Config, collection_id: str, title: str, description: str, now: datetime
) -> Collection:
    """Create an empty collection.

    Raises:
        ValueError: invalid id or title.
        FileExistsError: a collection with this id exists.
    """
    collection = Collection(
        collection_id=collection_id,
        title=title,
        description=description,
        created_at=now.isoformat(timespec="seconds"),
    )
    folder = collection_dir(cfg, collection_id)
    folder.parent.mkdir(parents=True, exist_ok=True)
    try:
        folder.mkdir()
    except FileExistsError:
        raise FileExistsError(f"collection {collection_id!r} already exists") from None
    (folder / "raw").mkdir()
    (folder / "collection.json").write_text(collection.model_dump_json(indent=2), encoding="utf-8")
    return collection


def load_collection(cfg: Config, collection_id: str) -> Collection:
    """Return a collection's description.

    Raises:
        ValueError: invalid id.
        FileNotFoundError: no such collection.
    """
    path = collection_dir(cfg, collection_id) / "collection.json"
    if not path.is_file():
        raise FileNotFoundError(f"no collection {collection_id!r}")
    return Collection.model_validate_json(path.read_text(encoding="utf-8"))


def list_collections(cfg: Config) -> list[Collection]:
    """Return every collection, sorted by id."""
    root = cfg.paths.collections_dir
    if not root.is_dir():
        return []
    return [
        load_collection(cfg, p.name)
        for p in sorted(root.iterdir())
        if COLLECTION_ID.match(p.name) and (p / "collection.json").is_file()
    ]


def collection_documents(cfg: Config, collection_id: str) -> list[Document]:
    """Return a collection's documents, in upload order.

    Raises:
        FileNotFoundError: no such collection.
    """
    load_collection(cfg, collection_id)
    path = collection_config(cfg, collection_id).paths.documents_csv
    return load_documents(path) if path.is_file() else []


def add_document(cfg: Config, collection_id: str, upload: DocumentUpload, data: bytes) -> Document:
    """Store an uploaded PDF in a collection and record it in its documents CSV.

    The file is named after the document id, never after anything the client sent,
    and is written once: an existing file is never replaced.

    Args:
        cfg: the config; `download.max_size_mb` limits the upload size.
        collection_id: the collection.
        upload: what the person stated about the PDF.
        data: the PDF bytes.

    Raises:
        FileNotFoundError: no such collection.
        ValueError: not a complete PDF, or too large.
        FileExistsError: the document id or the same PDF is already in the collection.
    """
    load_collection(cfg, collection_id)
    limit = int(cfg.download.max_size_mb * 1024 * 1024)
    if len(data) > limit:
        raise ValueError(f"larger than the {cfg.download.max_size_mb} MB limit")
    problem = check_pdf_bytes(data[:1024], data[-1024:])
    if problem:
        raise ValueError(problem)
    with _write_lock:
        docs = collection_documents(cfg, collection_id)
        paths = collection_config(cfg, collection_id).paths
        pdf = paths.raw_dir / f"{upload.doc_id}.pdf"
        if any(d.doc_id == upload.doc_id for d in docs) or pdf.exists():
            raise FileExistsError(f"document {upload.doc_id!r} is already in the collection")
        pdf.parent.mkdir(parents=True, exist_ok=True)
        with pdf.open("xb") as f:
            f.write(data)
        sha = file_sha256(pdf)
        same = [d.doc_id for d in docs if d.sha256 == sha]
        if same:
            pdf.unlink()
            raise FileExistsError(f"the same PDF is already in the collection as {same[0]!r}")
        doc = Document(
            doc_id=upload.doc_id,
            file=pdf.name,
            type=upload.type,
            lang=upload.lang,
            pair_id=upload.pair_id or None,
            publisher=upload.publisher,
            title=upload.title,
            url=upload.source,
            sha256=sha,
            notes=upload.notes,
            license=upload.license,
            date=upload.date.isoformat(),
        )
        write_documents([*docs, doc], paths.documents_csv)
    return doc


def ingest_collection(
    cfg: Config, collection_id: str
) -> tuple[list[Passage], list[DocumentReport], str]:
    """Ingest a collection with the config's extraction, cleaning and chunking settings.

    Writes the passages and the ingestion report inside the collection.

    Returns:
        The passages, one report per document, and the report as Markdown.

    Raises:
        FileNotFoundError: no such collection.
        ValueError: the collection has no documents, or a PDF changed since upload.
    """
    if not collection_documents(cfg, collection_id):
        raise ValueError(f"collection {collection_id!r} has no documents yet")
    local = collection_config(cfg, collection_id)
    with _write_lock:
        passages, reports = ingest_all(local)
        report = render_report(reports)
        local.paths.report_path.write_text(report, encoding="utf-8")
    return passages, reports, report


def collection_passages(cfg: Config, collection_id: str) -> list[Passage]:
    """Return a collection's passages for the config's chunking.

    Raises:
        FileNotFoundError: no such collection, or not ingested with this chunking.
    """
    load_collection(cfg, collection_id)
    path = passages_path(collection_config(cfg, collection_id))
    if not path.is_file():
        raise FileNotFoundError(
            f"collection {collection_id!r} is not ingested with chunking {cfg.chunking.tag()}"
        )
    return read_passages(path)


def is_outdated(cfg: Config, collection_id: str) -> bool:
    """Tell whether documents were added after the config's passages were written.

    Compares file times, so a document without any text still counts as ingested.
    """
    local = collection_config(cfg, collection_id)
    passages, documents = passages_path(local), local.paths.documents_csv
    if not passages.is_file() or not documents.is_file():
        return False
    return passages.stat().st_mtime_ns < documents.stat().st_mtime_ns


def inspect_pages(cfg: Config, collection_id: str, doc_id: str) -> list[PageView]:
    """Return a document's extracted pages with the quality flags ingestion gives them.

    Text is shown as extracted (before header/footer removal), so problems stay visible.

    Raises:
        FileNotFoundError: no such collection or document.
    """
    doc = next((d for d in collection_documents(cfg, collection_id) if d.doc_id == doc_id), None)
    if doc is None:
        raise FileNotFoundError(f"no document {doc_id!r} in collection {collection_id!r}")
    return page_views(collection_config(cfg, collection_id), doc)


def page_views(cfg: Config, doc: Document) -> list[PageView]:
    """Return the pages of a document in the config's raw folder, with their quality flags."""
    pages = extract_pages(cfg.paths.raw_dir / doc.file, cfg.paths.cache_dir, cfg.extraction.nfkc)
    views = []
    for number, text in enumerate(pages, start=1):
        quality = assess_page(text, cfg.quality)
        views.append(PageView(number, text, quality.flags, dict(quality.stats)))
    return views


def report_text(cfg: Config, collection_id: str) -> str | None:
    """Return the collection's last ingestion report, or None before ingestion."""
    load_collection(cfg, collection_id)
    path = collection_config(cfg, collection_id).paths.report_path
    return path.read_text(encoding="utf-8") if path.is_file() else None
