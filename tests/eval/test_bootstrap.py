import math

import numpy as np
import pytest

from arag.eval.bootstrap import Interval, bootstrap_mean, excludes_zero, paired_bootstrap_diff


def _rng() -> np.random.Generator:
    return np.random.default_rng(0)


def test_constant_values_have_zero_width() -> None:
    interval = bootstrap_mean([0.5] * 10, 200, 0.95, _rng())
    assert interval == Interval(0.5, 0.5, 0.5, 10)


def test_interval_contains_mean_and_is_seeded() -> None:
    values = [0.0, 1.0, 1.0, 0.0, 1.0, 0.5, 0.25, 1.0]
    first = bootstrap_mean(values, 1000, 0.95, _rng())
    assert first.low <= first.mean <= first.high
    assert first.mean == pytest.approx(np.mean(values))
    assert bootstrap_mean(values, 1000, 0.95, _rng()) == first


def test_wider_confidence_gives_wider_interval() -> None:
    values = list(np.linspace(0, 1, 30))
    narrow = bootstrap_mean(values, 2000, 0.5, _rng())
    wide = bootstrap_mean(values, 2000, 0.99, _rng())
    assert wide.high - wide.low > narrow.high - narrow.low


def test_empty_values_give_nan() -> None:
    interval = bootstrap_mean([], 100, 0.95, _rng())
    assert interval.n == 0
    assert math.isnan(interval.mean)


def test_paired_diff_of_consistent_improvement_excludes_zero() -> None:
    base = [0.0, 0.2, 0.4, 0.6, 0.1, 0.3] * 5
    better = [x + 0.1 for x in base]  # every query improves by exactly 0.1
    diff = paired_bootstrap_diff(base, better, 500, 0.95, _rng())
    assert diff.mean == pytest.approx(0.1)
    assert diff.low == pytest.approx(0.1)
    assert excludes_zero(diff)


def test_paired_diff_of_noise_includes_zero() -> None:
    base = [1.0, 0.0] * 10
    other = [0.0, 1.0] * 10  # same mean, opposite per query
    diff = paired_bootstrap_diff(base, other, 500, 0.95, _rng())
    assert diff.mean == 0.0
    assert not excludes_zero(diff)


def test_paired_diff_needs_same_queries() -> None:
    with pytest.raises(ValueError, match="same queries"):
        paired_bootstrap_diff([1.0], [1.0, 0.0], 10, 0.95, _rng())
