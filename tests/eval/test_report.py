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


def _gap_entry(gap: dict[str, Any]) -> dict[str, Any]:
    return {
        "n_pairs": 4,
        "metrics": {
            "recall@5": {
                "same_language": _interval(1.0, 1.0, 1.0),
                "cross_lingual": _interval(0.25, 0.0, 0.75),
                "gap": gap,
            }
        },
    }


def test_cross_lingual_gap_table() -> None:
    summary = {**SUMMARY}
    summary["cross_lingual_gap"] = {
        "pairs": {"ar_to_en": 4, "en_to_ar": 0},
        "unpaired": {"ar_to_en": 1, "en_to_ar": 2},
        "systems": {
            "bm25": {
                "ar_to_en": _gap_entry({**_interval(-0.75, -1.0, -0.25), "ci_excludes_zero": True}),
                "en_to_ar": {"n_pairs": 0, "metrics": {}},
            },
            "dense": {
                "ar_to_en": _gap_entry({**_interval(-0.25, -0.75, 0.0), "ci_excludes_zero": False}),
                "en_to_ar": {"n_pairs": 0, "metrics": {}},
            },
        },
    }
    text = render_summary(summary)
    assert "## Cross-lingual gap on twin pairs (recall@5, paired bootstrap)" in text
    assert "Pairs: ar→en 4 (1 unpaired, not compared), en→ar 0 (2 unpaired" in text
    assert (
        "| bm25 | ar→en | 4 | 1.000 [1.000, 1.000] | 0.250 [0.000, 0.750] "
        "| -0.750 [-1.000, -0.250] | worse |" in text
    )
    assert "| -0.250 [-0.750, 0.000] | no difference shown |" in text
    assert "en→ar | 0 |" not in text  # directions without pairs have no row


def test_cross_lingual_questions_without_pairs_say_so() -> None:
    summary = {**SUMMARY}
    summary["cross_lingual_gap"] = {
        "pairs": {"ar_to_en": 0, "en_to_ar": 0},
        "unpaired": {"ar_to_en": 0, "en_to_ar": 3},
        "systems": {},
    }
    assert "No twin pairs yet: no gap to report." in render_summary(summary)


def test_no_cross_lingual_section_without_cross_lingual_questions() -> None:
    summary = {**SUMMARY}
    summary["cross_lingual_gap"] = {
        "pairs": {"ar_to_en": 0, "en_to_ar": 0},
        "unpaired": {"ar_to_en": 0, "en_to_ar": 0},
        "systems": {},
    }
    assert "Cross-lingual" not in render_summary(summary)
    assert "Cross-lingual" not in render_summary(SUMMARY)
