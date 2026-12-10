"""Agreement statistics checked by hand, and matching judge decisions to human labels."""

import json
import math
from pathlib import Path

import numpy as np
import pytest

from arag.eval.agreement import (
    HumanLabel,
    cohen_kappa,
    judge_agreement,
    load_human_labels,
    percent_agreement,
)
from arag.eval.bootstrap import FloatArray, bootstrap_pairs
from tests.eval.test_answer_eval import judgment


def arr(values: list[int]) -> FloatArray:
    return np.asarray(values, dtype=np.float64)


def test_cohen_kappa_by_hand() -> None:
    # 10 items: judge says true on 6, human on 5; they agree on 7.
    judge = arr([1, 1, 1, 1, 1, 1, 0, 0, 0, 0])
    human = arr([1, 1, 1, 1, 0, 0, 1, 0, 0, 0])
    # observed 0.7; expected 0.6*0.5 + 0.4*0.5 = 0.5; kappa = 0.2 / 0.5 = 0.4
    assert percent_agreement(judge, human) == pytest.approx(0.7)
    assert cohen_kappa(judge, human) == pytest.approx(0.4)


def test_kappa_perfect_and_chance_and_undefined() -> None:
    a = arr([1, 0, 1, 0])
    assert cohen_kappa(a, a) == pytest.approx(1.0)
    assert cohen_kappa(arr([1, 1, 0, 0]), arr([1, 0, 1, 0])) == pytest.approx(0.0)
    assert math.isnan(cohen_kappa(arr([1, 1]), arr([1, 1])))  # one verdict only


def test_bootstrap_pairs_is_seeded_and_skips_undefined_resamples() -> None:
    a, b = [1.0, 1.0, 0.0, 0.0, 1.0], [1.0, 0.0, 0.0, 0.0, 1.0]
    first = bootstrap_pairs(a, b, cohen_kappa, 300, 0.95, np.random.default_rng(1))
    second = bootstrap_pairs(a, b, cohen_kappa, 300, 0.95, np.random.default_rng(1))
    assert first == second
    assert first.n == 5
    assert first.low <= first.mean <= first.high
    empty = bootstrap_pairs([], [], cohen_kappa, 10, 0.95, np.random.default_rng(1))
    assert empty.n == 0
    same = bootstrap_pairs([1.0], [1.0], cohen_kappa, 10, 0.95, np.random.default_rng(1))
    assert math.isnan(same.mean) and math.isnan(same.low)
    with pytest.raises(ValueError):
        bootstrap_pairs([1.0], [], cohen_kappa, 10, 0.95, np.random.default_rng(1))


def test_load_human_labels(tmp_path: Path) -> None:
    path = tmp_path / "judge_labels.jsonl"
    assert load_human_labels(path) == ([], [])  # no file yet: no labels
    rows = [
        {"decision_id": "a", "metric": "faithfulness", "label": True, "claim": "ignored"},
        {"decision_id": "a", "metric": "faithfulness", "label": False},
        {"decision_id": "b", "metric": "correctness", "label": None},
        {"decision_id": "c", "metric": "correctness", "label": "yes"},
        {"decision_id": "d", "metric": "style", "label": True},
    ]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows) + "\n{oops\n", encoding="utf-8")
    labels, problems = load_human_labels(path)
    assert [label.decision_id for label in labels] == ["a", "a"]
    assert [p.split(":")[0] for p in problems] == ["line 3", "line 4", "line 5", "line 7", "a"]
    assert problems[-1] == "a: labelled twice"


def test_agreement_matches_labels_per_metric_and_language() -> None:
    judged = [
        judgment("bm25", "q1", "faithfulness", True, 0).model_copy(update={"decision_id": "f1"}),
        judgment("hyb", "q1", "faithfulness", True, 0).model_copy(update={"decision_id": "f1"}),
        judgment("bm25", "q2", "faithfulness", False, 0).model_copy(
            update={"decision_id": "f2", "lang": "en"}
        ),
        judgment("bm25", "q3", "faithfulness", None, 0).model_copy(update={"decision_id": "f3"}),
        judgment("bm25", "q4", "correctness", False, None).model_copy(
            update={"decision_id": "c1", "source": "rule"}
        ),
    ]
    labels = [
        HumanLabel(decision_id="f1", metric="faithfulness", label=True),
        HumanLabel(decision_id="f2", metric="faithfulness", label=True),
        HumanLabel(decision_id="f3", metric="faithfulness", label=True),  # unreadable verdict
        HumanLabel(decision_id="c1", metric="correctness", label=False),  # rule decision
        HumanLabel(decision_id="old", metric="correctness", label=True),
    ]
    result = judge_agreement(judged, labels, 200, 0.95, 42)
    assert result["labels"] == 5
    assert result["labels_not_in_run"] == 3  # f3, c1 and old are not judge verdicts here
    faith = result["metrics"]["faithfulness"]  # type: ignore[index]
    assert faith["judged"] == 2  # f1 counted once
    assert faith["overall"]["n"] == 2
    assert faith["overall"]["percent_agreement"]["mean"] == 0.5
    assert (faith["overall"]["judge_true"], faith["overall"]["human_true"]) == (1, 2)
    assert faith["per_language"]["ar"]["n"] == 1
    assert faith["per_language"]["en"]["percent_agreement"]["mean"] == 0.0
    assert result["metrics"]["correctness"]["overall"]["n"] == 0  # type: ignore[index]
