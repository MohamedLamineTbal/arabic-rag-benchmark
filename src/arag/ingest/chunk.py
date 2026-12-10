"""Split cleaned pages into overlapping passages along sentence boundaries."""

import itertools
import re
from dataclasses import dataclass

# A sentence ends at terminal punctuation followed by space, or at a blank line.
# Right-to-left PDFs often move the full stop to the start of the next line
# (".يحق"), so whitespace before punctuation glued to a word also ends one.
SENTENCE_END = re.compile(r"(?<=[.!?؟۔])\s+|\n\s*\n|\s+(?=[.!?؟۔][^\s.!?؟۔])")


# Where a legal article starts: "المادة" or "Article" as a word of its own, followed
# by a number or an ordinal. Text before the first article forms its own group.
ARTICLE_START = re.compile(
    r"(?<![\w\u0600-\u06FF])(?=(?:المادة|Article)\s*[\(\)]?\s*"
    r"(?:[\d\u0660-\u0669]|ال[\u0600-\u06FF]+|\())"
)
# A numbered heading followed by one of these words is a reference to an article
# ("Article (10) of this Law", "المادة (5) من هذا النظام"), not the start of one.
ARTICLE_REFERENCE = re.compile(
    r"(?:المادة|Article)\s*[\(\)]?\s*[\d\u0660-\u0669]+\s*[\(\)]?\s*"
    r"(?:of\b|herein|hereof|above|below|and\b|or\b|,|من\s|و\s)"
)


def _article_starts(text: str) -> list[int]:
    """Return the offsets in `text` where a legal article starts."""
    return [
        m.start()
        for m in ARTICLE_START.finditer(text)
        if not ARTICLE_REFERENCE.match(text, m.start())
    ]


@dataclass(frozen=True)
class Sentence:
    text: str
    page: int
    words: int


@dataclass(frozen=True)
class Chunk:
    text: str
    page_start: int
    page_end: int


def split_sentences(text: str, page: int, max_words: int) -> list[Sentence]:
    """Split a page into sentences; sentences longer than `max_words` are cut.

    Line breaks inside a paragraph become spaces, because PDF lines end mid-sentence.

    Args:
        text: cleaned page text.
        page: 1-based page number.
        max_words: the longest sentence kept whole.

    Returns:
        The page's sentences, in order.
    """
    sentences = []
    for part in SENTENCE_END.split(text):
        words = part.split()
        for start in range(0, len(words), max_words):
            piece = words[start : start + max_words]
            if piece:
                sentences.append(Sentence(" ".join(piece), page, len(piece)))
    return sentences


def chunk_sentences(
    sentences: list[Sentence], target_words: int, overlap_words: int
) -> list[Chunk]:
    """Pack sentences into chunks of about `target_words`, overlapping by whole sentences.

    A chunk is closed once adding the next sentence would pass `target_words`. The
    next chunk starts with the trailing sentences of the previous one whose total
    length fits in `overlap_words`.

    Args:
        sentences: sentences of one document, in order.
        target_words: preferred chunk length in words.
        overlap_words: most words repeated from the previous chunk.

    Returns:
        The chunks, in order.
    """
    chunks: list[Chunk] = []
    current: list[Sentence] = []
    new_since_close = 0

    def close() -> None:
        chunks.append(Chunk(" ".join(s.text for s in current), current[0].page, current[-1].page))

    for sentence in sentences:
        size = sum(s.words for s in current)
        if current and new_since_close and size + sentence.words > target_words:
            close()
            kept: list[Sentence] = []
            for previous in reversed(current):
                if sum(s.words for s in kept) + previous.words > overlap_words:
                    break
                kept.insert(0, previous)
            current = kept
            new_since_close = 0
        current.append(sentence)
        new_since_close += 1
    if current and new_since_close:
        close()
    return chunks


def split_at_articles(sentences: list[Sentence], min_words: int = 0) -> list[list[Sentence]]:
    """Group sentences by legal article, cutting a sentence where an article starts.

    Args:
        sentences: sentences of one document, in order.
        min_words: an article shorter than this joins the next one, so that
            table-of-contents lines ("Article (49) .....") don't become passages.

    Returns:
        One list of sentences per article; text before the first article is its own
        group. A document without articles is a single group.
    """
    groups: list[list[Sentence]] = [[]]
    for sentence in sentences:
        starts = _article_starts(sentence.text)
        cuts = [0, *[p for p in starts if p > 0], len(sentence.text)]
        for i, (start, end) in enumerate(itertools.pairwise(cuts)):
            text = sentence.text[start:end].strip()
            if not text:
                continue
            new_article = (i > 0) or (0 in starts)
            if new_article and groups[-1]:
                groups.append([])
            groups[-1].append(Sentence(text, sentence.page, len(text.split())))
    merged: list[list[Sentence]] = []
    pending: list[Sentence] = []
    for group in groups:
        pending += group
        if pending and sum(s.words for s in pending) >= min_words:
            merged.append(pending)
            pending = []
    if pending:
        if merged:
            merged[-1] += pending
        else:
            merged.append(pending)
    return merged


def chunk_articles(
    sentences: list[Sentence], target_words: int, overlap_words: int, min_article_words: int = 0
) -> list[Chunk]:
    """Chunk each legal article separately, so no chunk spans two articles.

    Long articles are split like `chunk_sentences`, with overlap inside the article only.

    Args:
        sentences: sentences of one document, in order.
        target_words: preferred chunk length in words.
        overlap_words: most words repeated from the previous chunk of the same article.
        min_article_words: an article shorter than this joins the next one.

    Returns:
        The chunks, in order.
    """
    return [
        chunk
        for article in split_at_articles(sentences, min_article_words)
        for chunk in chunk_sentences(article, target_words, overlap_words)
    ]
