"""Hand-computed checks of the answer metrics that need no model."""

import pytest

from arag.eval.answer_metrics import abstention_correct, citation_precision, citation_recall
from arag.generate.answer import Answer, Claim


def answer(
    claims: list[list[str]] | None = None, abstained: bool = False, context: list[str] | None = None
) -> Answer:
    """An answer whose claims cite the given ids."""
    return Answer(
        qid="q",
        system="bm25",
        question="?",
        lang="ar",
        context=context or ["p1", "p2", "p3", "p4", "p5"],
        abstained=abstained,
        claims=[Claim(text=f"c{i}", citations=c) for i, c in enumerate(claims or [])],
        problems=[],
        model="m",
        prompt_version="v",
        stop_reason="end_turn",
        input_tokens=0,
        output_tokens=0,
        cached=False,
    )


def test_abstention_on_no_answer_and_answerable_questions() -> None:
    assert abstention_correct(answer(abstained=True), "no_answer") == 1.0
    assert abstention_correct(answer([["p1"]]), "no_answer") == 0.0
    assert abstention_correct(answer([["p1"]]), "simple_ar") == 1.0
    assert abstention_correct(answer(abstained=True), "simple_ar") == 0.0


def test_a_broken_reply_is_neither_answer_nor_abstention() -> None:
    broken = answer()  # no claims, did not abstain
    assert abstention_correct(broken, "no_answer") == 0.0
    assert abstention_correct(broken, "simple_ar") == 0.0


def test_citation_precision_by_hand() -> None:
    # Cites p1, p2, p9 (p9 was not given); only p1 is labelled: 1 of 3.
    a = answer([["p1", "p2"], ["p1", "p9"]])
    assert citation_precision(a, {"p1"}, "simple_ar") == pytest.approx(1 / 3)
    assert citation_precision(a, {"p1", "p2"}, "simple_ar") == pytest.approx(2 / 3)


def test_citation_precision_with_label_groups() -> None:
    # Labels mapped from another chunking: a cited id counts when it is in any group.
    a = answer([["p1", "p2", "p3"]])
    assert citation_precision(a, [{"p1", "p7"}, {"p3"}], "simple_ar") == pytest.approx(2 / 3)


def test_citation_precision_does_not_apply_without_citations() -> None:
    assert citation_precision(answer(abstained=True), {"p1"}, "simple_ar") is None
    assert citation_precision(answer([[]]), {"p1"}, "simple_ar") is None
    assert citation_precision(answer([["p1"]]), set(), "no_answer") is None


def test_citation_recall_by_hand() -> None:
    a = answer([["p1"], ["p3"]])
    assert citation_recall(a, {"p1", "p2"}, "multi_passage") == 0.5
    assert citation_recall(a, {"p1", "p3"}, "multi_passage") == 1.0
    assert citation_recall(a, [{"p2", "p3"}, {"p4"}], "multi_passage") == 0.5


def test_citation_recall_is_zero_when_not_answered_and_none_for_no_answer() -> None:
    assert citation_recall(answer(abstained=True), {"p1"}, "simple_ar") == 0.0
    assert citation_recall(answer(abstained=True), set(), "no_answer") is None
