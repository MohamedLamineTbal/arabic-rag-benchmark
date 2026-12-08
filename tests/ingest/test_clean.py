from arag.ingest.clean import (
    clean_pages,
    drop_page_numbers,
    find_repeated_lines,
    rejoin_hyphenated,
    tidy_whitespace,
)


def _page(i: int) -> str:
    body = "\n".join(f"body line {j}" for j in range(4))
    return f"Example Co. Handbook\nArticle {i}\n{body}\nArticle {i} ends\nPage {i}"


PAGES = [_page(i) for i in range(1, 6)]


def test_repeated_lines_ignore_digits_and_body() -> None:
    keys = find_repeated_lines(PAGES, min_page_share=0.5, min_pages=4, edge_lines=1)
    assert keys == {"Example Co. Handbook", "Page #"}


def test_short_documents_keep_every_line() -> None:
    assert find_repeated_lines(PAGES[:3], 0.5, min_pages=4, edge_lines=1) == set()


def test_drop_page_numbers_keeps_text_with_numbers() -> None:
    assert drop_page_numbers("12\n- ٣ -\nArticle 12 applies") == "Article 12 applies"


def test_rejoin_hyphenated_only_english_lowercase() -> None:
    assert rejoin_hyphenated("evalu-\nation") == "evaluation"
    assert rejoin_hyphenated("Saudi-\nArabia") == "Saudi-\nArabia"


def test_tidy_whitespace() -> None:
    assert tidy_whitespace("  a   b \n\n\n\n c ") == "a b\n\nc"


def test_clean_pages_removes_headers_and_page_numbers_only() -> None:
    cleaned = clean_pages(PAGES, True, 0.5, 4, edge_lines=1, rejoin=True)
    assert cleaned[0].splitlines()[0] == "Article 1"
    assert cleaned[0].splitlines()[-1] == "Article 1 ends"


def test_clean_pages_can_keep_everything() -> None:
    cleaned = clean_pages(PAGES, False, 0.5, 4, edge_lines=1, rejoin=False)
    assert cleaned[0] == PAGES[0]
