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

# Characters that can sit inside a word: letters, digits, and the diacritics the
# tokenizer keeps. A word starts where the previous character is none of these.
WORD_START = "(?<![\\w\u064b-\u065f\u0670])"
WORD_END = "(?![\\w\u064b-\u065f\u0670])"
# The lam-alef ligature extracted in the wrong order: the article ال before an
# alef (الأ الإ الآ الا) comes out as األ اإل اآل اال, optionally after a one-letter
# proclitic. This is the pattern ingest/quality.py flags as swapped_lam_alef;
# Arabic spelling never starts a word with an alef followed by another alef.
SWAPPED_ARTICLE = re.compile(WORD_START + "([وفبكل]?)ا([اأإآ])ل")
# The same swap turns the words لا and إلا into ال and إال (also after و or ف).
# Neither stands alone as a word in correct Arabic: the article is always attached.
SWAPPED_LA = re.compile(WORD_START + "([وف]?إ?)ال" + WORD_END)
# The definite article with the light proclitics that attach to it (و ف ب ك, and
# ل, which merges with the article into لل). Longest first so وال wins over ال.
# Letters only: tatweel (U+0640) does not count, so الـي (إلى stretched) is kept.
# A tatweel right after the article goes with it (الـمادة → مادة).
ARABIC_LETTER = "[\u0621-\u063a\u0641-\u064a]"
ARTICLE_PREFIX = re.compile(
    WORD_START + "(?:[وفبك]?ال|[وف]?لل)ـ*(?=(?:ـ*" + ARABIC_LETTER + "){2})"
)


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


def repair_lam_alef(text: str) -> str:
    """Put back the lam-alef order swapped by PDF extraction at the start of a word.

    Two unambiguous forms are repaired: the article before an alef (األجر → الأجر,
    باأللفاظ → بالألفاظ, االلتزام → الالتزام), since no Arabic word starts with two
    alefs; and the whole words ال and إال (→ لا, إلا), since the article never stands
    alone. Swaps inside a word (خالل for خلال) are left alone, because the same
    letters also spell real words (العمال).
    """
    text = SWAPPED_ARTICLE.sub(r"\1ال\2", text)
    return SWAPPED_LA.sub(r"\1لا", text)


def strip_article_prefix(text: str) -> str:
    """Remove the definite article and its light proclitics from Arabic words.

    ال وال فال بال كال لل ولل فلل are removed when at least two letters remain
    (الإجازة → إجازة, والأجر → أجر, للعامل → عامل; الى stays). This is a light
    prefix rule, not a stemmer: suffixes and other prefixes are kept.
    """
    return ARTICLE_PREFIX.sub("", text)


# Order matters only where rules touch the same characters: diacritics and
# tatweel go first so letters joined by them are seen as neighbours; lam-alef
# repair comes before the article is stripped, so repaired words lose it too.
RULES: dict[str, Callable[[str], str]] = {
    "diacritics": remove_diacritics,
    "tatweel": remove_tatweel,
    "lam_alef": repair_lam_alef,
    "alef": normalize_alef,
    "ta_marbuta": normalize_ta_marbuta,
    "alef_maqsura": normalize_alef_maqsura,
    "digits": normalize_digits,
    "prefixes": strip_article_prefix,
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
