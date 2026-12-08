from typing import Any

from arag.eval.report import render_summary


def _interval(mean: float, low: float, high: float, n: int = 4) -> dict[str, Any]:
    return {"mean": mean, "low": low, "high": high, "n": n}


SUMMARY: dict[str, Any] = {
    "run_id": "r1",
    "n_questions": 5,
    "n_answerable": 4,
    "confidence": 0.95,
    "bootstrap_samples": 1000,
    "baseline": "bm25",
    "headline_metric": "recall@5",
    "category_counts": {"simple_ar": 4, "no_answer": 1, "paraphrase": 0},
    "systems": {
        "bm25": {
            "overall": {"recall@5": _interval(0.5, 0.25, 0.75)},
            "per_category": {"simple_ar": {"recall@5": _interval(0.5, 0.25, 0.75)}},
            "latency_ms": {"mean": 1.0, "p95": 2.0},
        },
        "dense": {
            "overall": {"recall@5": _interval(0.75, 0.5, 1.0)},
            "per_category": {"simple_ar": {"recall@5": _interval(0.75, 0.5, 1.0)}},
            "latency_ms": {"mean": 9.0, "p95": 12.0},
        },
    },
    "comparisons_vs_baseline": {
        "dense": {"recall@5": {**_interval(0.25, -0.1, 0.5), "ci_excludes_zero": False}}
    },
}


def test_summary_tables() -> None:
    text = render_summary(SUMMARY)
    assert "| recall@5 | 0.500 [0.250, 0.750] | 0.750 [0.500, 1.000] |" in text
    assert "| simple_ar | 4 |" in text
    assert "paraphrase" not in text  # categories without questions are not shown
    assert "| dense | recall@5 | 0.250 [-0.100, 0.500] | no difference shown |" in text


def test_verdict_needs_interval_clear_of_zero() -> None:
    summary = {**SUMMARY}
    summary["comparisons_vs_baseline"] = {
        "dense": {"recall@5": {**_interval(0.25, 0.1, 0.4), "ci_excludes_zero": True}}
    }
    assert "| dense | recall@5 | 0.250 [0.100, 0.400] | better |" in render_summary(summary)
