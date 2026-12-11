"""The cross-lingual gap, checked on values small enough to work out by hand."""

from typing import Literal

import pytest

from arag.eval.crosslingual import (
    cross_lingual_gaps,
    off_corpus_labels,
    pair_gap,
    target_corpus,
    target_language,
)
from arag.passages import Passage

SAMPLES = 1000
CONF = 0.95
SEED = 13


def test_every_pair_lost_gives_a_gap_of_minus_one() -> None:
    # Twins all found (1), cross-lingual all missed (0): every difference is -1,
    # so every resample mean is -1 and the interval is the single point -1.
    result = pair_gap([0.0, 0.0, 0.0], [1.0, 1.0, 1.0], SAMPLES, CONF, SEED)
    assert result["same_language"] == {"mean": 1.0, "low": 1.0, "high": 1.0, "n": 3}
    assert result["cross_lingual"] == {"mean": 0.0, "low": 0.0, "high": 0.0, "n": 3}
    assert result["gap"] == {
        "mean": -1.0, "low": -1.0, "high": -1.0, "n": 3, "ci_excludes_zero": True
    }  # fmt: skip


def test_gap_is_cross_minus_twin_per_pair() -> None:
    # Differences (cross - twin): 0-1, 0.5-0.5, 0.5-1, 0-0 = -1, 0, -0.5, 0; mean -0.375.
    cross = [0.0, 0.5, 0.5, 0.0]
    twin = [1.0, 0.5, 1.0, 0.0]
    gap = pair_gap(cross, twin, SAMPLES, CONF, SEED)["gap"]
    assert gap["mean"] == pytest.approx(-0.375)
    assert gap["n"] == 4
    assert -1.0 <= gap["low"] <= -0.375 <= gap["high"] <= 0.0


def test_two_pairs_one_lost_shows_no_gap() -> None:
    # Differences -1 and 0. A resample of two has mean -1, -0.5 or 0 (p = 1/4, 1/2,
    # 1/4), so with 1,000 resamples the 95% interval is [-1, 0]: it touches zero.
    gap = pair_gap([0.0, 1.0], [1.0, 1.0], SAMPLES, CONF, SEED)["gap"]
    assert gap["mean"] == -0.5
    assert (gap["low"], gap["high"]) == (-1.0, 0.0)
    assert gap["ci_excludes_zero"] is False


def test_cross_lingual_doing_better_is_reported_as_positive() -> None:
    gap = pair_gap([1.0, 1.0], [0.0, 0.0], SAMPLES, CONF, SEED)["gap"]
    assert (gap["mean"], gap["low"], gap["high"]) == (1.0, 1.0, 1.0)
    assert gap["ci_excludes_zero"] is True


def test_pair_gap_is_seeded() -> None:
    cross, twin = [0.0, 0.5, 1.0, 0.0, 1.0], [1.0, 0.5, 0.0, 1.0, 1.0]
    first = pair_gap(cross, twin, SAMPLES, CONF, SEED)
    assert pair_gap(cross, twin, SAMPLES, CONF, SEED) == first


def test_gaps_follow_the_pairs_per_direction() -> None:
    metrics = {
        "x1": {"recall@5": 0.0, "mrr@10": 0.0},
        "s1": {"recall@5": 1.0, "mrr@10": 0.5},
        "x2": {"recall@5": 1.0, "mrr@10": 1.0},
        "s2": {"recall@5": 1.0, "mrr@10": 1.0},
        "x3": {"recall@5": 1.0, "mrr@10": 0.25},  # unpaired: not used
    }
    pairs = {"ar_to_en": [("x1", "s1"), ("x2", "s2")], "en_to_ar": []}
    gaps = cross_lingual_gaps(metrics, pairs, SAMPLES, CONF, SEED)

    assert gaps["en_to_ar"] == {"n_pairs": 0, "metrics": {}}
    ar_to_en = gaps["ar_to_en"]
    assert ar_to_en["n_pairs"] == 2
    by_metric = ar_to_en["metrics"]
    assert isinstance(by_metric, dict)
    # recall@5: (0 - 1 + 1 - 1) / 2 = -0.5; mrr@10: (0 - 0.5 + 1 - 1) / 2 = -0.25.
    assert by_metric["recall@5"]["gap"]["mean"] == -0.5
    assert by_metric["mrr@10"]["gap"]["mean"] == -0.25
    assert by_metric["recall@5"]["same_language"]["mean"] == 1.0
    assert by_metric["recall@5"]["cross_lingual"]["mean"] == 0.5


def test_only_cross_lingual_categories_have_a_target_language() -> None:
    assert target_language("ar_to_en") == "en"
    assert target_language("en_to_ar") == "ar"
    assert target_language("simple_ar") is None
    assert target_language("mixed_lang") is None


def test_target_corpus_keeps_only_the_language() -> None:
    passages = [_passage("a", "ar"), _passage("e", "en"), _passage("m", "mixed")]
    assert [p.passage_id for p in target_corpus(passages, "en")] == ["e"]
    assert [p.passage_id for p in target_corpus(passages, "ar")] == ["a"]


def test_labels_outside_the_search_corpus_are_reported() -> None:
    langs = {"a": "ar", "e": "en", "m": "mixed"}
    labels = [
        ("q1", "ar_to_en", ["e"]),  # fine
        ("q5", "ar_to_en", ["m"]),  # mixed passages are not searched
        ("q2", "ar_to_en", ["a"]),  # Arabic passage, but the question searches English
        ("q3", "simple_ar", ["e"]),  # not cross-lingual: never checked
        ("q4", "en_to_ar", ["gone"]),  # unknown id
    ]
    assert off_corpus_labels(labels, langs) == [
        "q5: m is not in the en passages that ar_to_en searches",
        "q2: a is not in the en passages that ar_to_en searches",
        "q4: gone is not in the ar passages that en_to_ar searches",
    ]


def _passage(pid: str, lang: Literal["ar", "en", "mixed"]) -> Passage:
    return Passage(
        passage_id=pid, doc_id="d", lang=lang, page_start=1, page_end=1, text="x", flags=[]
    )
