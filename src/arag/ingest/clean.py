"""Remove repeated headers and footers, rejoin hyphenated words and tidy whitespace."""

import re
from collections import Counter

DIGITS = re.compile(r"[0-9٠-٩۰-۹]+")
HYPHEN_BREAK = re.compile(r"([A-Za-z])-\n([a-z])")
SPACES = re.compile(r"[ \t ]+")
BLANK_LINES = re.compile(r"\n{3,}")


def _line_key(line: str) -> str:
    """Return a line with digits masked, so "Page 3" and "Page 4" count as the same line."""
    return DIGITS.sub("#", " ".join(line.split()))


def _edge_lines(page: str, edge_lines: int) -> list[tuple[int, str]]:
    """Return (index, line) for the first and last `edge_lines` non-empty lines of a page."""
    lines = [(i, line) for i, line in enumerate(page.splitlines()) if line.strip()]
    if len(lines) <= 2 * edge_lines:
        return lines
    return lines[:edge_lines] + lines[-edge_lines:]


def find_repeated_lines(
    pages: list[str], min_page_share: float, min_pages: int, edge_lines: int
) -> set[str]:
    """Return keys of lines at the top or bottom of more than `min_page_share` of the pages.

    Only the first and last `edge_lines` lines of a page are candidates, so a
    repeated line in the body, such as "Article 12", is never taken for a header.

    Args:
        pages: page texts.
        min_page_share: share of pages above which a line is a header or footer.
        min_pages: documents with fewer pages keep every line.
        edge_lines: how many lines at each end of a page can be headers or footers.

    Returns:
        The repeated line keys (digits masked).
    """
    if len(pages) < min_pages:
        return set()
    counts: Counter[str] = Counter()
    for page in pages:
        counts.update({_line_key(line) for _, line in _edge_lines(page, edge_lines)})
    return {key for key, n in counts.items() if n / len(pages) > min_page_share}


def remove_lines(page: str, keys: set[str], edge_lines: int) -> str:
    """Drop the top and bottom lines of a page whose key is in `keys`."""
    drop = {i for i, line in _edge_lines(page, edge_lines) if _line_key(line) in keys}
    return "\n".join(line for i, line in enumerate(page.splitlines()) if i not in drop)


def drop_page_numbers(page: str) -> str:
    """Drop lines that hold only a number, such as a page number."""
    return "\n".join(line for line in page.splitlines() if DIGITS.sub("", line).strip(" -–—|"))


def rejoin_hyphenated(text: str) -> str:
    """Rejoin English words split by a hyphen at a line end ("evalu-\\nation")."""
    return HYPHEN_BREAK.sub(r"\1\2", text)


def tidy_whitespace(text: str) -> str:
    """Collapse runs of spaces, strip line ends and limit blank lines to one."""
    lines = [SPACES.sub(" ", line).strip() for line in text.splitlines()]
    return BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()


def clean_pages(
    pages: list[str],
    remove_headers_footers: bool,
    min_page_share: float,
    min_pages: int,
    edge_lines: int,
    rejoin: bool,
) -> list[str]:
    """Clean every page of one document.

    Args:
        pages: page texts of one document.
        remove_headers_footers: whether to drop repeated lines and page numbers.
        min_page_share: see `find_repeated_lines`.
        min_pages: see `find_repeated_lines`.
        edge_lines: see `find_repeated_lines`.
        rejoin: whether to rejoin hyphenated English words.

    Returns:
        Cleaned page texts, same length and order.
    """
    keys = (
        find_repeated_lines(pages, min_page_share, min_pages, edge_lines)
        if remove_headers_footers
        else set()
    )
    cleaned = []
    for page in pages:
        text = page
        if remove_headers_footers:
            text = drop_page_numbers(remove_lines(text, keys, edge_lines))
        if rejoin:
            text = rejoin_hyphenated(text)
        cleaned.append(tidy_whitespace(text))
    return cleaned
