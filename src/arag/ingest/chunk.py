"""Split cleaned pages into overlapping passages along sentence boundaries."""

import re
from dataclasses import dataclass

# A sentence ends at terminal punctuation followed by space, or at a blank line.
# Right-to-left PDFs often move the full stop to the start of the next line
# (".يحق"), so whitespace before punctuation glued to a word also ends one.
SENTENCE_END = re.compile(r"(?<=[.!?؟۔])\s+|\n\s*\n|\s+(?=[.!?؟۔][^\s.!?؟۔])")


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
