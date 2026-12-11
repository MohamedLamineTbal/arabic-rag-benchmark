"""Which corpus each question is searched in."""

from arag.eval.qrels import Question
from arag.eval.runner import run_system
from arag.retrievers.base import Hit


class FixedRetriever:
    """Returns the same ranking for every query."""

    def __init__(self, ids: list[str]) -> None:
        self.ids = ids

    def search(self, query: str, k: int) -> list[Hit]:
        return [Hit(passage_id=pid, score=1.0, rank=i) for i, pid in enumerate(self.ids[:k], 1)]


def _q(qid: str, category: str, relevant: list[str]) -> Question:
    return Question.model_validate(
        {"qid": qid, "question": "?", "category": category, "relevant": relevant}
    )


def test_cross_lingual_questions_search_their_answer_language() -> None:
    whole = FixedRetriever(["ar1", "en1"])  # the Arabic version ranks first
    english = FixedRetriever(["en1"])
    arabic = FixedRetriever(["ar1"])
    questions = [
        _q("q1", "ar_to_en", ["en1"]),
        _q("q2", "en_to_ar", ["ar1"]),
        _q("q3", "simple_ar", ["en1"]),
    ]
    relevance = {"q1": {"en1"}, "q2": {"ar1"}, "q3": {"en1"}}
    rows = run_system("s", whole, questions, relevance, 10, [1], {"en": english, "ar": arabic})
    assert [r.ranked for r in rows] == [["en1"], ["ar1"], ["ar1", "en1"]]
    assert [r.metrics["hit@1"] for r in rows] == [1.0, 1.0, 0.0]


def test_without_targeted_retrievers_everything_searches_the_whole_corpus() -> None:
    whole = FixedRetriever(["ar1", "en1"])
    rows = run_system("s", whole, [_q("q1", "ar_to_en", ["en1"])], {"q1": {"en1"}}, 10, [1])
    assert rows[0].ranked == ["ar1", "en1"]
