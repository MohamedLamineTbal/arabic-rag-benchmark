from arag.eval.judge import Judgment
from arag.eval.judge_sample import labelling_sheet, sample_decisions
from arag.eval.qrels import Question
from tests.eval.test_answer_eval import judgment
from tests.eval.test_answer_metrics import answer
from tests.retrievers.helpers import corpus


def _many() -> list[Judgment]:
    rows = []
    for i in range(6):
        for metric in ("faithfulness", "correctness"):
            for lang in ("ar", "en"):
                rows.append(
                    judgment("bm25", f"q{i}", metric, True, 0 if metric == "faithfulness" else None)
                    .model_copy(update={"decision_id": f"{metric}-{lang}-{i}", "lang": lang})
                )  # fmt: skip
    return rows


def test_sample_takes_turns_across_metric_and_language() -> None:
    picked = sample_decisions(_many(), set(), 8, seed=7)
    assert len(picked) == 8
    strata = [(j.metric, j.lang) for j in picked]
    for key in {(m, lang) for m in ("faithfulness", "correctness") for lang in ("ar", "en")}:
        assert strata.count(key) == 2


def test_sample_is_seeded_unique_and_skips_labelled_and_rule_decisions() -> None:
    rows = _many()
    rows.append(rows[0])  # the same decision under another system
    rows.append(rows[1].model_copy(update={"decision_id": "rule", "source": "rule"}))
    rows.append(rows[1].model_copy(update={"decision_id": "unreadable", "verdict": None}))
    first = sample_decisions(rows, {"correctness-ar-0"}, 100, seed=7)
    assert first == sample_decisions(rows, {"correctness-ar-0"}, 100, seed=7)
    ids = [j.decision_id for j in first]
    assert len(ids) == len(set(ids)) == 23  # 24 decisions, one already labelled
    assert not {"rule", "unreadable", "correctness-ar-0"} & set(ids)
    assert sample_decisions(rows, set(), 5, seed=8) != sample_decisions(rows, set(), 5, seed=7)


def test_sheet_hides_the_verdict_and_shows_what_was_judged() -> None:
    passages = {p.passage_id: p for p in corpus()}
    a = answer([["p3"]]).model_copy(update={"qid": "q1"})
    question = Question(
        qid="q1", question="How long?", category="simple_ar", relevant=["p3"], answer="21 days"
    )
    faith = judgment("bm25", "q1", "faithfulness", True, 0)
    correct = judgment("bm25", "q1", "correctness", False, None)
    rows = labelling_sheet([faith, correct], [a], {"q1": question}, passages)
    assert rows[0]["label"] is None and rows[1]["label"] is None
    assert all("verdict" not in r and "reason" not in r for r in rows)
    assert rows[0]["claim"] == "c0"
    assert passages["p3"].text in rows[0]["passages"]
    assert (rows[1]["reference"], rows[1]["answer"]) == ("21 days", "c0")
    assert rows[0]["decision_id"] == faith.decision_id
