"""Compare two systems, from the same run or from two runs, on the same questions.

Values come from the runs' per_query.csv as written. The difference is a paired
bootstrap over questions, so it is only computed when both sides scored exactly the
same answerable questions with the same categories; otherwise the reason is reported
and no difference is claimed.
"""

from dataclasses import asdict, dataclass

import numpy as np

from arag.eval.bootstrap import excludes_zero, paired_bootstrap_diff
from arag.eval.qrels import CATEGORIES

Row = dict[str, str]


@dataclass(frozen=True)
class Difference:
    """mean(b - a) over paired questions, with its interval."""

    mean: float
    low: float
    high: float
    n: int
    ci_excludes_zero: bool


@dataclass(frozen=True)
class Comparison:
    paired: bool
    reason: str | None
    only_a: list[str]
    only_b: list[str]
    overall: Difference | None
    per_category: dict[str, Difference]

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-ready dict."""
        return asdict(self)


def metric_values(rows: list[Row], system: str, metric: str) -> dict[str, tuple[str, float]]:
    """Return {qid: (category, value)} for one system's scored questions.

    Rows without a value (no_answer questions) are left out.

    Raises:
        ValueError: when the system has no rows or the metric is not a column.
    """
    mine = [r for r in rows if r.get("system") == system]
    if not mine:
        raise ValueError(f"no rows for system {system!r}")
    if metric not in mine[0]:
        raise ValueError(f"metric {metric!r} is not a column of per_query.csv")
    return {r["qid"]: (r["category"], float(r[metric])) for r in mine if r[metric] != ""}


def compare(
    a: dict[str, tuple[str, float]],
    b: dict[str, tuple[str, float]],
    samples: int,
    confidence: float,
    seed: int,
) -> Comparison:
    """Paired bootstrap difference (b minus a), overall and per question category.

    Each interval uses a generator freshly seeded with `seed`, as the runner does.

    Args:
        a: values of the first system, from `metric_values`.
        b: values of the second system.
        samples: bootstrap resamples.
        confidence: e.g. 0.95.
        seed: the seed of the run the comparison is anchored on.
    """
    only_a = sorted(set(a) - set(b))
    only_b = sorted(set(b) - set(a))
    if only_a or only_b:
        return Comparison(
            False,
            f"the two sides scored different questions ({len(only_a)} only in the first, "
            f"{len(only_b)} only in the second); a paired difference needs the same ones",
            only_a,
            only_b,
            None,
            {},
        )
    moved = sorted(q for q in a if a[q][0] != b[q][0])
    if moved:
        return Comparison(
            False, f"questions changed category between the sides: {moved}", [], [], None, {}
        )

    def diff(qids: list[str]) -> Difference:
        interval = paired_bootstrap_diff(
            [a[q][1] for q in qids],
            [b[q][1] for q in qids],
            samples,
            confidence,
            np.random.default_rng(seed),
        )
        return Difference(**asdict(interval), ci_excludes_zero=excludes_zero(interval))

    qids = sorted(a)
    per_category = {
        cat: diff([q for q in qids if a[q][0] == cat])
        for cat in CATEGORIES
        if any(a[q][0] == cat for q in qids)
    }
    return Comparison(True, None, [], [], diff(qids) if qids else None, per_category)
