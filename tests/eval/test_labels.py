import pytest

from arag.eval.labels import map_relevance, word_overlap
from arag.eval.qrels import Question
from arag.passages import Passage


def passage(pid: str, doc: str, text: str) -> Passage:
    return Passage(
        passage_id=pid, doc_id=doc, lang="ar", page_start=1, page_end=1, text=text, flags=[]
    )


def test_word_overlap() -> None:
    assert word_overlap("a b c d", "b c") == 1.0  # the shorter text is contained
    assert word_overlap("a b", "c d") == 0.0
    assert word_overlap("", "a") == 0.0
    assert word_overlap("a b c d", "c d e f g h") == pytest.approx(2 / 4)
    assert word_overlap("a a b", "a c") == pytest.approx(1 / 2)  # counts repeated words


def test_map_relevance_keeps_documents_apart_and_reports_unmapped() -> None:
    labels = [passage("L1", "d1", "w1 w2 w3 w4"), passage("L2", "d1", "z1 z2")]
    passages = [
        passage("N1", "d1", "w1 w2"),
        passage("N2", "d1", "w3 w4 w5"),
        passage("N3", "d2", "w1 w2 w3 w4"),  # same words, other document
        passage("N4", "d1", "w4 q q q"),  # 1 of 4 shared: below the threshold
    ]
    questions = [
        Question(qid="q1", question="?", category="simple_ar", relevant=["L1"]),
        Question(qid="q2", question="?", category="simple_ar", relevant=["L1", "L2"]),
        Question(qid="q3", question="?", category="no_answer", relevant=[]),
    ]
    relevance, unmapped = map_relevance(questions, labels, passages, min_overlap=0.5)
    assert relevance == {"q1": [{"N1", "N2"}], "q2": [{"N1", "N2"}, set()]}
    assert unmapped == ["q2:L2"]
