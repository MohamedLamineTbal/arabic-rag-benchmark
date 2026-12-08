from arag.app.logic import ResultRow
from arag.app.render import render_answers, render_results
from arag.passages import Passage


def row(text: str, flags: list[str]) -> ResultRow:
    passage = Passage(
        passage_id="d-p1", doc_id="d", lang="ar", page_start=2, page_end=3, text=text, flags=flags
    )
    return ResultRow(rank=1, score=0.5, passage=passage)


def test_render_escapes_text_and_marks_direction() -> None:
    out = render_results("<b>bm25</b>", [row("الأجر <script>x</script>", [])], 600)
    assert "<script>" not in out
    assert "&lt;script&gt;" in out
    assert "&lt;b&gt;bm25&lt;/b&gt;" in out
    assert 'dir="auto"' in out
    assert "الأجر" in out


def test_render_shows_flags_pages_and_truncates() -> None:
    out = render_results("bm25", [row("ا" * 50, ["swapped_lam_alef"])], 10)
    assert "letters swapped in extraction" in out
    assert "2–3" in out
    assert "ا" * 11 not in out


def test_render_empty() -> None:
    assert "No passages found" in render_results("dense", [], 600)


def test_answers_show_title_and_page_only() -> None:
    out = render_answers([row("الأجر <b>", ["swapped_lam_alef"])], {"d": "Labor Law"}, 600)
    assert "Labor Law" in out
    assert "Page 2–3" in out
    assert "&lt;b&gt;" in out
    assert 'dir="auto"' in out
    for detail in ("d-p1", "score", "swapped", "letters swapped", "ar ·"):
        assert detail not in out


def test_answers_fall_back_to_doc_id_and_handle_no_results() -> None:
    assert ">d<" in render_answers([row("x", [])], {}, 600)
    assert "No matching passages" in render_answers([], {}, 600)
