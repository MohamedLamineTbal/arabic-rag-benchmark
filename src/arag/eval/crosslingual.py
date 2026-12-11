"""Cross-lingual gap: each cross-lingual question against its same-language twin.

A twin pair is a cross-lingual question (`ar_to_en` or `en_to_ar`) and a
`simple_ar` question asking the same fact, linked by a person in the questions
file (`pair`). The gap is the mean over pairs of cross-lingual minus twin, with a
paired bootstrap interval, so the comparison holds the fact fixed.

Most documents exist in both languages, so a cross-lingual question is searched
only in the passages of its answer's language (decision 020): otherwise the
same-language version of the answer always ranks first and the category can only
score zero.
"""

from collections.abc import Iterable, Mapping
from dataclasses import asdict

import numpy as np

from arag.eval.bootstrap import Interval, bootstrap_mean, excludes_zero, paired_bootstrap_diff
from arag.passages import Passage

TARGET_LANGUAGE = {"ar_to_en": "en", "en_to_ar": "ar"}


def target_language(category: str) -> str | None:
    """Return the answer language a cross-lingual category searches in, else None."""
    return TARGET_LANGUAGE.get(category)


def target_corpus(passages: list[Passage], lang: str) -> list[Passage]:
    """Return the passages a question answered in `lang` is searched in.

    Args:
        passages: the whole corpus.
        lang: `ar` or `en`.

    Returns:
        The passages in `lang` only. `mixed` passages are left out: they also hold the
        question's language, so keyword search would match them on the question's own
        words.
    """
    return [p for p in passages if p.lang == lang]


def off_corpus_labels(
    labels: Iterable[tuple[str, str, list[str]]], langs: Mapping[str, str]
) -> list[str]:
    """List cross-lingual labels that their question's search corpus does not hold.

    Args:
        labels: (qid, category, relevant passage ids) per question.
        langs: each passage's `lang`, by passage id.

    Returns:
        One message per label that could never be retrieved.
    """
    problems = []
    for qid, category, relevant in labels:
        lang = target_language(category)
        if lang is None:
            continue
        for pid in relevant:
            if langs.get(pid) != lang:
                problems.append(
                    f"{qid}: {pid} is not in the {lang} passages that {category} searches"
                )
    return problems


def _interval_dict(interval: Interval) -> dict[str, float | int]:
    return asdict(interval)


def pair_gap(
    cross: list[float], twin: list[float], samples: int, confidence: float, seed: int
) -> dict[str, dict[str, float | int | bool]]:
    """Return both sides' means and the gap (cross minus twin) with intervals.

    Every interval uses a generator freshly seeded with `seed`.

    Args:
        cross: one value per pair for the cross-lingual questions.
        twin: the twins' values, in the same pair order.
        samples: number of bootstrap resamples.
        confidence: e.g. 0.95.
        seed: the config seed.

    Returns:
        `same_language`, `cross_lingual` and `gap` intervals; `gap` also carries
        `ci_excludes_zero`.
    """

    def rng() -> np.random.Generator:
        return np.random.default_rng(seed)

    gap = paired_bootstrap_diff(twin, cross, samples, confidence, rng())
    return {
        "same_language": _interval_dict(bootstrap_mean(twin, samples, confidence, rng())),
        "cross_lingual": _interval_dict(bootstrap_mean(cross, samples, confidence, rng())),
        "gap": {**_interval_dict(gap), "ci_excludes_zero": excludes_zero(gap)},
    }


def cross_lingual_gaps(
    metrics: dict[str, dict[str, float]],
    pairs: dict[str, list[tuple[str, str]]],
    samples: int,
    confidence: float,
    seed: int,
) -> dict[str, dict[str, object]]:
    """Return one system's gap per direction and metric.

    Args:
        metrics: the system's per-query metrics, by qid (answerable questions).
        pairs: (cross-lingual qid, twin qid) per direction, from `twin_pairs`.
        samples: number of bootstrap resamples.
        confidence: e.g. 0.95.
        seed: the config seed.

    Returns:
        For each direction: `n_pairs` and, per metric, the `pair_gap` result
        (no metrics when the direction has no pairs).
    """
    result: dict[str, dict[str, object]] = {}
    for direction, direction_pairs in pairs.items():
        by_metric: dict[str, object] = {}
        if direction_pairs:
            for m in metrics[direction_pairs[0][0]]:
                cross = [metrics[c][m] for c, _ in direction_pairs]
                twin = [metrics[t][m] for _, t in direction_pairs]
                by_metric[m] = pair_gap(cross, twin, samples, confidence, seed)
        result[direction] = {"n_pairs": len(direction_pairs), "metrics": by_metric}
    return result
