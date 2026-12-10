import json
from pathlib import Path

from arag.eval.qrels import (
    CATEGORIES,
    Question,
    check_pairs,
    check_questions,
    load_questions,
    twin_pairs,
)


def _q(
    qid: str,
    category: str = "simple_ar",
    relevant: list[str] | None = None,
    pair: str | None = None,
) -> Question:
    return Question.model_validate(
        {
            "qid": qid,
            "question": "سؤال",
            "category": category,
            "relevant": ["p1"] if relevant is None else relevant,
            "pair": pair,
        }
    )


def test_categories_are_the_fixed_list() -> None:
    assert len(CATEGORIES) == 9
    assert "no_answer" in CATEGORIES


def test_valid_questions_have_no_problems() -> None:
    questions = [_q("q1"), _q("q2", "no_answer", [])]
    assert check_questions(questions, {"p1"}) == []


def test_every_problem_is_reported() -> None:
    questions = [
        _q("q1"),
        _q("q1"),  # repeated id
        _q("q2", "no_answer", ["p1"]),  # no_answer with labels
        _q("q3", "paraphrase", []),  # answerable without labels
        _q("q4", relevant=["p1", "p1"]),  # listed twice
        _q("q5", relevant=["gone"]),  # unknown passage
    ]
    problems = check_questions(questions, {"p1"})
    assert len(problems) == 5
    assert any("unknown passage ids ['gone']" in p for p in problems)


def test_load_reports_bad_lines_with_numbers(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    good = {"qid": "q1", "question": "x", "category": "simple_ar", "relevant": ["p1"]}
    bad_category = {**good, "qid": "q2", "category": "typo"}
    path.write_text(
        json.dumps(good) + "\n\nnot json\n" + json.dumps(bad_category) + "\n", encoding="utf-8"
    )
    questions, problems = load_questions(path)
    assert [q.qid for q in questions] == ["q1"]
    assert [p.split(":")[0] for p in problems] == ["line 3", "line 4"]


def test_reference_answer_is_optional_and_checked() -> None:
    def with_answer(qid: str, category: str, answer: str) -> Question:
        relevant = [] if category == "no_answer" else ["p1"]
        return _q(qid, category, relevant).model_copy(update={"answer": answer})

    assert _q("q0").answer is None
    questions = [
        with_answer("q1", "simple_ar", "21 يوما"),
        with_answer("q2", "simple_ar", "  "),
        with_answer("q3", "no_answer", "x"),
    ]
    assert check_questions(questions, {"p1"}) == [
        "q2: blank reference answer (leave the field out instead)",
        "q3: no_answer question has a reference answer",
    ]


def test_reference_answer_loads_from_the_file(tmp_path: Path) -> None:
    path = tmp_path / "q.jsonl"
    row = {"qid": "q1", "question": "س", "category": "simple_ar", "relevant": ["p1"],
           "answer": "واحد وعشرون يوما"}  # fmt: skip
    path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    questions, problems = load_questions(path)
    assert problems == []
    assert questions[0].answer == "واحد وعشرون يوما"


def test_pair_is_optional_and_absent_from_old_lines() -> None:
    line = {"qid": "q1", "question": "x", "category": "simple_ar", "relevant": ["p1"]}
    assert Question.model_validate(line).pair is None


def test_valid_pairs_from_either_side_or_both() -> None:
    questions = [
        _q("s1"),
        _q("x1", "ar_to_en", pair="s1"),  # only the cross-lingual side names the twin
        _q("s2", pair="x2"),  # only the twin names the cross-lingual question
        _q("x2", "en_to_ar"),
        _q("s3", pair="x3"),  # both name each other
        _q("x3", "en_to_ar", pair="s3"),
        _q("x4", "ar_to_en"),  # unpaired cross-lingual questions are allowed
    ]
    assert check_pairs(questions) == []
    assert check_questions(questions, {"p1"}) == []
    assert twin_pairs(questions) == {
        "ar_to_en": [("x1", "s1")],
        "en_to_ar": [("x2", "s2"), ("x3", "s3")],
    }


def test_every_pair_problem_is_reported() -> None:
    questions = [
        _q("a", "ar_to_en", pair="a"),  # itself
        _q("b", "ar_to_en", pair="missing"),  # twin does not exist
        _q("c", "ar_to_en", pair="d"),  # twin names someone else
        _q("d", pair="e"),
        _q("e", "en_to_ar"),
        _q("f", "ar_to_en", pair="g"),  # two cross-lingual questions
        _q("g", "en_to_ar"),
        _q("h", "paraphrase", pair="s"),  # twin pair needs a cross-lingual side
        _q("s"),
        _q("i", "ar_to_en", pair="t"),  # t ends up in two pairs
        _q("j", "en_to_ar", pair="t"),
        _q("t"),
    ]
    problems = check_pairs(questions)
    assert [p.split(":")[0] for p in problems] == ["a", "b", "c", "f", "h", "t"]
    assert "names the question itself" in problems[0]
    assert "not a question in the file" in problems[1]
    assert "must name each other" in problems[2]
    assert "ar_to_en with en_to_ar" in problems[3]
    assert "paraphrase with simple_ar" in problems[4]
    assert "more than one pair ['i', 'j']" in problems[5]
    assert check_questions(questions, {"p1"})[-6:] == problems
