import csv
import json
from pathlib import Path

import pytest

from arag.eval.answer_eval import (
    faithfulness_score,
    judge_counts,
    score_answers,
    summarize_answer_scores,
    write_answer_scores,
)
from arag.eval.judge import Judgment
from arag.eval.qrels import Question
from tests.eval.test_answer_metrics import answer

QUESTIONS = {
    "q1": Question(qid="q1", question="?", category="simple_ar", relevant=["p1"], answer="x"),
    "q2": Question(qid="q2", question="?", category="simple_ar", relevant=["p2"]),
    "q3": Question(qid="q3", question="?", category="no_answer", relevant=[]),
}
RELEVANCE: dict[str, set[str] | list[set[str]]] = {"q1": {"p1"}, "q2": {"p2"}, "q3": set()}


def _answers(system: str, cite: str) -> list:
    return [
        answer([[cite], ["p5"]]).model_copy(update={"qid": "q1", "system": system}),
        answer(abstained=True).model_copy(update={"qid": "q2", "system": system}),
        answer(abstained=True).model_copy(update={"qid": "q3", "system": system}),
    ]


def judgment(
    system: str, qid: str, metric: str, verdict: bool | None, index: int | None
) -> Judgment:
    return Judgment(
        decision_id=f"{system}{qid}{metric}{index}", metric=metric, qid=qid, system=system,
        lang="ar", claim_index=index, verdict=verdict, source="judge", reason="",
        model="j", prompt_version="judge-v1", cached=False,
    )  # fmt: skip


def test_faithfulness_score_ignores_unreadable_verdicts() -> None:
    js = [judgment("s", "q", "faithfulness", v, i) for i, v in enumerate([True, False, None])]
    assert faithfulness_score(js) == 0.5
    assert faithfulness_score([]) is None


def test_scores_without_a_judge_leave_judged_metrics_out() -> None:
    scores = score_answers({"bm25": _answers("bm25", "p1")}, QUESTIONS, RELEVANCE, None)
    q1, q2, q3 = (r.values for r in scores["bm25"])
    assert q1 == {"abstention_accuracy": 1.0, "citation_precision": 0.5, "citation_recall": 1.0}
    assert q2 == {"abstention_accuracy": 0.0, "citation_precision": None, "citation_recall": 0.0}
    assert q3 == {"abstention_accuracy": 1.0, "citation_precision": None, "citation_recall": None}


def test_scores_with_a_judge() -> None:
    judgments = [
        judgment("bm25", "q1", "faithfulness", True, 0),
        judgment("bm25", "q1", "faithfulness", False, 1),
        judgment("bm25", "q1", "correctness", True, None),
    ]
    scores = score_answers({"bm25": _answers("bm25", "p1")}, QUESTIONS, RELEVANCE, judgments)
    q1, q2, _ = (r.values for r in scores["bm25"])
    assert (q1["faithfulness"], q1["correctness"]) == (0.5, 1.0)
    assert (q2["faithfulness"], q2["correctness"]) == (None, None)


def test_summary_intervals_per_category_and_paired_comparison() -> None:
    answers = {"bm25": _answers("bm25", "p1"), "hybrid": _answers("hybrid", "p9")}
    scores = score_answers(answers, QUESTIONS, RELEVANCE, None)
    summary = summarize_answer_scores(scores, "bm25", 200, 0.95, 42)
    assert summary["metrics"] == ["abstention_accuracy", "citation_precision", "citation_recall"]
    bm25 = summary["systems"]["bm25"]  # type: ignore[index]
    overall = bm25["overall"]
    assert overall["abstention_accuracy"]["mean"] == pytest.approx(2 / 3)
    assert overall["abstention_accuracy"]["n"] == 3
    assert overall["citation_precision"]["n"] == 1  # only q1 answered with citations
    assert overall["citation_recall"]["mean"] == 0.5  # q1: 1.0, q2 abstained: 0.0
    assert bm25["per_category"]["no_answer"]["abstention_accuracy"]["mean"] == 1.0
    assert bm25["per_category"]["no_answer"]["citation_recall"]["n"] == 0
    diff = summary["comparisons_vs_baseline"]["hybrid"]["citation_precision"]  # type: ignore[index]
    assert diff["mean"] == -0.5  # hybrid cites p9 instead of p1 on q1
    assert diff["n"] == 1
    again = summarize_answer_scores(scores, "bm25", 200, 0.95, 42)
    assert json.dumps(again) == json.dumps(summary)  # seeded; NaN != NaN, so compare text


def test_answer_scores_csv_keeps_every_row(tmp_path: Path) -> None:
    scores = score_answers({"bm25": _answers("bm25", "p1")}, QUESTIONS, RELEVANCE, None)
    path = tmp_path / "answer_scores.csv"
    write_answer_scores(path, scores)
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [r["qid"] for r in rows] == ["q1", "q2", "q3"]
    assert rows[0]["cited"] == "p1 p5"
    assert rows[0]["citation_precision"] == "0.500000"
    assert rows[2]["citation_precision"] == ""
    assert rows[1]["abstained"] == "1"


def test_judge_counts() -> None:
    js = [
        judgment("s", "q", "faithfulness", True, 0),
        judgment("s", "q", "faithfulness", None, 1),
        judgment("s", "q", "correctness", False, None).model_copy(
            update={"source": "rule", "model": None}
        ),
    ]
    assert judge_counts(js) == {
        "faithfulness": {"judge": 2, "rule": 0, "unreadable": 1, "new_calls": 2},
        "correctness": {"judge": 0, "rule": 1, "unreadable": 0, "new_calls": 0},
    }
