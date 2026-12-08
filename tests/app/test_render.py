from arag.app.logic import ResultRow
from arag.app.render import render_answers, render_generated_answer, render_results
from arag.generate.answer import Answer, Claim, load_answer_prompt
from arag.passages import Passage
from tests.conftest import PROJECT_ROOT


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


def _answer(**changes: object) -> Answer:
    fields: dict[str, object] = {
        "qid": "app", "system": "bm25", "question": "q", "lang": "ar", "context": ["d-p1"],
        "abstained": False, "claims": [Claim(text="مدة <x>", citations=["d-p1", "zz"])],
        "problems": [], "model": "m", "prompt_version": "answer-v1", "stop_reason": "end_turn",
        "input_tokens": 1, "output_tokens": 1, "cached": False,
    }  # fmt: skip
    fields.update(changes)
    return Answer.model_validate(fields)


def test_generated_answer_numbers_citations_and_lists_sources() -> None:
    prompt = load_answer_prompt(PROJECT_ROOT / "prompts" / "answer_v1.yaml")
    out = render_generated_answer(_answer(), prompt, [row("x", [])], {"d": "Labor Law"})
    assert 'dir="rtl"' in out
    assert "مدة &lt;x&gt;<sup>[1]</sup><sup>[2]</sup>" in out
    assert "[1] Labor Law, p. 2–3" in out
    assert "[2] zz (not one of the passages given)" in out
    assert "المصادر" in out


def test_generated_answer_abstains_or_reports_problems() -> None:
    prompt = load_answer_prompt(PROJECT_ROOT / "prompts" / "answer_v1.yaml")
    abstained = _answer(abstained=True, claims=[], lang="en")
    out = render_generated_answer(abstained, prompt, [], {})
    assert prompt.messages["abstained"]["en"] in out
    assert 'dir="ltr"' in out
    broken = _answer(claims=[], problems=["unparseable reply"])
    assert "No answer: unparseable reply" in render_generated_answer(broken, prompt, [], {})
