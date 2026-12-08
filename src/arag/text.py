"""Small script-level helpers shared by ingestion, normalization and retrieval."""

import re

ARABIC_LETTERS = "ء-يٱ-ۓۺ-ۿ"
ARABIC_WORD = re.compile(rf"[{ARABIC_LETTERS}ـً-ٰٟ]+")
LATIN_WORD = re.compile(r"[A-Za-z]+")
PRESENTATION_FORMS = re.compile(r"[ﭐ-﷿ﹰ-﻿]")
PRIVATE_USE = re.compile(r"[-]")
WORD = re.compile(r"\S+")


def count_words(text: str) -> int:
    """Return the number of whitespace-separated words."""
    return len(WORD.findall(text))


def script_counts(text: str) -> tuple[int, int]:
    """Return (Arabic-script words, Latin-script words) in the text."""
    return len(ARABIC_WORD.findall(text)), len(LATIN_WORD.findall(text))
