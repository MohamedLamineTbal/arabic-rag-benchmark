"""Bootstrap confidence intervals, seeded, for one system and for paired comparisons."""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Interval:
    """A mean with its confidence interval and the number of queries behind it."""

    mean: float
    low: float
    high: float
    n: int


def _percentiles(samples: np.ndarray, confidence: float) -> tuple[float, float]:
    tail = (1.0 - confidence) / 2.0 * 100.0
    low, high = np.percentile(samples, [tail, 100.0 - tail])
    return float(low), float(high)


def bootstrap_mean(
    values: list[float], samples: int, confidence: float, rng: np.random.Generator
) -> Interval:
    """Percentile bootstrap interval for the mean of per-query values.

    Args:
        values: one value per query.
        samples: number of bootstrap resamples.
        confidence: e.g. 0.95.
        rng: a seeded generator.

    Returns:
        The mean and its interval (NaN everywhere when there are no values).
    """
    if not values:
        return Interval(float("nan"), float("nan"), float("nan"), 0)
    data = np.asarray(values, dtype=np.float64)
    picks = rng.integers(0, len(data), size=(samples, len(data)))
    low, high = _percentiles(data[picks].mean(axis=1), confidence)
    return Interval(float(data.mean()), low, high, len(data))


def paired_bootstrap_diff(
    a: list[float], b: list[float], samples: int, confidence: float, rng: np.random.Generator
) -> Interval:
    """Interval for mean(b - a), resampling queries so both systems see the same ones.

    Args:
        a: per-query values of the baseline.
        b: per-query values of the other system, same queries in the same order.
        samples: number of bootstrap resamples.
        confidence: e.g. 0.95.
        rng: a seeded generator.

    Returns:
        The mean difference (b minus a) and its interval.
    """
    if len(a) != len(b):
        raise ValueError("paired comparison needs the same queries for both systems")
    return bootstrap_mean([y - x for x, y in zip(a, b, strict=True)], samples, confidence, rng)


def excludes_zero(interval: Interval) -> bool:
    """True when the whole interval is above or below zero."""
    return interval.low > 0.0 or interval.high < 0.0


def bootstrap_pairs(
    a: list[float],
    b: list[float],
    statistic: Callable[[FloatArray, FloatArray], float],
    samples: int,
    confidence: float,
    rng: np.random.Generator,
) -> Interval:
    """Percentile bootstrap interval for any statistic of paired values.

    Pairs are resampled together. Resamples where the statistic is undefined (NaN,
    e.g. kappa when every rating is the same) are left out of the percentiles.

    Args:
        a: first rater's values.
        b: second rater's values, same items in the same order.
        statistic: computes the statistic from two arrays.
        samples: number of bootstrap resamples.
        confidence: e.g. 0.95.
        rng: a seeded generator.

    Returns:
        The statistic on all pairs as `mean`, its interval, and the number of pairs.
    """
    if len(a) != len(b):
        raise ValueError("paired statistic needs the same items for both raters")
    if not a:
        return Interval(float("nan"), float("nan"), float("nan"), 0)
    x = np.asarray(a, dtype=np.float64)
    y = np.asarray(b, dtype=np.float64)
    picks = rng.integers(0, len(x), size=(samples, len(x)))
    values = np.array([statistic(x[p], y[p]) for p in picks])
    point = statistic(x, y)
    if np.all(np.isnan(values)):
        return Interval(point, float("nan"), float("nan"), len(x))
    tail = (1.0 - confidence) / 2.0 * 100.0
    low, high = np.nanpercentile(values, [tail, 100.0 - tail])
    return Interval(point, float(low), float(high), len(x))
