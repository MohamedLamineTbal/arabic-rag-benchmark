"""Tag text as Arabic, English or mixed from the scripts of its words."""

from typing import Literal

from arag.text import script_counts

Lang = Literal["ar", "en", "mixed"]


def detect_lang(text: str, fallback: Lang, mixed_min_share: float, min_words: int) -> Lang:
    """Return `ar`, `en` or `mixed` for a passage.

    Args:
        text: the passage text.
        fallback: the document's language, used for short passages.
        mixed_min_share: the minority script's share of words at or above which
            the passage is mixed.
        min_words: passages with fewer script words take `fallback`.

    Returns:
        The language tag.
    """
    arabic, latin = script_counts(text)
    total = arabic + latin
    if total < min_words or total == 0:
        return fallback
    if min(arabic, latin) / total >= mixed_min_share:
        return "mixed"
    return "ar" if arabic > latin else "en"
