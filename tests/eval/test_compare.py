import numpy as np
import pytest

from arag.eval.bootstrap import paired_bootstrap_diff
from arag.eval.compare import Row, compare, metric_values


def _rows(system: str, values: dict[str, tuple[str, str]]) -> list[Row]:
    return [
        {"system": system, "qid": q, "category": c, "recall@5": v} for q, (c, v) in values.items()
    ]


A = {
    "q1": ("simple_ar", "1.000000"),
    "q2": ("simple_ar", "0.000000"),
    "q3": ("ar_to_en", "0.500000"),
}
B = {
    "q1": ("simple_ar", "1.000000"),
    "q2": ("simple_ar", "1.000000"),
    "q3": ("ar_to_en", "1.000000"),
}


def test_metric_values_skip_no_answer_rows() -> None:
    rows = _rows("bm25", {**A, "q4": ("no_answer", "")})
    assert metric_values(rows, "bm25", "recall@5") == {
        "q1": ("simple_ar", 1.0), "q2": ("simple_ar", 0.0), "q3": ("ar_to_en", 0.5),
    }  # fmt: skip


@pytest.mark.parametrize(("system", "metric"), [("dense", "recall@5"), ("bm25", "mrr@99")])
def test_metric_values_reject_unknown_system_or_metric(system: str, metric: str) -> None:
    with pytest.raises(ValueError):
        metric_values(_rows("bm25", A), system, metric)


def test_paired_difference_matches_the_runner_bootstrap() -> None:
    a = metric_values(_rows("x", A), "x", "recall@5")
    b = metric_values(_rows("y", B), "y", "recall@5")
    result = compare(a, b, samples=1000, confidence=0.95, seed=42)
    assert result.paired and result.reason is None
    expected = paired_bootstrap_diff(
        [1.0, 0.0, 0.5], [1.0, 1.0, 1.0], 1000, 0.95, np.random.default_rng(42)
    )
    assert result.overall is not None
    assert (result.overall.mean, result.overall.low, result.overall.high) == (
        expected.mean, expected.low, expected.high,
    )  # fmt: skip
    assert list(result.per_category) == ["simple_ar", "ar_to_en"]  # fixed category order
    assert result.per_category["ar_to_en"].n == 1
    assert result.overall.ci_excludes_zero == (expected.low > 0 or expected.high < 0)


def test_no_difference_is_claimed_on_different_questions() -> None:
    a = metric_values(_rows("x", A), "x", "recall@5")
    b = metric_values(_rows("y", {**B, "q9": ("simple_ar", "1.0")}), "y", "recall@5")
    result = compare(a, b, 1000, 0.95, 42)
    assert not result.paired and result.overall is None and result.only_b == ["q9"]
    assert "different questions" in (result.reason or "")


def test_no_difference_is_claimed_when_categories_moved() -> None:
    a = metric_values(_rows("x", A), "x", "recall@5")
    b = metric_values(_rows("y", {**B, "q3": ("paraphrase", "1.0")}), "y", "recall@5")
    result = compare(a, b, 1000, 0.95, 42)
    assert not result.paired and "q3" in (result.reason or "")
    assert result.to_dict()["per_category"] == {}
