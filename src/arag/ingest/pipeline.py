"""Run ingestion end to end: PDFs -> pages -> quality flags -> clean text -> passages."""

import logging
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from arag.config import ChunkingConfig, Config
from arag.documents import Document, load_documents
from arag.ingest.chunk import chunk_articles, chunk_sentences, split_sentences
from arag.ingest.clean import clean_pages
from arag.ingest.extract import extract_pages, file_sha256
from arag.ingest.lang import detect_lang
from arag.ingest.quality import PageQuality, assess_page
from arag.passages import Passage, write_passages
from arag.text import count_words

logger = logging.getLogger(__name__)


@dataclass
class DocumentReport:
    """What ingestion found in one document."""

    doc: Document
    pages: int
    flag_counts: Counter[str]
    passages: int
    words: int
    langs: Counter[str]
    examples: dict[str, list[tuple[int, str]]] = field(default_factory=dict)


def passages_path(cfg: Config, chunking: ChunkingConfig | None = None) -> Path:
    """Return where ingestion writes passages; each chunking has its own file.

    Args:
        cfg: the experiment config.
        chunking: another chunking than the config's own (e.g. the labels' chunking).
    """
    chosen = chunking or cfg.chunking
    return cfg.paths.processed_dir / f"passages_{chosen.tag()}.jsonl"


def ingest_document(doc: Document, cfg: Config) -> tuple[list[Passage], DocumentReport]:
    """Turn one PDF into passages and a report of its extraction quality.

    Args:
        doc: the document; its PDF must be in the raw folder.
        cfg: the experiment config.

    Returns:
        The passages and the document's report.
    """
    pages = extract_pages(cfg.paths.raw_dir / doc.file, cfg.paths.cache_dir, cfg.extraction.nfkc)
    qualities: list[PageQuality] = [assess_page(p, cfg.quality) for p in pages]
    cleaned = clean_pages(
        pages,
        cfg.cleaning.remove_headers_footers,
        cfg.cleaning.header_footer_min_page_share,
        cfg.cleaning.header_footer_min_pages,
        cfg.cleaning.header_footer_edge_lines,
        cfg.cleaning.rejoin_hyphenated,
    )
    sentences = [
        s
        for number, text in enumerate(cleaned, start=1)
        for s in split_sentences(text, number, cfg.chunking.max_sentence_words)
    ]
    ch = cfg.chunking
    if ch.strategy == "articles":
        chunks = chunk_articles(sentences, ch.target_words, ch.overlap_words, ch.min_article_words)
    else:
        chunks = chunk_sentences(sentences, ch.target_words, ch.overlap_words)

    passages = []
    for i, chunk in enumerate(chunks):
        flags = sorted(
            {f for q in qualities[chunk.page_start - 1 : chunk.page_end] for f in q.flags}
        )
        lang = detect_lang(
            chunk.text, doc.lang, cfg.language.mixed_min_share, cfg.language.min_words
        )
        passages.append(
            Passage(
                passage_id=f"{doc.doc_id}-{i:04d}",
                doc_id=doc.doc_id,
                lang=lang,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                text=chunk.text,
                flags=flags,
            )
        )

    flag_counts: Counter[str] = Counter(f for q in qualities for f in q.flags)
    examples: dict[str, list[tuple[int, str]]] = {}
    for number, (quality, text) in enumerate(zip(qualities, pages, strict=True), start=1):
        for flag in quality.flags:
            found = examples.setdefault(flag, [])
            if len(found) < cfg.quality.report_examples:
                found.append((number, " ".join(text.split())[:160].rstrip()))
    report = DocumentReport(
        doc=doc,
        pages=len(pages),
        flag_counts=flag_counts,
        passages=len(passages),
        words=sum(count_words(p.text) for p in passages),
        langs=Counter(p.lang for p in passages),
        examples=examples,
    )
    return passages, report


def ingest_all(cfg: Config) -> tuple[list[Passage], list[DocumentReport]]:
    """Ingest every document in the documents CSV and write the passages file.

    Args:
        cfg: the experiment config.

    Returns:
        All passages and one report per document.

    Raises:
        FileNotFoundError: when a listed PDF has not been downloaded.
        ValueError: when a PDF differs from the SHA-256 pinned in the documents CSV.
    """
    docs = load_documents(cfg.paths.documents_csv)
    missing = [d.file for d in docs if not (cfg.paths.raw_dir / d.file).is_file()]
    if missing:
        raise FileNotFoundError(f"run `arag download` first; missing PDFs: {missing}")
    changed = [d.file for d in docs if file_sha256(cfg.paths.raw_dir / d.file) != d.sha256]
    if changed:
        raise ValueError(f"PDFs differ from the sha256 pinned in the documents CSV: {changed}")
    passages: list[Passage] = []
    reports = []
    for doc in docs:
        doc_passages, report = ingest_document(doc, cfg)
        logger.info("%s: %d pages, %d passages", doc.doc_id, report.pages, report.passages)
        passages.extend(doc_passages)
        reports.append(report)
    write_passages(passages, passages_path(cfg))
    return passages, reports
