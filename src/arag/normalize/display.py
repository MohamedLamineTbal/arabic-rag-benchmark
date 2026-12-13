"""Text as shown to people: the extracted text with the PDF lam-alef swap repaired.

Retrieval and evaluation never use this. It only changes what the screen shows, so
readers see الإجازة where the PDF text layer holds اإلجازة (decision 021). The original
extracted text is always kept and returned next to it.
"""

from collections.abc import Collection

from arag.ingest.quality import FLAG_SWAPPED_LAM_ALEF
from arag.normalize.rules import repair_lam_alef


def display_text(text: str, flags: Collection[str]) -> str:
    """Return the text to show for a passage or page.

    Args:
        text: the extracted text.
        flags: the passage's or page's quality flags.

    Returns:
        The text with the lam-alef swap repaired when the text is flagged for it,
        else the text unchanged.
    """
    if FLAG_SWAPPED_LAM_ALEF in flags:
        return repair_lam_alef(text)
    return text
