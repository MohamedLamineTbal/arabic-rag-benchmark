"""Tokenization for lexical retrieval."""

import re

# Arabic diacritics are combining marks, which \w does not match; they are kept
# inside tokens so turning the diacritics rule off does not split words apart.
TOKEN = re.compile("[\\w\u064b-\u065f\u0670\u06d6-\u06ed]+")


def tokenize(text: str) -> list[str]:
    """Split text into lowercase word tokens; punctuation is dropped.

    Args:
        text: already normalized text.

    Returns:
        The tokens, in order.
    """
    return [t.lower() for t in TOKEN.findall(text) if t != "_"]
