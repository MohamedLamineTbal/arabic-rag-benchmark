"""Arabic normalization rules, one function per rule, each switchable in the config.

The same normalization is applied to queries and passages. Original text is
never replaced: retrievers normalize a copy.
"""

import re
from collections.abc import Callable

from arag.config import NormalizationConfig

ALEF_VARIANTS = re.compile("[أإآٱ]")
DIACRITICS = re.compile("[ً-ٰٟۖ-ۭ]")
TATWEEL = "ـ"
ARABIC_INDIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def normalize_alef(text: str) -> str:
    """Map alef variants (أ إ آ ٱ) to bare alef (ا)."""
    return ALEF_VARIANTS.sub("ا", text)


def normalize_ta_marbuta(text: str) -> str:
    """Map ta marbuta (ة) to ha (ه)."""
    return text.replace("ة", "ه")


def normalize_alef_maqsura(text: str) -> str:
    """Map alef maqsura (ى) to ya (ي)."""
    return text.replace("ى", "ي")


def remove_diacritics(text: str) -> str:
    """Remove harakat, tanween, shadda, sukun, dagger alef and Quranic marks."""
    return DIACRITICS.sub("", text)


def remove_tatweel(text: str) -> str:
    """Remove the tatweel (ـ) used to stretch words."""
    return text.replace(TATWEEL, "")


def normalize_digits(text: str) -> str:
    """Map Arabic-Indic and Persian digits to 0-9."""
    return text.translate(ARABIC_INDIC_DIGITS)


# Order matters only where rules touch the same characters: diacritics and
# tatweel go first so letters joined by them are seen as neighbours.
RULES: dict[str, Callable[[str], str]] = {
    "diacritics": remove_diacritics,
    "tatweel": remove_tatweel,
    "alef": normalize_alef,
    "ta_marbuta": normalize_ta_marbuta,
    "alef_maqsura": normalize_alef_maqsura,
    "digits": normalize_digits,
}


def normalize(text: str, cfg: NormalizationConfig) -> str:
    """Apply every rule switched on in `cfg`.

    Args:
        text: text to normalize (query or passage).
        cfg: which rules are on.

    Returns:
        The normalized text.
    """
    for name, rule in RULES.items():
        if getattr(cfg, name):
            text = rule(text)
    return text
