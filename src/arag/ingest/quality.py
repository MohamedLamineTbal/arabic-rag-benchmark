"""Flag pages whose extracted text is empty, reversed, broken or has swapped ligatures."""

import re
from dataclasses import dataclass, field

from arag.config import QualityConfig
from arag.text import ARABIC_WORD, PRESENTATION_FORMS, PRIVATE_USE

COMMON_ARABIC = frozenset({"في", "من", "على", "إلى", "التي", "الذي", "أن", "عن", "هذه", "بين"})
REVERSED_ARABIC = frozenset(word[::-1] for word in COMMON_ARABIC)

# The lam-alef ligature (لا لأ لإ لآ) extracted in the wrong order shows up as a
# word starting with an alef followed by "ال", which Arabic spelling never has.
SWAPPED_LAM_ALEF = re.compile(r"^[وفبكل]?ا[اأإآ]ل")
CORRECT_LAM_ALEF = re.compile(r"^[وفبكل]?ال[اأإآ]")

FLAG_EMPTY = "empty"
FLAG_REVERSED = "reversed"
FLAG_BROKEN = "broken"
FLAG_SWAPPED_LAM_ALEF = "swapped_lam_alef"


@dataclass(frozen=True)
class PageQuality:
    """Quality flags and the counts behind them for one page."""

    flags: tuple[str, ...]
    stats: dict[str, int] = field(default_factory=dict)


def _share(part: int, total: int) -> float:
    return part / total if total else 0.0


def assess_page(text: str, cfg: QualityConfig) -> PageQuality:
    """Return the quality flags of one page's extracted text.

    Args:
        text: the extracted page text.
        cfg: thresholds.

    Returns:
        The flags, with the counts that triggered them.
    """
    chars = "".join(text.split())
    words = ARABIC_WORD.findall(text)
    stats = {
        "chars": len(chars),
        "arabic_words": len(words),
        "common_hits": sum(w in COMMON_ARABIC for w in words),
        "reversed_hits": sum(w in REVERSED_ARABIC for w in words),
        "odd_chars": len(PRESENTATION_FORMS.findall(chars))
        + len(PRIVATE_USE.findall(chars))
        + chars.count("�"),
        "lam_alef_swapped": sum(bool(SWAPPED_LAM_ALEF.match(w)) for w in words),
        "lam_alef_correct": sum(bool(CORRECT_LAM_ALEF.match(w)) for w in words),
    }
    flags = []
    if stats["chars"] < cfg.empty_max_chars:
        flags.append(FLAG_EMPTY)
    direction_hits = stats["common_hits"] + stats["reversed_hits"]
    if (
        direction_hits >= cfg.reversed_min_matches
        and _share(stats["reversed_hits"], direction_hits) > cfg.reversed_max_share
    ):
        flags.append(FLAG_REVERSED)
    if _share(stats["odd_chars"], stats["chars"]) > cfg.broken_max_share:
        flags.append(FLAG_BROKEN)
    lam_alef = stats["lam_alef_swapped"] + stats["lam_alef_correct"]
    if lam_alef and stats["lam_alef_swapped"] > stats["lam_alef_correct"]:
        flags.append(FLAG_SWAPPED_LAM_ALEF)
    return PageQuality(flags=tuple(flags), stats=stats)
